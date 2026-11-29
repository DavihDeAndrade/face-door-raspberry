FROM python:3.13-slim-trixie

# piwheels = prebuilt ARM wheels, so nothing compiles on the Pi
ENV PIP_EXTRA_INDEX_URL=https://www.piwheels.org/simple \
    PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    OMP_NUM_THREADS=3 OPENBLAS_NUM_THREADS=1

COPY requirements.txt /tmp/
RUN pip install -r /tmp/requirements.txt

# shared libs the piwheels builds link against (harmless on x86/arm64)
RUN apt-get update && apt-get install -y --no-install-recommends \
        libopenblas0-pthread libjpeg62-turbo libpng16-16t64 libtiff6 libopenjp2-7 \
        libwebp7 libwebpmux3 libwebpdemux2 \
        libavcodec61 libavformat61 libavutil59 libswscale8 \
    && rm -rf /var/lib/apt/lists/*
# ncnn: NEON-optimised inference engine (armv7 wheels on PyPI)
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/* \
    && pip install ncnn==1.0.20261020
RUN python -c "import cv2, ncnn, numpy; print(cv2.__version__, ncnn.__version__)"

# YuNet (detector, 0.1 MB) + SFace (recognizer, 19 MB fp16), converted to ncnn
# from the OpenCV model zoo ONNX files by tools/convert_models.sh
COPY models/ /models/

WORKDIR /app
COPY app/ .
CMD ["python", "main.py"]
