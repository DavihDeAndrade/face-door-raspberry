#!/usr/bin/env bash
# Rebuilds door-app/models/*.ncnn.* from the OpenCV model zoo ONNX files.
# Run on any x86/arm64 machine:  pip install pnnx onnx && bash tools/convert_models.sh
set -euo pipefail
cd "$(dirname "$0")/.." && mkdir -p models /tmp/conv && cd /tmp/conv
Z=https://github.com/opencv/opencv_zoo/raw/main/models
curl -sL -o yunet_fixed.onnx $Z/face_detection_yunet/face_detection_yunet_2023mar.onnx
curl -sL -o sface.onnx       $Z/face_recognition_sface/face_recognition_sface_2021dec.onnx
# YuNet ships with a fixed 640x640 input: make H/W dynamic (must stay multiples of 32)
python - <<'PY'
import onnx
m = onnx.load("yunet_fixed.onnx")
d = m.graph.input[0].type.tensor_type.shape.dim; d[2].dim_param = "h"; d[3].dim_param = "w"
for o in m.graph.output:
    for x in o.type.tensor_type.shape.dim: x.dim_param = "n"
onnx.save(m, "yunet.onnx")
PY
pnnx yunet.onnx "inputshape=[1,3,256,320]" "inputshape2=[1,3,480,640]"
pnnx sface.onnx "inputshape=[1,3,112,112]"
cp yunet.ncnn.param yunet.ncnn.bin sface.ncnn.param sface.ncnn.bin "$OLDPWD/models/"
echo "models updated"
