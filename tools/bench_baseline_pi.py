"""Latency / CPU / memory of the classic baseline (Haar cascade + LBPH) on the device.

Counterpart of tools/bench_pi.py, same photos and same 640x480 frames, for docs/BASELINE.md.
Needs cv2.face, so run it in a throwaway container with opencv-contrib instead of the plain build:

  docker run --rm -v <photos>:/bench -v $PWD/tools:/tools door-app sh -c \
    "pip uninstall -y -q opencv-python-headless && pip install -q opencv-contrib-python-headless==4.12.0.88 \
     && python /tools/bench_baseline_pi.py"

Timed per frame:
  * Haar detection on the same 160 px wide grey copy the door uses for YuNet, and on a 320 px copy
    (Haar needs >= ~24 px faces, so 160 px only works close to the camera)
  * LBPH: crop -> 100x100 grey -> predict() against 10 registered people
  * CPU time of this process per recognition (crop + predict)
"""
import glob
import json
import os
import resource
import time

import cv2
import numpy as np

HAAR = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")


def frame_from(img):  # identical to bench_pi.py
    h = 400
    img = cv2.resize(img, (int(img.shape[1] * h / img.shape[0]), h))
    canvas = np.full((480, 640, 3), 60, np.uint8)
    x = (640 - img.shape[1]) // 2
    canvas[40:40 + h, max(x, 0):max(x, 0) + min(img.shape[1], 640)] = img[:, :640]
    return canvas


def stats(ms):
    ms = np.array(ms)
    return {"mean_ms": round(float(ms.mean()), 1), "p50_ms": round(float(np.percentile(ms, 50)), 1),
            "p95_ms": round(float(np.percentile(ms, 95)), 1), "n": len(ms)}


def detect(frame, width):
    k = width / frame.shape[1]
    grey = cv2.cvtColor(cv2.resize(frame, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
    boxes = HAAR.detectMultiScale(grey, scaleFactor=1.1, minNeighbors=5, minSize=(24, 24))
    if not len(boxes):
        return None
    x, y, w, h = max(boxes, key=lambda b: b[2] * b[3])
    return (np.array([x, y, w, h]) / k).astype(int)


def crop(frame, box):
    x, y, w, h = box
    return cv2.resize(cv2.cvtColor(frame[y:y + h, x:x + w], cv2.COLOR_BGR2GRAY), (100, 100))


def main():
    frames = [frame_from(cv2.imread(p)) for p in sorted(glob.glob("/bench/*.jpg"))]
    for f in frames[:3]:  # warm-up
        detect(f, 320)

    report = {"device": open("/proc/device-tree/model").read().strip("\x00")
              if os.path.exists("/proc/device-tree/model") else "?", "opencv": cv2.__version__,
              "frames": len(frames)}
    boxes = {}
    for width in (160, 320):
        t, found = [], 0
        for i, f in enumerate(frames):
            t0 = time.perf_counter(); b = detect(f, width); t.append((time.perf_counter() - t0) * 1000)
            if b is not None:
                found += 1
                boxes.setdefault(i, b)
        report[f"haar_detection_{width}px"] = {**stats(t), "faces_found": found}

    # LBPH gallery of 10 registered people (the first 10 frames with a face), as in bench_pi.py
    ids = sorted(boxes)
    crops = {i: crop(frames[i], boxes[i]) for i in ids}
    rec = cv2.face.LBPHFaceRecognizer_create(radius=1, neighbors=8, grid_x=8, grid_y=8)
    rec.train([crops[i] for i in ids[:10]], np.arange(min(10, len(ids))))
    t_rec, cpu = [], []
    for i in ids:
        c0 = time.process_time(); t0 = time.perf_counter()
        rec.predict(crop(frames[i], boxes[i]))
        t_rec.append((time.perf_counter() - t0) * 1000); cpu.append((time.process_time() - c0) * 1000)
    report["lbph_crop_plus_predict_gallery_10"] = stats(t_rec)
    report["cpu_ms_per_recognition"] = stats(cpu)
    report["max_rss_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
