"""Direct Linux framebuffer output: no X11, no browser, no SDL.

Renders straight into /dev/fbN (works for SPI TFT hats like 3.5" ILI9486 on
fb1, and HDMI/DSI screens on fb0). Plus an optional MJPEG preview over HTTP
that only encodes frames while somebody is watching.
"""
import glob
import logging
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2
import numpy as np

import config

log = logging.getLogger("display")


def _sys(fb, attr):
    with open(f"/sys/class/graphics/{os.path.basename(fb)}/{attr}") as f:
        return f.read().strip()


def find_lcd():
    """The fb number of the SPI LCD changes between boots (fb0 or fb1 depending on
    driver load order), so pick it by driver name: SPI TFT drivers are "fb_<chip>"
    (e.g. fb_ili9486). Falls back to the last framebuffer (HDMI/DSI screens)."""
    fbs = sorted(glob.glob("/dev/fb[0-9]*"))
    for fb in fbs:
        try:
            if _sys(fb, "name").startswith("fb_"):
                return fb
        except OSError:
            pass
    return fbs[-1] if fbs else None


def quiet_console(tty="/dev/tty1"):
    """The Linux text console shares the LCD framebuffer: hide its blinking cursor,
    clear it and disable console screen blanking so it never draws over the UI."""
    try:
        with open(tty, "w") as t:
            t.write("\033[?25l\033[2J\033[H\033[9;0]")
        log.info("console cursor hidden on %s", tty)
    except OSError as e:
        log.info("could not quiet console (%s)", e)


class Framebuffer:
    def __init__(self, path):
        if path == "auto":
            path = find_lcd() or "none"
        self.path = path
        self.fd = None
        if path == "none":
            log.info("no framebuffer, preview stream only")
            return
        w, h = map(int, _sys(path, "virtual_size").split(","))
        self.bpp = int(_sys(path, "bits_per_pixel"))
        stride = int(_sys(path, "stride")) if os.path.exists(f"/sys/class/graphics/{os.path.basename(path)}/stride") else w * self.bpp // 8
        self.w, self.h, self.stride = w, h, stride
        self.fd = os.open(path, os.O_RDWR)
        log.info("framebuffer %s %dx%d %dbpp", path, w, h, self.bpp)

    @property
    def size(self):
        """Logical canvas size (after rotation)."""
        if self.fd is None:
            return (480, 320)
        return (self.h, self.w) if config.ROTATE in (90, 270) else (self.w, self.h)

    def show(self, bgr):
        if self.fd is None:
            return
        if config.ROTATE:
            bgr = cv2.rotate(bgr, {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}[config.ROTATE])
        if self.bpp == 16:
            px = cv2.cvtColor(bgr, cv2.COLOR_BGR2BGR565)  # RGB565 little-endian, what fbtft expects
        elif self.bpp == 32:
            px = cv2.cvtColor(bgr, cv2.COLOR_BGR2BGRA)
        else:
            px = bgr
        buf = px.reshape(self.h, -1)
        if buf.shape[1] != self.stride:
            pad = np.zeros((self.h, self.stride), np.uint8)
            pad[:, : buf.shape[1]] = buf
            buf = pad
        os.pwrite(self.fd, buf.tobytes(), 0)


class Preview:
    """GET /             -> MJPEG stream of exactly what the LCD shows.
    GET /snapshot.jpg -> one raw camera frame (no overlay): save it and register it,
                         a photo taken by the door camera itself matches best."""

    def __init__(self, port):
        self.jpeg = None
        self.raw = None
        self.watchers = 0
        self.cond = threading.Condition()
        if not port:
            return
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path.split("?")[0] == "/snapshot.jpg":
                    raw = outer.raw
                    if raw is None:
                        self.send_error(503, "no camera frame yet")
                        return
                    if config.MIRROR:
                        raw = cv2.flip(raw, 1)  # undo the selfie mirror: a true photo
                    ok, j = cv2.imencode(".jpg", raw, [cv2.IMWRITE_JPEG_QUALITY, 92])
                    self.send_response(200)
                    self.send_header("Content-Type", "image/jpeg")
                    self.send_header("Content-Disposition", 'inline; filename="door-camera.jpg"')
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(j.tobytes())
                    return
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=f")
                self.end_headers()
                outer.watchers += 1
                try:
                    while True:
                        with outer.cond:
                            outer.cond.wait(2)
                            j = outer.jpeg
                        if j:
                            self.wfile.write(b"--f\r\nContent-Type: image/jpeg\r\n\r\n" + j + b"\r\n")
                except (BrokenPipeError, ConnectionResetError):
                    pass
                finally:
                    outer.watchers -= 1

        srv = ThreadingHTTPServer(("0.0.0.0", port), H)
        srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, daemon=True, name="preview").start()
        log.info("preview stream on :%d", port)

    def push(self, bgr, raw=None):
        self.raw = raw  # just a reference: encoded only when /snapshot.jpg is requested
        if self.watchers <= 0:
            return  # zero cost when nobody is watching
        ok, j = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, 70])
        with self.cond:
            self.jpeg = j.tobytes() if ok else None
            self.cond.notify_all()
