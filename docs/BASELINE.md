# Current pipeline vs. classic baseline

Measured on 2026-12-01 with [`tools/compare_baseline.py`](../tools/compare_baseline.py), raw numbers in
[`baseline_comparison.json`](baseline_comparison.json). Both methods ran on the same images, with the same protocols as
[METRICS.md](METRICS.md).

| | **Baseline** (classic OpenCV) | **Current** (this door) |
|---|---|---|
| Detection | Haar cascade (`haarcascade_frontalface_default`) | YuNet CNN (ncnn) |
| Alignment | none (box crop, 100×100 grey) | 5 landmarks, similarity transform to 112×112 |
| Recognition | LBPH: LBP histograms, 8×8 grid, chi-square distance | InsightFace w600k_mbf (MobileFaceNet, 512-d), cosine |
| Learned from data | no (hand-crafted texture features) | yes (trained on WebFace600K) |

Baseline settings are the usual OpenCV defaults: `scaleFactor 1.1`, `minNeighbors 5`, `minSize 30`, LBPH
`radius 1`, 8 neighbours. The script checks that its distance is exactly the one `LBPHFaceRecognizer.predict()`
reports.

## 1. Detection (LFW, 13,233 photos)

| | Faces found | Missed |
|---|---|---|
| Baseline (Haar) | 99.40 % | 80 |
| Current (YuNet) | **100 %** | 0 |

LFW photos are mostly frontal, which is Haar's best case. A photo with no detected face cannot be registered or
recognised, so it counts as a rejection below (96 of the 6,000 pairs had a photo Haar missed).

## 2. Verification, official LFW protocol (6,000 pairs)

Threshold-free measures:

| | EER ↓ | AUC ↑ | Best accuracy ↑ |
|---|---|---|---|
| Baseline | 33.2 % | 0.733 | 68.2 % |
| Current | **0.50 %** | **0.999** | **99.6 %** |

*Best accuracy* uses the single best threshold for all pairs, so it is slightly optimistic for both.

LBPH has no standard cut-off (its distance scale depends on the crop size and grid), so the fair comparison is at
the **same false-accept rate**. The threshold is set on these pairs for each method:

| FAR target | Method | Recall (TAR) ↑ | FRR ↓ | Accuracy | Precision |
|---|---|---|---|---|---|
| 1 % | Baseline | 18.3 % | 81.7 % | 58.6 % | 94.8 % |
| | Current | **99.6 %** | **0.4 %** | **99.3 %** | 99.0 % |
| 0.1 % | Baseline | 9.9 % | 90.1 % | 54.9 % | 99.0 % |
| | Current | **99.2 %** | **0.8 %** | **99.5 %** | 99.9 % |
| 0 % | Baseline | 8.1 % | 91.9 % | 54.0 % | 100 % |
| | Current | **97.5 %** | **2.5 %** | **98.7 %** | 100 % |

At the same security level, the baseline lets in about 1 registered person in 10. The current pipeline lets in
97–99.6 %.

## 3. Door simulation (1:N, same 500 trials, 10,000 attempts)

Ten people are registered with one photo each, every one of them tries once with another photo, and ten unregistered
people try. The thresholds come from section 2 and are used unchanged.

| Threshold | Method | Accuracy | Precision | Recall | FAR | FRR | Wrong person admitted |
|---|---|---|---|---|---|---|---|
| FAR 0.1 % on pairs | Baseline | 54.5 % | 77.8 % | 10.8 % | 3.0 % | 89.2 % | 65 |
| | Current | **99.1 %** | 99.4 % | **98.9 %** | 0.64 % | **1.1 %** | **0** |
| FAR 0 % on pairs | Baseline | 53.8 % | 86.1 % | 8.4 % | 1.3 % | 91.7 % | 27 |
| | Current | **98.8 %** | **99.98 %** | **97.6 %** | **0.02 %** | **2.4 %** | **0** |
| 0.50 (door setting) | Current | 90.2 % | 100 % | 80.4 % | 0 % | 19.6 % | 0 |

A door compares the face against everyone registered (1:N), so a false-accept rate measured 1:1 grows with the
gallery. The baseline's 0 % on pairs becomes 1.3 % at the door, and it opens for the **wrong registered person** 27
times. The current pipeline stays near 0 and never opens for the wrong person. The door runs at 0.50 instead of 0.34
to keep a margin for look-alikes (see METRICS.md); even there it lets in 7–10× more registered people than the
baseline, with a lower FAR (0 %).

## 4. Why the gap is this large

* **Single photo per person.** LBPH needs several photos per person in different conditions to work well. With one
  photo, lighting, pose and expression change the texture histogram more than identity does. The learned embedding
  was trained to ignore exactly those changes.
* **No alignment.** The Haar box is not aligned, so the 8×8 grid cells cover different parts of the face in each
  photo. The current pipeline warps every face to the same 5-point template first.
* **Detection.** Haar misses rotated or partly turned faces and gives looser boxes, and the recogniser inherits that.

What the baseline does better is cost: no neural network, a smaller install, and very little CPU per recognition.

## 5. Latency and CPU on the Pi Zero 2 W

Not measured yet: the Pi was offline when this report was written. The device benchmark is ready in
[`tools/bench_baseline_pi.py`](../tools/bench_baseline_pi.py) (same photos and frames as `bench_pi.py`). For reference,
the current pipeline on the Pi takes 24.7 ms for detection and 233.7 ms for alignment and embedding, with
456 ms of CPU per recognition (METRICS.md §2–3).

## Reproduce

```
pip install opencv-contrib-python-headless==4.12.0.88 "numpy<2.3" ncnn==1.0.20261020
MODELS_DIR=models python tools/compare_baseline.py --lfw <dir>/lfw_funneled --pairs <dir>/pairs.txt --out cmp.json
```

`--only current` or `--only baseline` runs one side. LFW download links are in `tools/eval_metrics.py`.
