"""Pulls registered people from the register app and keeps embeddings cached.

Only the photo of a NEW person is downloaded and embedded (once); the result
is cached on disk, so restarts are instant and the register app is only hit
with one small JSON request per poll.
"""
import json
import logging
import os
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urljoin

import cv2
import numpy as np

import config
from faces import EMB_DIM, REC_MODEL

log = logging.getLogger("sync")
CACHE = os.path.join(config.DATA_DIR, "gallery.npz")


def _get(url):
    req = urllib.request.Request(url)
    if config.API_TOKEN and url.startswith(config.REGISTER_URL):
        req.add_header("Authorization", "Bearer " + config.API_TOKEN)
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.read()


def upload_pending(jpeg):
    """Send a photo taken on the door to the register app, where it waits for a name."""
    import base64
    body = json.dumps({"photo": "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()}).encode()
    req = urllib.request.Request(config.REGISTER_URL + "/api/pending", body, method="POST")
    req.add_header("Content-Type", "application/json")
    if config.API_TOKEN:
        req.add_header("Authorization", "Bearer " + config.API_TOKEN)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


class Syncer(threading.Thread):
    def __init__(self, engine, gallery):
        super().__init__(daemon=True, name="sync")
        self.engine, self.gallery = engine, gallery
        self.cache = {}  # id -> (name, feat or None if no face found)
        self.status = "starting"
        self._load()

    def _load(self):
        try:
            d = np.load(CACHE, allow_pickle=False)
            if "model" not in d or str(d["model"]) != REC_MODEL:
                log.info("face model changed to %s: re-embedding all photos", REC_MODEL)
                return
            meta = json.loads(str(d["meta"]))
            for (pid, name, ok), feat in zip(meta, d["feats"]):
                self.cache[pid] = (name, feat if ok else None)
            self._publish()
            log.info("loaded %d cached faces", len(self.cache))
        except FileNotFoundError:
            pass
        except Exception as e:
            log.warning("cache unreadable, rebuilding: %s", e)

    def _save(self):
        os.makedirs(config.DATA_DIR, exist_ok=True)
        meta = [(pid, n, f is not None) for pid, (n, f) in self.cache.items()]
        feats = np.array([f if f is not None else np.zeros(EMB_DIM, np.float32) for _, f in self.cache.values()], np.float32).reshape(-1, EMB_DIM)
        tmp = CACHE + ".tmp.npz"
        np.savez(tmp, meta=json.dumps(meta), feats=feats, model=REC_MODEL)
        os.replace(tmp, CACHE)

    def _publish(self):
        good = [(pid, n, f) for pid, (n, f) in self.cache.items() if f is not None]
        self.gallery.replace(
            [g[0] for g in good],
            [g[1] for g in good],
            np.array([g[2] for g in good], np.float32).reshape(-1, EMB_DIM),
        )

    def sync_once(self):
        remote = json.loads(_get(config.REGISTER_URL + "/api/faces"))
        remote_ids = {p["id"] for p in remote}
        changed = False
        for pid in list(self.cache):
            if pid not in remote_ids:
                log.info("removed %s", self.cache.pop(pid)[0])
                changed = True
        for p in remote:
            if p["id"] in self.cache:
                continue
            raw = np.frombuffer(_get(urljoin(config.REGISTER_URL + "/", p["photoUrl"])), np.uint8)
            img = cv2.imdecode(raw, cv2.IMREAD_COLOR)
            feat = self.engine.embed_photo(img) if img is not None else None
            self.cache[p["id"]] = (p["name"], feat)
            changed = True
            if feat is None:
                log.warning("no face found in the photo of %s, re-register with a clearer photo", p["name"])
            else:
                log.info("added %s", p["name"])
        if changed:
            self._save()
            self._publish()
        self.status = f"{len(self.gallery.ids)} people"

    def run(self):
        while True:
            try:
                self.sync_once()
            except urllib.error.HTTPError as e:
                self.status = "token rejected" if e.code == 401 else f"sync error {e.code}"
                log.warning("sync failed: HTTP %s from %s%s", e.code, config.REGISTER_URL,
                            " (check API_TOKEN)" if e.code == 401 else "")
            except Exception as e:
                self.status = "offline (cached)"
                log.warning("sync failed: %s", e)
            time.sleep(config.SYNC_INTERVAL)
