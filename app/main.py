"""Face-recognition door for Raspberry Pi 3.

camera thread -> latest frame -> YuNet detect -> (throttled) SFace match
-> state machine (idle / scanning / granted / denied) -> LCD framebuffer.
"""
import logging
import os
import signal
import sys
import threading
import time
import unicodedata

import cv2
import numpy as np

import config
from display import Framebuffer, Preview, find_lcd, quiet_console
from faces import FaceEngine, Gallery
from sync import Syncer, upload_pending
from touch import Touch

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s: %(message)s", stream=sys.stdout)
log = logging.getLogger("door")

GREEN, RED, AMBER, GREY = (60, 200, 60), (50, 50, 230), (0, 190, 255), (90, 90, 90)
WHITE = (255, 255, 255)


class Camera(threading.Thread):
    """Always holds only the newest frame, so processing never lags behind."""

    def __init__(self):
        super().__init__(daemon=True, name="camera")
        self.frame, self.seq = None, 0
        self.cond = threading.Condition()
        self.cap = None
        self._open()

    def _open(self):
        if self.cap is not None:
            self.cap.release()
        cap = cv2.VideoCapture(config.CAMERA_DEVICE, cv2.CAP_V4L2)
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.CAM_WIDTH)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.CAM_HEIGHT)
        cap.set(cv2.CAP_PROP_FPS, config.CAM_FPS)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self.cap = cap
        log.info("camera %s opened=%s %dx%d", config.CAMERA_DEVICE, cap.isOpened(),
                 cap.get(cv2.CAP_PROP_FRAME_WIDTH), cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    def run(self):
        fails = 0
        while True:
            ok, f = self.cap.read()
            if not ok:
                fails += 1
                if fails % 20 == 0:
                    log.warning("camera read failing, reopening")
                    self._open()
                time.sleep(0.1)
                continue
            fails = 0
            if f.shape[1] != config.CAM_WIDTH:
                f = cv2.resize(f, (config.CAM_WIDTH, config.CAM_HEIGHT), interpolation=cv2.INTER_AREA)
            if config.MIRROR:
                f = cv2.flip(f, 1)
            with self.cond:
                self.frame, self.seq = f, self.seq + 1
                self.cond.notify()

    def next(self, last_seq):
        with self.cond:
            self.cond.wait_for(lambda: self.seq != last_seq, timeout=1.0)
            return self.frame, self.seq


class Recognizer(threading.Thread):
    """Runs the (slow) embedding off the video loop so the LCD never stutters."""

    def __init__(self, engine, gallery):
        super().__init__(daemon=True, name="recognizer")
        self.engine, self.gallery = engine, gallery
        self.job, self.result = None, None
        self.cond = threading.Condition()
        self.busy = False
        self.window = []  # embeddings of the face currently in front of the camera
        self.last = None  # (best name, score) of the last decision, shown on the LCD

    def reset(self):
        """The face left: start a fresh average for the next person."""
        with self.cond:
            self.window = []

    def submit(self, frame, face):
        with self.cond:
            if self.busy:
                return False
            self.job, self.busy = (frame, face), True
            self.cond.notify()
            return True

    def take(self):
        r, self.result = self.result, None
        return r

    def run(self):
        while True:
            with self.cond:
                self.cond.wait_for(lambda: self.job is not None)
                frame, face = self.job
                self.job = None
            t = time.monotonic()
            feat = self.engine.embed(frame, face)
            with self.cond:
                # average the last AVG_WINDOW embeddings of this face: one blurry or
                # badly lit frame can no longer push a look-alike over the threshold
                self.window = (self.window + [feat])[-config.AVG_WINDOW:]
                mean = np.mean(self.window, axis=0)
            mean /= np.linalg.norm(mean) + 1e-9
            name, score = self.gallery.match(mean)
            log.debug("recognised %s %.2f (avg of %d) in %.0f ms", name, score, len(self.window), (time.monotonic() - t) * 1e3)
            self.last = (name, score)
            # decide only once the average is full, so a decision never rests on a single frame
            self.result = (name, score) if len(self.window) >= config.AVG_WINDOW else None
            self.busy = False


class PhotoCapture:
    """Touchscreen flow for taking a registration photo on the door:

    live   --PHOTO-->   framing (live view, the person finds the best angle)
    framing --CAPTURE--> review (frozen frame)        --CANCEL--> live
    review  --SAVE-->    sending -> live (upload to the register app's "taken at the door" list)
    review  --DISCARD--> framing (try again)
    The door is paused (no recognition, no grants) while framing / reviewing."""

    def __init__(self):
        self.state = None  # None | "framing" | "review" | "sending"
        self.frame = self.face = None
        self.until = 0.0
        self.toast, self.toast_color, self.toast_until = "", GREY, 0.0

    @staticmethod
    def rects(W, H):
        left, right = (8, H - 78, W // 2 - 4, H - 8), (W // 2 + 4, H - 78, W - 8, H - 8)
        return {"photo": (W - 118, 8, W - 8, 58), "left": left, "right": right}

    @property
    def active(self):
        return self.state is not None

    def notify(self, text, color, now, seconds=3.5):
        self.toast, self.toast_color, self.toast_until = text, color, now + seconds

    def tap(self, x, y, frame, face, now, size):
        hit = lambda r: r[0] <= x <= r[2] and r[1] <= y <= r[3]
        r = self.rects(*size)
        if self.state is None and hit(r["photo"]):
            self.state, self.until = "framing", now + config.FRAMING_SECONDS
        elif self.state == "framing" and hit(r["left"]):
            self.state = None
        elif self.state == "framing" and hit(r["right"]):
            if face is None:
                self.notify("No face in view", AMBER, now)
            else:
                self.state, self.frame, self.face, self.until = "review", frame.copy(), face.copy(), now + config.REVIEW_SECONDS
        elif self.state == "review" and hit(r["left"]):
            self.state, self.until = "framing", now + config.FRAMING_SECONDS  # discard: try another angle
            self.notify("Photo discarded", GREY, now, 2)
        elif self.state == "review" and hit(r["right"]):
            self.state = "sending"
            threading.Thread(target=self._send, args=(self.frame,), daemon=True, name="upload").start()

    def _send(self, frame):
        now = time.monotonic
        try:
            raw = cv2.flip(frame, 1) if config.MIRROR else frame  # store a true (un-mirrored) photo
            ok, jpg = cv2.imencode(".jpg", raw, [cv2.IMWRITE_JPEG_QUALITY, 90])
            upload_pending(jpg.tobytes())
            log.info("photo sent to the register app (%d bytes)", len(jpg))
            self.notify("Sent! Name it in the register app", GREEN, now(), 5)
        except Exception as e:
            log.warning("photo upload failed: %s", e)
            self.notify("Upload failed, try again", RED, now(), 5)
        self.state = None

    def expire(self, now):
        if self.state in ("framing", "review") and now > self.until:
            self.state = None
            self.notify("Photo cancelled (timeout)", GREY, now)

    def render(self, size, frame, face):
        """Full screen while framing (live) or reviewing / sending (frozen photo)."""
        W, H = size
        r = self.rects(W, H)
        if self.state == "framing":
            canvas = render_video(frame, size, face, GREEN if face is not None else AMBER)
            title = "Find your best angle, then CAPTURE" if face is not None else "Look at the camera"
            buttons = [(r["left"], "CANCEL", GREY), (r["right"], "CAPTURE", (200, 120, 0))]
        else:
            canvas = render_video(self.frame, size, self.face, WHITE)
            title = "Sending..." if self.state == "sending" else "Save this photo?"
            buttons = [(r["left"], "DISCARD", RED), (r["right"], "SAVE", GREEN)] if self.state == "review" else []
        cv2.rectangle(canvas, (0, 0), (W, 34), (40, 40, 40), -1)
        cv2.putText(canvas, title, (10, 25), cv2.FONT_HERSHEY_DUPLEX, 0.65 * W / 480, WHITE, 1, cv2.LINE_AA)
        for rect, label, color in buttons:
            draw_button(canvas, rect, label, color)
        return canvas

    def overlay(self, canvas, now, show_button):
        W, H = canvas.shape[1], canvas.shape[0]
        if show_button:
            draw_button(canvas, self.rects(W, H)["photo"], "PHOTO", (90, 90, 90), small=True)
        if now < self.toast_until:
            (tw, th), _ = cv2.getTextSize(self.toast, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 1)
            x0, y0 = (W - tw) // 2 - 14, H // 2 - 26
            cv2.rectangle(canvas, (x0, y0), (x0 + tw + 28, y0 + 44), self.toast_color, -1)
            cv2.putText(canvas, self.toast, (x0 + 14, y0 + 29), cv2.FONT_HERSHEY_SIMPLEX, 0.6, WHITE, 1, cv2.LINE_AA)


def draw_button(canvas, r, label, color, small=False):
    x0, y0, x1, y1 = r
    cv2.rectangle(canvas, (x0, y0), (x1, y1), color, -1)
    cv2.rectangle(canvas, (x0, y0), (x1, y1), WHITE, 2)
    scale = 0.6 if small else 0.9
    (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_DUPLEX, scale, 1 if small else 2)
    cv2.putText(canvas, label, ((x0 + x1 - tw) // 2, (y0 + y1 + th) // 2), cv2.FONT_HERSHEY_DUPLEX, scale, WHITE,
                1 if small else 2, cv2.LINE_AA)


def ascii_text(s):
    # Hershey fonts are ASCII only: "José" -> "Jose"
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


class Door:
    def __init__(self):
        self.state, self.until, self.who = "idle", 0.0, ""
        self.hits, self.misses, self.last_name = 0, 0, None
        self.log_path = os.path.join(config.DATA_DIR, "access.log")

    def event(self, granted, name, score):
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {'GRANTED' if granted else 'DENIED '} {name or '-'} {score:.2f}"
        log.info(line)
        try:
            with open(self.log_path, "a") as f:
                f.write(line + "\n")
        except OSError:
            pass

    def update(self, now, face_present, name=None, score=0.0, evaluated=False):
        if self.state in ("granted", "denied") and now < self.until:
            return
        if not face_present:
            self.state, self.hits, self.misses, self.last_name = "idle", 0, 0, None
            return
        self.state = "scanning"
        if not evaluated:
            return
        if name:
            self.hits = self.hits + 1 if name == self.last_name else 1
            self.last_name, self.misses = name, 0
            if self.hits >= config.CONFIRM_HITS:
                self.state, self.until, self.who = "granted", now + config.GRANT_SECONDS, name
                self.hits = 0
                self.event(True, name, score)
        else:
            self.misses += 1
            self.hits, self.last_name = 0, None
            if self.misses >= config.DENY_MISSES:
                self.state, self.until, self.who = "denied", now + config.DENY_SECONDS, ""
                self.misses = 0
                self.event(False, None, score)


def render_video(frame, canvas_size, face, color):
    """Camera frame letterboxed onto the LCD canvas, with the face box."""
    W, H = canvas_size
    canvas = np.zeros((H, W, 3), np.uint8)
    fh, fw = frame.shape[:2]
    k = min(W / fw, H / fh)
    vw, vh = int(fw * k), int(fh * k)
    ox, oy = (W - vw) // 2, (H - vh) // 2
    canvas[oy:oy + vh, ox:ox + vw] = cv2.resize(frame, (vw, vh), interpolation=cv2.INTER_AREA)
    if face is not None:
        x, y, w, h = (face[:4] * k).astype(int)
        cv2.rectangle(canvas, (ox + x, oy + y), (ox + x + w, oy + y + h), color, 2)
    return canvas


def render(frame, canvas_size, door, face, sync_status, fps, last=None):
    W, H = canvas_size
    color = {"granted": GREEN, "denied": RED, "scanning": AMBER}.get(door.state, GREY)
    canvas = render_video(frame, canvas_size, face, color)

    if door.state == "granted":
        cv2.rectangle(canvas, (0, 0), (W - 1, H - 1), GREEN, 8)
        title, sub = "ACCESS GRANTED", f"Welcome, {ascii_text(door.who)}"
    elif door.state == "denied":
        cv2.rectangle(canvas, (0, 0), (W - 1, H - 1), RED, 8)
        title, sub = "ACCESS DENIED", "Face not registered"
    elif door.state == "scanning":
        title, sub = "SCANNING...", "Hold still, look at the camera"
    else:
        title, sub = "DOOR LOCKED", "Approach the camera"

    bar = max(56, H // 5)
    overlay = canvas[H - bar:H].copy()
    cv2.rectangle(overlay, (0, 0), (W, bar), color, -1)
    cv2.addWeighted(overlay, 0.75, canvas[H - bar:H], 0.25, 0, canvas[H - bar:H])
    scale = W / 480
    cv2.putText(canvas, title, (12, H - bar + int(bar * 0.45)), cv2.FONT_HERSHEY_DUPLEX, 0.9 * scale, (255, 255, 255), 2, cv2.LINE_AA)
    cv2.putText(canvas, sub, (12, H - bar + int(bar * 0.85)), cv2.FONT_HERSHEY_SIMPLEX, 0.55 * scale, (255, 255, 255), 1, cv2.LINE_AA)
    info = f"{sync_status} | {fps:.0f} fps"
    if face is not None and last:  # best match and score: makes MATCH_THRESHOLD easy to tune
        info += f" | {ascii_text(last[0] or 'unknown')} {last[1]:.2f}"
    cv2.putText(canvas, info, (8, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.45 * scale, (220, 220, 220), 1, cv2.LINE_AA)
    return canvas


def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    os.makedirs(config.DATA_DIR, exist_ok=True)
    engine, gallery = FaceEngine(), Gallery()
    syncer = Syncer(engine, gallery)
    syncer.start()
    # at boot the SPI LCD driver can load after Docker starts: wait for it
    for _ in range(90):
        if config.FRAMEBUFFER == "none" or (find_lcd() if config.FRAMEBUFFER == "auto" else os.path.exists(config.FRAMEBUFFER)):
            break
        log.info("waiting for %s ...", config.FRAMEBUFFER)
        time.sleep(1)
    fb = Framebuffer(config.FRAMEBUFFER)
    quiet_console()
    preview = Preview(config.STREAM_PORT)
    cam = Camera()
    cam.start()
    door = Door()
    rec = Recognizer(engine, gallery)
    rec.start()
    touch = Touch(fb.size)
    touch.start()
    capture = PhotoCapture()

    seq, last_recog, fps, t_prev = 0, 0.0, 0.0, time.monotonic()
    while True:
        frame, seq = cam.next(seq)
        if frame is None:
            continue
        now = time.monotonic()
        # detect on a small copy (a face at the door is big), recognise on the full frame
        k = config.DET_WIDTH / frame.shape[1]
        if k < 1:
            faces = engine.detect(cv2.resize(frame, None, fx=k, fy=k, interpolation=cv2.INTER_AREA))
            faces[:, :14] /= k
        else:
            faces = engine.detect(frame)
        face = faces[0] if len(faces) and faces[0][2] >= config.MIN_FACE_PX else None

        tap = touch.get()
        if tap:
            capture.tap(*tap, frame, face, now, fb.size)
        capture.expire(now)
        if capture.active:  # taking a photo: the door is paused
            rec.reset()
            out = capture.render(fb.size, frame, face)
            capture.overlay(out, now, show_button=False)
            fb.show(out)
            preview.push(out, frame)
            continue

        if face is None or door.state in ("granted", "denied"):
            rec.reset()  # next person (or next attempt) starts a fresh average
        result = rec.take()
        if result and face is not None:
            door.update(now, True, *result, evaluated=True)
        else:
            door.update(now, face is not None)
        if face is not None and door.state == "scanning" and now - last_recog >= config.RECOG_INTERVAL:
            if rec.submit(frame, face):
                last_recog = now

        out = render(frame, fb.size, door, face, syncer.status, fps, rec.last)
        capture.overlay(out, now, show_button=True)  # always reachable, also after ACCESS DENIED
        fb.show(out)
        preview.push(out, frame)

        dt = now - t_prev
        t_prev = now
        fps = 0.9 * fps + 0.1 * (1 / dt if dt > 0 else 0)


if __name__ == "__main__":
    main()
