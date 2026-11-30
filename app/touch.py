"""Resistive touchscreen (ADS7846 on the 3.5" SPI LCD) read straight from evdev.

No extra dependencies: input_event structs are unpacked from /dev/input/eventN.
Raw ADC values (0-4095) are mapped to LCD pixels with TOUCH_CAL
("raw x at left edge, raw x at right edge, raw y at top edge, raw y at bottom edge").
Each completed tap (press + release) is queued as (x, y) in screen pixels.
"""
import glob
import logging
import os
import queue
import struct
import threading
import time

import config

log = logging.getLogger("touch")
EV_KEY, EV_ABS, ABS_X, ABS_Y, BTN_TOUCH = 1, 3, 0, 1, 330
EVENT = struct.Struct("llHHi")  # struct input_event on this (32-bit) userland


def find_device():
    for path in sorted(glob.glob("/sys/class/input/event*/device/name")):
        try:
            with open(path) as f:
                name = f.read().strip()
        except OSError:
            continue
        if config.TOUCH_NAME.lower() in name.lower():
            return "/dev/input/" + path.split("/")[4]
    return None


class Touch(threading.Thread):
    def __init__(self, size):
        super().__init__(daemon=True, name="touch")
        self.w, self.h = size
        self.cal = [float(v) for v in config.TOUCH_CAL.split(",")]
        self.taps = queue.Queue(maxsize=4)

    def _to_screen(self, rx, ry):
        x0, x1, y0, y1 = self.cal
        x = (rx - x0) / (x1 - x0) * self.w
        y = (ry - y0) / (y1 - y0) * self.h
        return min(max(int(x), 0), self.w - 1), min(max(int(y), 0), self.h - 1)

    def get(self):
        """Next tap (x, y) in screen pixels, or None."""
        try:
            return self.taps.get_nowait()
        except queue.Empty:
            return None

    def run(self):
        while True:  # the touch driver can appear later than the app at boot: keep retrying
            dev = find_device()
            if not dev:
                time.sleep(5)
                continue
            log.info("touchscreen %s", dev)
            try:
                self._read(dev)
            except OSError as e:
                log.warning("touchscreen lost (%s), retrying", e)
                time.sleep(2)

    def _read(self, dev):
        x = y = None
        xs, ys, touching = [], [], False
        with open(dev, "rb", buffering=0) as f:
            while True:
                _, _, typ, code, val = EVENT.unpack(os.read(f.fileno(), EVENT.size))
                if typ == EV_ABS and code == ABS_X:
                    x = val
                    if touching:
                        xs.append(val)
                elif typ == EV_ABS and code == ABS_Y:
                    y = val
                    if touching:
                        ys.append(val)
                elif typ == EV_KEY and code == BTN_TOUCH:
                    if val:
                        touching, xs, ys = True, [], []
                    else:
                        touching = False
                        # median of the samples while pressed: resistive panels are noisy at press/release
                        rx = sorted(xs)[len(xs) // 2] if xs else x
                        ry = sorted(ys)[len(ys) // 2] if ys else y
                        if rx is not None and ry is not None:
                            tap = self._to_screen(rx, ry)
                            log.debug("tap raw=(%s,%s) screen=%s", rx, ry, tap)
                            try:
                                self.taps.put_nowait(tap)
                            except queue.Full:
                                pass
