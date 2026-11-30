"""Latency of the door pipeline on the device (run inside the door-app image).

  docker run --rm -v <photos>:/bench -v $PWD/tools:/tools door-app python /tools/bench_pi.py

<photos>: a few face photos (*.jpg). Each photo is placed in a 640x480 frame like a camera
frame, then the door's own code is timed:
  * per stage: detection on the 160 px copy, alignment + embedding, gallery match
  * time to decision: frames fed at camera speed into the real Recognizer + Door state machine
    (3-embedding average, 2 confirmations) until GRANTED (registered face) or DENIED (other face)
  * CPU time of this process per recognition
"""
import glob
import json
import os
import sys
import threading
import time

import cv2
import numpy as np

sys.path.insert(0, "/app")
import config  # noqa: E402
from faces import FaceEngine, Gallery  # noqa: E402
import main as door_main  # noqa: E402


def frame_from(img):
    """Put a photo in a 640x480 frame, face at a typical door distance."""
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


def detect(engine, frame):
    k = config.DET_WIDTH / frame.shape[1]
    faces = engine.detect(cv2.resize(frame, None, fx=k, fy=k, interpolation=cv2.INTER_AREA))
    faces[:, :14] /= k
    return faces


def main():
    photos = sorted(glob.glob("/bench/*.jpg"))
    frames = [frame_from(cv2.imread(p)) for p in photos]
    engine, gallery = FaceEngine(), Gallery()
    for f in frames[:3]:  # warm-up
        detect(engine, f)

    t_det, t_emb, t_match, cpu_per_rec, feats = [], [], [], [], []
    for f in frames:
        t0 = time.perf_counter(); faces = detect(engine, f); t1 = time.perf_counter()
        if not len(faces):
            continue
        c0 = time.process_time()
        t2 = time.perf_counter(); v = engine.embed(f, faces[0]); t3 = time.perf_counter()
        cpu_per_rec.append((time.process_time() - c0) * 1000)
        feats.append(v)
        g = np.stack(feats[:10])
        t4 = time.perf_counter(); int(np.argmax(g @ v)); t5 = time.perf_counter()
        t_det.append((t1 - t0) * 1000); t_emb.append((t3 - t2) * 1000); t_match.append((t5 - t4) * 1000)

    # time to decision with the real Recognizer + Door logic; frames at ~15 fps
    def decide(enrolled, probe_frame):
        gallery.replace(["x"], ["Registered"], enrolled[None])
        rec = door_main.Recognizer(engine, gallery); rec.start()
        door = door_main.Door(); door.event = lambda *a: None
        face = detect(engine, probe_frame)[0]
        t0 = time.monotonic(); last = 0.0
        while time.monotonic() - t0 < 15:
            now = time.monotonic()
            r = rec.take()
            door.update(now, True, *r, evaluated=True) if r else door.update(now, True)
            if door.state in ("granted", "denied"):
                return door.state, round(now - t0, 2)
            if door.state == "scanning" and now - last >= config.RECOG_INTERVAL and rec.submit(probe_frame, face):
                last = now
            time.sleep(1 / 15)
        return "timeout", 15.0

    genuine, impostor = [], []
    for i in range(0, len(frames) - 1, 2):  # photos come in pairs of the same person
        genuine.append(decide(feats[i], frames[i + 1]))
        impostor.append(decide(feats[i], frames[(i + 3) % len(frames)]))
    report = {
        "device": open("/proc/device-tree/model").read().strip("\x00") if os.path.exists("/proc/device-tree/model") else "?",
        "threads": {"detection": config.DET_THREADS, "recognition": config.REC_THREADS},
        "detection_160px": stats(t_det),
        "alignment_plus_embedding": stats(t_emb),
        "gallery_match_10": stats(t_match),
        "cpu_ms_per_recognition": stats(cpu_per_rec),
        "time_to_GRANTED_s": [t for s, t in genuine if s == "granted"],
        "time_to_DENIED_s": [t for s, t in impostor if s == "denied"],
        "decisions": {"genuine": [s for s, _ in genuine], "impostor": [s for s, _ in impostor]},
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
