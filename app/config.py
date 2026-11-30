import os


def _env(name, default, cast=str):
    v = os.environ.get(name)
    return default if v in (None, "") else cast(v)


# --- register app (face source) ---
REGISTER_URL = _env("REGISTER_URL", "https://face-door-register.vercel.app").rstrip("/")
API_TOKEN = _env("API_TOKEN", "")
SYNC_INTERVAL = _env("SYNC_INTERVAL", 15, float)  # seconds between polls

# --- camera ---
CAMERA_DEVICE = _env("CAMERA_DEVICE", "/dev/video0")
CAM_WIDTH = _env("CAM_WIDTH", 640, int)  # 640x480: sharper face crops for recognition
CAM_HEIGHT = _env("CAM_HEIGHT", 480, int)
CAM_FPS = _env("CAM_FPS", 15, int)
MIRROR = _env("MIRROR", 1, int)  # selfie view on the screen

# --- display ---
FRAMEBUFFER = _env("FRAMEBUFFER", "auto")  # auto (find SPI LCD by driver) | /dev/fbN | none
ROTATE = _env("ROTATE", 0, int)  # 0/90/180/270
# resistive touch on the LCD: driver name and raw->pixel calibration
# "raw x at left, raw x at right, raw y at top, raw y at bottom" (measured on the 3.5" ILI9486 + ADS7846)
TOUCH_NAME = _env("TOUCH_NAME", "ADS7846")
TOUCH_CAL = _env("TOUCH_CAL", "3750,520,450,3650")
FRAMING_SECONDS = _env("FRAMING_SECONDS", 60, float)  # photo mode without CAPTURE returns to the door after this
REVIEW_SECONDS = _env("REVIEW_SECONDS", 30, float)  # a photo waiting for SAVE/DISCARD is dropped after this
STREAM_PORT = _env("STREAM_PORT", 8080, int)  # MJPEG preview over HTTP, 0 = off

# --- recognition ---
MODELS_DIR = _env("MODELS_DIR", "/models")
MATCH_THRESHOLD = _env("MATCH_THRESHOLD", 0.50, float)  # cosine on the averaged embedding; look-alikes scored ~0.41
CONFIRM_HITS = _env("CONFIRM_HITS", 2, int)  # consecutive matches before opening
DENY_MISSES = _env("DENY_MISSES", 4, int)  # consecutive non-matches before denying
MIN_FACE_PX = _env("MIN_FACE_PX", 100, int)  # face width in camera pixels; smaller = too far for a reliable match
AVG_WINDOW = _env("AVG_WINDOW", 3, int)  # recognitions of the same face averaged before deciding
RECOG_INTERVAL = _env("RECOG_INTERVAL", 0.25, float)  # min seconds between recognitions
GRANT_SECONDS = _env("GRANT_SECONDS", 4.0, float)
DENY_SECONDS = _env("DENY_SECONDS", 3.0, float)
DET_WIDTH = _env("DET_WIDTH", 160, int)  # detection resolution; faces at a door are large
DET_THREADS =_env("DET_THREADS", 2, int)  # Pi 3 has 4 cores: detection runs every frame
REC_THREADS = _env("REC_THREADS", 2, int)  # recognition runs in its own thread

DATA_DIR = _env("DATA_DIR", "/data")
