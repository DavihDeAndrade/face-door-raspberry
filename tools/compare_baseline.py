"""Current pipeline vs. the classic OpenCV baseline, same data and same protocol.

  current : YuNet detector + InsightFace w600k_mbf embedding (ncnn), cosine similarity  (app/faces.py)
  baseline: Haar cascade detector + LBPH (Local Binary Patterns Histograms), chi-square distance

Both run on the same LFW images with the same protocols as tools/eval_metrics.py:
  1. Verification, official 6,000 pairs (3,000 same person, 3,000 different).
  2. Door simulation, 1:N open set: 500 trials, 10 people registered with ONE photo each, every registered
     person tries once with another photo and 10 unregistered people try once. Identical trials for both methods.
A photo where the detector finds no face cannot be registered or recognised: it counts as a rejection (a missed
genuine attempt, or a correctly refused impostor), as it would at the door.

Thresholds: LBPH has no standard cut-off (its distance scale depends on image size and grid), so both methods are
also compared at the same false-accept rate, with the threshold calibrated on the verification pairs and then used
unchanged in the door simulation.

Baseline settings are the usual OpenCV ones: haarcascade_frontalface_default.xml, scaleFactor 1.1, minNeighbors 5,
minSize 30 px; face crop in grey, resized to 100x100, no alignment; LBPH radius 1, 8 neighbours, 8x8 grid.

Needs opencv-contrib-python-headless (cv2.face) + ncnn + numpy:
  MODELS_DIR=models python tools/compare_baseline.py --lfw <dir>/lfw_funneled --pairs <dir>/pairs.txt --out cmp.json
"""
import argparse
import functools
import json
import math
import os
import random
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import config  # noqa: E402
from faces import FaceEngine  # noqa: E402

NO_FACE = -math.inf  # score of a comparison where a photo has no detected face: always rejected


# ---------------------------------------------------------------- methods
class Current:
    name = "current (YuNet + MobileFaceNet w600k_mbf)"

    def __init__(self):
        self.engine = FaceEngine()

    def template(self, img):
        faces = self.engine.detect(img)
        if not len(faces):
            return None
        c = np.array(img.shape[1::-1]) / 2
        face = faces[int(np.argmin(np.linalg.norm(faces[:, :2] + faces[:, 2:4] / 2 - c, axis=1)))]
        return self.engine.embed(img, face)

    @staticmethod
    def score(a, b):
        return float(a @ b)  # cosine similarity, higher = more alike


class Baseline:
    name = "baseline (Haar cascade + LBPH)"

    def __init__(self):
        self.haar = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")

    def crop(self, img):
        grey = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        boxes = self.haar.detectMultiScale(grey, scaleFactor=1.1, minNeighbors=5, minSize=(30, 30))
        if not len(boxes):
            return None
        c = np.array(grey.shape[::-1]) / 2
        x, y, w, h = boxes[int(np.argmin(np.linalg.norm(boxes[:, :2] + boxes[:, 2:] / 2 - c, axis=1)))]
        return cv2.resize(grey[y:y + h, x:x + w], (100, 100))

    @staticmethod
    def histogram(crop):
        rec = cv2.face.LBPHFaceRecognizer_create(radius=1, neighbors=8, grid_x=8, grid_y=8)
        rec.train([crop], np.array([0]))
        return rec.getHistograms()[0]

    @staticmethod
    def score(a, b):
        # the distance LBPHFaceRecognizer.predict() uses; negated so that higher = more alike
        return -cv2.compareHist(a, b, cv2.HISTCMP_CHISQR_ALT)


# ---------------------------------------------------------------- metrics
def rates(tp, fp, tn, fn):
    n = tp + fp + tn + fn
    return {"accuracy": (tp + tn) / n, "precision": tp / (tp + fp) if tp + fp else 1.0,
            "recall": tp / (tp + fn) if tp + fn else 0.0, "FAR": fp / (fp + tn) if fp + tn else 0.0,
            "FRR": fn / (fn + tp) if fn + tp else 0.0, "TP": tp, "FP": fp, "TN": tn, "FN": fn}


def at(gen, imp, t):
    return rates(int((gen >= t).sum()), int((imp >= t).sum()), int((imp < t).sum()), int((gen < t).sum()))


def threshold_for_far(imp, far):
    """Lowest threshold whose false-accept rate on these impostor scores is <= far."""
    s = np.sort(imp[np.isfinite(imp)])[::-1]
    k = int(math.floor(far * len(imp)))  # impostors allowed through
    return float(np.nextafter(s[k], np.inf)) if k < len(s) else float(s[-1])


def curve_summary(gen, imp):
    fin = np.concatenate([gen, imp])
    ts = np.unique(fin[np.isfinite(fin)])
    far = np.array([(imp >= t).mean() for t in ts])
    frr = np.array([(gen < t).mean() for t in ts])
    i = int(np.argmin(np.abs(far - frr)))
    # AUC: probability that a random genuine pair scores above a random impostor pair
    g, m = gen[:, None], imp[None, :]
    auc = float(((g > m).sum() + 0.5 * (g == m).sum()) / (len(gen) * len(imp)))
    best = int(np.argmax([(1 - a) * len(imp) + (1 - b) * len(gen) for a, b in zip(far, frr)]))
    return {"EER": float((far[i] + frr[i]) / 2), "EER_threshold": float(ts[i]), "AUC": auc,
            "best_accuracy": float(((1 - far[best]) * len(imp) + (1 - frr[best]) * len(gen)) / (len(gen) + len(imp))),
            "best_accuracy_threshold": float(ts[best])}


