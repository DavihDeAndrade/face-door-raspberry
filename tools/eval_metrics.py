"""Accuracy / Precision / Recall / FAR / FRR of the door's face pipeline on LFW.

Uses the door's own code (app/faces.py: YuNet detector + w600k_mbf recognizer on ncnn,
same 5-point alignment) and its cut-off, so the numbers describe what the door does.

Data: LFW funneled images + the official pairs list
  https://ndownloader.figshare.com/files/5976015  (lfw-funneled.tgz)
  https://ndownloader.figshare.com/files/5976006  (pairs.txt)

Usage (from the repo root, any machine with ncnn + opencv-python-headless + numpy):
  MODELS_DIR=models python tools/eval_metrics.py --lfw <dir>/lfw_funneled --pairs <dir>/pairs.txt --out metrics.json

Two evaluations:
  1. Verification (1:1), the standard LFW protocol: 3000 same-person + 3000 different-person
     pairs. A pair is "accepted" when cosine >= threshold. Single photo vs single photo.
  2. Door simulation (1:N open set): each trial registers 10 random people with ONE photo
     each (like the register app); genuine attempts use their other photos, impostor
     attempts use people who are not registered. A grant needs best score >= threshold;
     granting the wrong registered person counts as a false accept.
"""
import argparse
import json
import os
import random
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import config  # noqa: E402
from faces import FaceEngine  # noqa: E402


def center_face(engine, img):
    """LFW photos can show several people: take the detected face closest to the centre."""
    faces = engine.detect(img)
    if not len(faces):
        return None
    c = np.array(img.shape[1::-1]) / 2
    centres = faces[:, :2] + faces[:, 2:4] / 2
    return faces[int(np.argmin(np.linalg.norm(centres - c, axis=1)))]


def embed_all(engine, lfw, names):
    emb, misses, t = {}, [], time.time()
    for i, rel in enumerate(names):
        img = cv2.imread(os.path.join(lfw, rel))
        face = center_face(engine, img) if img is not None else None
        if face is None:
            misses.append(rel)
            continue
        emb[rel] = engine.embed(img, face)
        if i % 1000 == 0:
            print(f"  embedded {i}/{len(names)} ({time.time() - t:.0f}s)", flush=True)
    return emb, misses


def rates(tp, fp, tn, fn):
    n = tp + fp + tn + fn
    return {
        "accuracy": (tp + tn) / n,
        "precision": tp / (tp + fp) if tp + fp else 1.0,
        "recall": tp / (tp + fn) if tp + fn else 0.0,
        "FAR": fp / (fp + tn) if fp + tn else 0.0,  # impostors accepted
        "FRR": fn / (fn + tp) if fn + tp else 0.0,  # genuine users rejected
        "TP": tp, "FP": fp, "TN": tn, "FN": fn,
    }


def verification(emb, pairs, thr):
    gen, imp, skipped = [], [], 0
    for a, b, same in pairs:
        if a not in emb or b not in emb:
            skipped += 1  # no face detected: reported separately
            continue
        (gen if same else imp).append(float(emb[a] @ emb[b]))
    gen, imp = np.array(gen), np.array(imp)
    res = rates(int((gen >= thr).sum()), int((imp >= thr).sum()), int((imp < thr).sum()), int((gen < thr).sum()))
    sweep = {f"{t:.2f}": rates(int((gen >= t).sum()), int((imp >= t).sum()), int((imp < t).sum()), int((gen < t).sum()))
             for t in np.arange(0.25, 0.66, 0.05)}
    ts = np.linspace(-0.2, 1, 1201)
    far = np.array([(imp >= t).mean() for t in ts])
    frr = np.array([(gen < t).mean() for t in ts])
    i = int(np.argmin(np.abs(far - frr)))
    return res, sweep, {"EER": float((far[i] + frr[i]) / 2), "EER_threshold": float(ts[i])}, \
        {"genuine_mean": float(gen.mean()), "impostor_mean": float(imp.mean()),
         "impostor_p99": float(np.percentile(imp, 99)), "impostor_max": float(imp.max())}, skipped


def door_simulation(emb, by_person, thr, trials, gallery_size, seed=0):
    rnd = random.Random(seed)
    multi = [p for p, imgs in by_person.items() if sum(i in emb for i in imgs) >= 2]
    everyone = [p for p, imgs in by_person.items() if any(i in emb for i in imgs)]
    tp = fp = tn = fn = misid = 0
    for _ in range(trials):
        reg = rnd.sample(multi, gallery_size)
        gallery = np.stack([emb[next(i for i in by_person[p] if i in emb)] for p in reg])
        # genuine attempts: another photo of each registered person
        for k, p in enumerate(reg):
            probes = [i for i in by_person[p] if i in emb][1:]
            s = gallery @ emb[rnd.choice(probes)]
            j = int(np.argmax(s))
            if s[j] < thr:
                fn += 1
            elif j == k:
                tp += 1
            else:
                fp += 1; misid += 1  # opened for the wrong registered person
        # impostor attempts: as many unregistered people
        regset = set(reg)
        for p in rnd.sample([q for q in everyone if q not in regset], gallery_size):
            s = gallery @ emb[rnd.choice([i for i in by_person[p] if i in emb])]
            if s.max() >= thr:
                fp += 1
            else:
                tn += 1
    res = rates(tp, fp, tn, fn)
    res["misidentified"] = misid
    res["attempts"] = tp + fp + tn + fn
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lfw", required=True)
    ap.add_argument("--pairs", required=True)
    ap.add_argument("--threshold", type=float, default=config.MATCH_THRESHOLD)
    ap.add_argument("--trials", type=int, default=500)
    ap.add_argument("--gallery", type=int, default=10)
    ap.add_argument("--out")
    a = ap.parse_args()

    lines = open(a.pairs).read().split("\n")[1:]
    rel = lambda name, n: f"{name}/{name}_{int(n):04d}.jpg"
    pairs = []
    for ln in lines:
        f = ln.split()
        if len(f) == 3:
            pairs.append((rel(f[0], f[1]), rel(f[0], f[2]), True))
        elif len(f) == 4:
            pairs.append((rel(f[0], f[1]), rel(f[2], f[3]), False))
    people = sorted(p for p in os.listdir(a.lfw) if os.path.isdir(os.path.join(a.lfw, p)))
    by_person = {p: sorted(f"{p}/{x}" for x in os.listdir(os.path.join(a.lfw, p)) if x.endswith(".jpg")) for p in people}
    names = sorted({x for imgs in by_person.values() for x in imgs})

    engine = FaceEngine()
    print(f"embedding {len(names)} LFW images ...", flush=True)
    emb, misses = embed_all(engine, a.lfw, names)

    ver, sweep, eer, dist, skipped = verification(emb, pairs, a.threshold)
    door = door_simulation(emb, by_person, a.threshold, a.trials, a.gallery)
    report = {
        "model": "YuNet + InsightFace w600k_mbf (ncnn), same code as the door",
        "threshold": a.threshold,
        "images": len(names), "no_face_detected": len(misses),
        "verification_6000_pairs": {**ver, "pairs_skipped_no_face": skipped, **eer, **dist},
        "verification_threshold_sweep": sweep,
        "door_simulation": {"gallery_size": a.gallery, "trials": a.trials, **door},
    }
    print(json.dumps(report, indent=2))
    if a.out:
        json.dump(report, open(a.out, "w"), indent=2)


if __name__ == "__main__":
    main()
