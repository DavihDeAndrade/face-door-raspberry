# Metrics report

Measured on 2026-11-29 with the door's own code (YuNet detector + InsightFace w600k_mbf recognizer on ncnn,
same alignment, cut-off `MATCH_THRESHOLD = 0.50`). Reproduce with `tools/eval_metrics.py` (accuracy) and
`tools/bench_pi.py` (latency, on the device).

## 1. Accuracy, Precision, Recall, FAR, FRR

Ground truth comes from **LFW** (Labeled Faces in the Wild): 13,233 photos of 5,749 people. A face was detected in
all 13,233 photos.

**Definitions** (positive = "same / registered person", the door opens):

| Metric | Formula | Meaning at the door |
|---|---|---|
| Accuracy | (TP + TN) / all | correct decisions |
| Precision | TP / (TP + FP) | when the door opens, it was the right person |
| Recall (TAR) | TP / (TP + FN) | registered people who get in |
| **FAR** | FP / (FP + TN) | **impostors who get in** (security) |
| **FRR** | FN / (FN + TP) | **registered people turned away** (convenience) = 1 − recall |

### 1a. Verification, official LFW protocol (6,000 pairs: 3,000 same person, 3,000 different people)

One photo against one photo:

| Threshold | Accuracy | Precision | Recall | FAR | FRR |
|---|---|---|---|---|---|
| 0.30 | 99.30 % | 99.97 % | 98.63 % | 0.03 % | 1.37 % |
| 0.40 (old door setting) | 96.98 % | 100 % | 93.97 % | 0 % | 6.03 % |
| **0.50 (current door setting)** | **89.80 %** | **100 %** | **79.60 %** | **0 %** | **20.40 %** |
| 0.60 | 74.42 % | 100 % | 48.83 % | 0 % | 51.17 % |

* Confusion matrix at 0.50: TP 2,388 · FP 0 · TN 3,000 · FN 612.
* **EER** (where FAR = FRR): **0.52 %**, at threshold 0.18.
* Mean score for the same person: 0.59. Different people: mean 0.00, 99th percentile 0.17, worst case 0.34.

### 1b. Door simulation (open set, 1:N)

Each trial registers **10 random people with one photo each**, like the register app. Then every registered person
tries once with a different photo, and 10 unregistered people try once. There were 500 trials (10,000 attempts). If
the door opens for the wrong registered person, that counts as a false accept.

| Accuracy | Precision | Recall | FAR | FRR | Wrong person admitted |
|---|---|---|---|---|---|
| 90.18 % | 100 % | 80.36 % | **0 %** (0 / 5,000) | 19.64 % | 0 |

### How to read this

* The 0.50 cut-off was chosen on purpose after a look-alike friend scored 0.41–0.46 against the owner. It trades
  convenience for security: on LFW it **never admitted an impostor** (FAR 0 % over 3,000 pairs and 5,000 door
  attempts), but turns away about 1 in 5 single attempts.
* LFW is a **pessimistic** case for FRR. Its two photos of a person are often years apart, with different lighting,
  pose and age. At the door the reference and the live face are much closer. In addition:
  * the door averages 3 live frames;
  * it needs 2 confirmations, and the person can simply keep looking at the camera;
  * the owner's look-alike photo scored 0.41, while the same photo degraded like a camera frame still scored 0.86–0.92.
* The way to lower FRR without raising FAR is to **register 2–4 photos per person taken by the door camera itself**
  (PHOTO button on the touchscreen).
* LFW contains almost no true look-alikes. The look-alike case was measured separately (0.41 < 0.50, denied), see
  face-door-raspberry#4.

## 2. Latency (Raspberry Pi Zero 2 W, 4× Cortex-A53 @ 1 GHz)

`tools/bench_pi.py`: 20 LFW photos placed in 640×480 frames, door app stopped during the run.

| Stage | Mean | p95 |
|---|---|---|
| Face detection (on the 160 px copy) | 24.7 ms | 24.8 ms |
| Alignment + embedding (w600k_mbf, 2 threads) | 233.7 ms | 234.6 ms |
| Match against 10 registered people | 0.6 ms | 4.1 ms |
| **Face appears → ACCESS GRANTED** | **1.07 s** | |
| **Face appears → ACCESS DENIED** | **1.60 s** | |

The time to a decision includes the 3-frame average and the 2 confirmations: 4 recognitions for a grant, plus the
4-miss rule for a denial. The LCD runs at 12–17 fps. The camera lowers its frame rate in dim light (auto exposure);
2 fps was observed once in a dark room.

## 3. CPU and memory (Pi Zero 2 W)

| Measure | Value |
|---|---|
| CPU time per recognition | 456 ms (≈ 2 cores × 234 ms) |
| Door app CPU, idle (camera + detection + LCD, no face) | 174 % of one core = **43 % of the CPU** |
| Whole system busy, idle | 45 % |
| Door app memory | 38–64 MB resident, 119 MB peak (of 424 MB) |
| SoC temperature, idle | 60 °C, no throttling |

About a quarter of the idle CPU is kernel time for the USB camera: the Zero 2 W's single USB port uses the `dwc_otg`
controller, which is known to be CPU-hungry for isochronous video.
