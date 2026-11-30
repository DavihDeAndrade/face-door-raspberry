"""Face detection (YuNet) + recognition (ArcFace MobileFaceNet, 512-d) on the ncnn engine.

Why ncnn and not OpenCV DNN: the only 32-bit ARM OpenCV wheels (piwheels) are
built for ARMv6 without NEON, which made YuNet ~1.8 s and SFace ~4.3 s per call
on a Pi 3. ncnn ships armv7 wheels with NEON kernels built for phones.
OpenCV is still used for capture, resize, warp and drawing (cheap ops).

Models (converted ONNX -> ncnn with pnnx, see tools/convert_models.sh):
- detector: OpenCV-zoo YuNet 2023mar
- recognizer: InsightFace w600k_mbf (buffalo_s), MobileFaceNet trained on WebFace600K.
  Replaces SFace: separates look-alikes better, 0.89 vs 1.16 GFLOPs, 6.8 vs 19 MB.
  InsightFace pretrained models are licensed for non-commercial research use.
"""
import os

import cv2
import ncnn
import numpy as np

import config

STRIDES = (8, 16, 32)
REC_MODEL = "w600k_mbf"  # stored with cached embeddings: a model change forces re-embedding
EMB_DIM = 512
# standard ArcFace 5-point template (eyes, nose, mouth corners) at 112x112
TEMPLATE = np.array(
    [[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366], [41.5493, 92.3655], [70.7299, 92.2041]],
    np.float32,
)


def _net(name, threads):
    n = ncnn.Net()
    n.opt.num_threads = threads
    n.opt.use_vulkan_compute = False
    base = os.path.join(config.MODELS_DIR, name)
    n.load_param(base + ".ncnn.param")
    n.load_model(base + ".ncnn.bin")
    return n


def _similarity(src, dst):
    """Umeyama least-squares similarity transform (rotation+scale+shift), 2x3."""
    sm, dm = src.mean(0), dst.mean(0)
    sc, dc = src - sm, dst - dm
    cov = dc.T @ sc / len(src)
    u, s, vt = np.linalg.svd(cov)
    d = np.ones(2)
    if np.linalg.det(u) * np.linalg.det(vt) < 0:
        d[1] = -1
    r = u @ np.diag(d) @ vt
    scale = (s * d).sum() / sc.var(0).sum()
    m = np.zeros((2, 3), np.float32)
    m[:, :2] = scale * r
    m[:, 2] = dm - scale * r @ sm
    return m


class FaceEngine:
    def __init__(self):
        cv2.setNumThreads(1)  # OpenCV only does light work here
        self.det = _net("yunet", config.DET_THREADS)
        self.rec = _net(REC_MODEL, config.REC_THREADS)
        self.score_thr, self.nms_thr = 0.8, 0.3

    def detect(self, img):
        """Returns an (N, 15) array: x, y, w, h, 5 landmarks (x,y), score. Largest first."""
        h, w = img.shape[:2]
        ph, pw = (h + 31) // 32 * 32, (w + 31) // 32 * 32
        if (ph, pw) != (h, w):  # YuNet needs multiples of 32: pad bottom/right like OpenCV
            img = cv2.copyMakeBorder(img, 0, ph - h, 0, pw - w, cv2.BORDER_CONSTANT)
        mat = ncnn.Mat.from_pixels(img, ncnn.Mat.PixelType.PIXEL_BGR, pw, ph)
        ex = self.det.create_extractor()
        ex.input("in0", mat)
        outs = [np.array(ex.extract(f"out{i}")[1]).reshape(-1) for i in range(12)]

        boxes, scores, kps = [], [], []
        for i, s in enumerate(STRIDES):
            cols, rows = pw // s, ph // s
            cls, obj = outs[i], outs[3 + i]
            score = np.sqrt(np.clip(cls, 0, 1) * np.clip(obj, 0, 1))
            keep = np.nonzero(score >= self.score_thr)[0]
            if not len(keep):
                continue
            bb = outs[6 + i].reshape(-1, 4)[keep]
            kp = outs[9 + i].reshape(-1, 10)[keep]
            c, r = (keep % cols).astype(np.float32), (keep // cols).astype(np.float32)
            cx, cy = (c + bb[:, 0]) * s, (r + bb[:, 1]) * s
            bw, bh = np.exp(bb[:, 2]) * s, np.exp(bb[:, 3]) * s
            boxes.append(np.stack([cx - bw / 2, cy - bh / 2, bw, bh], 1))
            kps.append(np.concatenate([(kp[:, 0::2] + c[:, None]) * s, (kp[:, 1::2] + r[:, None]) * s], 1)[:, [0, 5, 1, 6, 2, 7, 3, 8, 4, 9]])
            scores.append(score[keep])
        if not boxes:
            return np.empty((0, 15), np.float32)
        boxes, kps, scores = np.concatenate(boxes), np.concatenate(kps), np.concatenate(scores)
        idx = np.array(cv2.dnn.NMSBoxes(boxes.tolist(), scores.tolist(), self.score_thr, self.nms_thr)).reshape(-1)
        faces = np.concatenate([boxes, kps, scores[:, None]], 1)[idx].astype(np.float32)
        return faces[np.argsort(-(faces[:, 2] * faces[:, 3]))]

    def embed(self, img, face):
        """Aligns the face on its 5 landmarks and returns an L2-normalised EMB_DIM vector."""
        m = _similarity(face[4:14].reshape(5, 2).astype(np.float64), TEMPLATE.astype(np.float64))
        crop = cv2.warpAffine(img, m, (112, 112))
        mat = ncnn.Mat.from_pixels(crop, ncnn.Mat.PixelType.PIXEL_BGR2RGB, 112, 112)
        mat.substract_mean_normalize([127.5] * 3, [1 / 127.5] * 3)  # ArcFace input: (x - 127.5) / 127.5
        ex = self.rec.create_extractor()
        ex.input("in0", mat)
        feat = np.array(ex.extract("out0")[1], np.float32).reshape(-1)
        return feat / (np.linalg.norm(feat) + 1e-9)

    def embed_photo(self, img):
        """Embedding of the largest face in a registration photo, or None."""
        k = 640 / max(img.shape[:2])
        if k < 1:
            img = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
        faces = self.detect(img)
        if len(faces) == 0:
            return None
        return self.embed(img, faces[0])


class Gallery:
    """Known face photos as one (N, EMB_DIM) matrix (a person may have several rows) -> a single matmul per lookup."""

    def __init__(self):
        self.ids, self.names, self.matrix = [], [], np.zeros((0, EMB_DIM), np.float32)

    def replace(self, ids, names, matrix):
        # swap as one tuple so readers never see a half-updated gallery
        self.ids, self.names, self.matrix = ids, names, matrix

    def match(self, feat):
        ids, names, m = self.ids, self.names, self.matrix
        if len(ids) == 0:
            return None, 0.0
        scores = m @ feat
        i = int(np.argmax(scores))
        return (names[i], float(scores[i])) if scores[i] >= config.MATCH_THRESHOLD else (None, float(scores[i]))