def door_simulation(templates, score, by_person, thr, trials=500, gallery_size=10, seed=0):
    """Same trials for every method (sampled over all photos, not only the ones with a detected face)."""
    rnd = random.Random(seed)
    multi = [p for p, imgs in by_person.items() if len(imgs) >= 2]
    everyone = list(by_person)
    tp = fp = tn = fn = misid = 0
    for _ in range(trials):
        reg = rnd.sample(multi, gallery_size)
        gallery = [(k, templates(by_person[p][0])) for k, p in enumerate(reg)]
        gallery = [(k, t) for k, t in gallery if t is not None]  # no face in the photo: cannot be registered

        def best(probe):
            t = templates(probe)
            if t is None or not gallery:
                return None, NO_FACE
            s = [(score(g, t), k) for k, g in gallery]
            v, k = max(s)
            return k, v

        for k, p in enumerate(reg):
            j, s = best(rnd.choice(by_person[p][1:]))
            if s < thr:
                fn += 1
            elif j == k:
                tp += 1
            else:
                fp += 1; misid += 1
        regset = set(reg)
        for p in rnd.sample([q for q in everyone if q not in regset], gallery_size):
            _, s = best(rnd.choice(by_person[p]))
            if s >= thr:
                fp += 1
            else:
                tn += 1
    r = rates(tp, fp, tn, fn)
    r["misidentified"] = misid
    r["attempts"] = tp + fp + tn + fn
    return r


# ---------------------------------------------------------------- run
def evaluate(method, lfw, names, pairs, by_person, own_threshold):
    print(f"\n== {method.name}", flush=True)
    t0, store, misses = time.time(), {}, 0
    for i, rel in enumerate(names):
        img = cv2.imread(os.path.join(lfw, rel))
        if isinstance(method, Baseline):
            store[rel] = method.crop(img)  # 100x100 grey crops; histograms are built on demand (64 KB each)
        else:
            store[rel] = method.template(img)
        misses += store[rel] is None
        if i % 2000 == 0:
            print(f"  {i}/{len(names)} images ({time.time() - t0:.0f}s)", flush=True)
    secs = time.time() - t0

    if isinstance(method, Baseline):
        @functools.lru_cache(maxsize=4096)
        def templates(rel):
            c = store[rel]
            return None if c is None else method.histogram(c)
    else:
        def templates(rel):
            return store[rel]

    gen, imp = [], []
    for a, b, same in pairs:
        ta, tb = templates(a), templates(b)
        (gen if same else imp).append(NO_FACE if ta is None or tb is None else method.score(ta, tb))
    gen, imp = np.array(gen), np.array(imp)

    out = {"method": method.name, "images": len(names), "no_face_detected": misses,
           "detection_rate": 1 - misses / len(names), "pc_seconds_per_image": secs / len(names),
           "pairs_with_missing_face": int((~np.isfinite(gen)).sum() + (~np.isfinite(imp)).sum()),
           "verification": curve_summary(gen, imp), "at_FAR": {}, "door_simulation": {}}
    for far in (0.01, 0.001, 0.0):
        t = threshold_for_far(imp, far)
        out["at_FAR"][f"{far:g}"] = {"threshold": t, **at(gen, imp, t)}
    for far, key in (("0.001", "at_FAR_0.1%_threshold"), ("0", "at_FAR_0_threshold")):
        t = out["at_FAR"][far]["threshold"]
        out["door_simulation"][key] = {"threshold": t, **door_simulation(templates, method.score, by_person, t)}
    if own_threshold is not None:
        out["verification_at_door_setting"] = {"threshold": own_threshold, **at(gen, imp, own_threshold)}
        out["door_simulation"]["at_door_setting"] = {"threshold": own_threshold,
                                                     **door_simulation(templates, method.score, by_person, own_threshold)}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lfw", required=True)
    ap.add_argument("--pairs", required=True)
    ap.add_argument("--only", choices=["current", "baseline"])
    ap.add_argument("--out")
    a = ap.parse_args()

    rel = lambda name, n: f"{name}/{name}_{int(n):04d}.jpg"
    pairs = []
    for ln in open(a.pairs).read().split("\n")[1:]:
        f = ln.split()
        if len(f) == 3:
            pairs.append((rel(f[0], f[1]), rel(f[0], f[2]), True))
        elif len(f) == 4:
            pairs.append((rel(f[0], f[1]), rel(f[2], f[3]), False))
    people = sorted(p for p in os.listdir(a.lfw) if os.path.isdir(os.path.join(a.lfw, p)))
    by_person = {p: sorted(f"{p}/{x}" for x in os.listdir(os.path.join(a.lfw, p)) if x.endswith(".jpg"))
                 for p in people}
    names = sorted(x for imgs in by_person.values() for x in imgs)

    # sanity check: our chi-square distance is the one LBPH.predict() reports
    base = Baseline()
    crops = [c for c in (base.crop(cv2.imread(os.path.join(a.lfw, n))) for n in names[:40]) if c is not None][:2]
    rec = cv2.face.LBPHFaceRecognizer_create(radius=1, neighbors=8, grid_x=8, grid_y=8)
    rec.train([crops[0]], np.array([7]))
    _, d = rec.predict(crops[1])
    assert abs(-Baseline.score(base.histogram(crops[0]), base.histogram(crops[1])) - d) < 1e-3 * max(1, d), d

    report = {}
    if a.only in (None, "current"):
        report["current"] = evaluate(Current(), a.lfw, names, pairs, by_person, config.MATCH_THRESHOLD)
    if a.only in (None, "baseline"):
        report["baseline"] = evaluate(base, a.lfw, names, pairs, by_person, None)
    print(json.dumps(report, indent=2))
    if a.out:
        json.dump(report, open(a.out, "w"), indent=2)


if __name__ == "__main__":
    main()
