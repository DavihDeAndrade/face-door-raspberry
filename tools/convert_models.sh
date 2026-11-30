#!/usr/bin/env bash
# Rebuilds door-app/models/*.ncnn.* from the original ONNX files.
# Run on any x86/arm64 machine:  pip install pnnx onnx && bash tools/convert_models.sh
#   yunet      : OpenCV model zoo YuNet 2023mar (face detector)
#   w600k_mbf  : InsightFace buffalo_s recognizer (MobileFaceNet, WebFace600K, 512-d).
#                InsightFace pretrained models are for non-commercial research use.
set -euo pipefail
cd "$(dirname "$0")/.." && OUT="$PWD/models" && mkdir -p "$OUT" /tmp/conv && cd /tmp/conv

curl -sL -o yunet_fixed.onnx \
  https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx
curl -sL -o buffalo_s.zip https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_s.zip
python - <<'PY'
import onnx, zipfile
# YuNet ships with a fixed 640x640 input: make H/W dynamic (must stay multiples of 32)
m = onnx.load("yunet_fixed.onnx")
d = m.graph.input[0].type.tensor_type.shape.dim; d[2].dim_param = "h"; d[3].dim_param = "w"
for o in m.graph.output:
    for x in o.type.tensor_type.shape.dim: x.dim_param = "n"
onnx.save(m, "yunet.onnx")
z = zipfile.ZipFile("buffalo_s.zip")
open("w600k_mbf.onnx", "wb").write(z.read(next(n for n in z.namelist() if n.endswith("w600k_mbf.onnx"))))
PY
pnnx yunet.onnx "inputshape=[1,3,256,320]" "inputshape2=[1,3,480,640]"
pnnx w600k_mbf.onnx "inputshape=[1,3,112,112]"
cp yunet.ncnn.param yunet.ncnn.bin w600k_mbf.ncnn.param w600k_mbf.ncnn.bin "$OUT/"
echo "models updated in $OUT"
