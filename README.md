# Face Door — Raspberry Pi

Face-recognition door simulator for a **Raspberry Pi Zero 2 W** or **Pi 3** (32-bit Raspberry Pi OS) with a USB camera and a 3.5" SPI LCD.
It shows the live camera on the LCD with a LOCKED / SCANNING / GRANTED / DENIED status, and recognises people registered in the
[face-door-register](https://github.com/DavihDeAndrade/face-door-register) app from a single photo each.

```
register app ◄── polls every 15 s (small JSON) ── door app (Pi)
                                                    │ downloads NEW photos once, embeds them, caches on disk
                                                    USB cam ─► YuNet ─► MobileFaceNet ─► LCD framebuffer
```

## Why it is light

* **Models**, converted to **ncnn** (`tools/convert_models.sh`), a NEON-optimised engine:
  * detector: OpenCV-zoo YuNet (0.1 MB);
  * recognizer: InsightFace **w600k_mbf** (MobileFaceNet trained on WebFace600K, 512-d, 6.8 MB, 0.89 GFLOPs).
    InsightFace pretrained models are licensed for **non-commercial research** use.
  The only armv7 OpenCV wheels (piwheels) have no NEON (1.8 s detect / 4.3 s recognise on a Pi 3), so OpenCV is used only
  for camera, resize and drawing.
* Camera at 640×480; detection runs on a 160 px copy of each frame; recognition runs in its own thread on the full-resolution face.
* Display writes RGB565 straight into the Linux framebuffer (no X11/browser). MJPEG preview on `:8080` only encodes while watched.
* Pi Zero 2 W: ~17 fps on the LCD, detection ~70 ms, recognition ~290 ms, ~80 MB RAM.

## Metrics

Accuracy, precision, recall, FAR, FRR, latency and CPU are in [docs/METRICS.md](docs/METRICS.md). At the current
cut-off: on LFW **FAR 0 %**, FRR 20 % (single photo vs single photo), decision in 1.1 s (grant) / 1.6 s (deny) on a
Pi Zero 2 W.

Compared with the classic OpenCV baseline (Haar cascade + LBPH) on the same data: EER **0.5 % vs 33 %**, and at
FAR 0.1 % recall **99 % vs 10 %**. Details in [docs/BASELINE.md](docs/BASELINE.md).

## Matching (and look-alikes)

* Each recognition embeds the face; the door decides on the **average of the last 3 embeddings** of the face in front of it
  (`AVG_WINDOW`), and opens after **2 consecutive** averaged matches (`CONFIRM_HITS`). One blurry frame can't open the door.
* Cut-off `MATCH_THRESHOLD = 0.50` (cosine). Measured: a look-alike friend scored 0.41 against the owner's photo
  (0.46 with the previous SFace model, which let him in at the old 0.40 cut-off); strangers score below 0.15.
* The LCD status line shows the best match and its score while a face is in view, e.g. `Davih 0.63`, to tune the cut-off.
* **Best accuracy: register 2–4 photos per person taken by the door camera itself** (same light, angle and lens). Open
  `http://<pi>:8080/snapshot.jpg` while the person stands in front of the door, save it, and register it in the register app
  under the same name. A person can have several photos; the best-matching one counts.

## Taking a photo on the door (touchscreen)

The LCD's resistive touchscreen (ADS7846) is read directly from evdev (`app/touch.py`, no extra packages).

1. Tap **PHOTO** (top-right). It is always on screen, also right after ACCESS DENIED.
2. **Photo mode**: the live view stays on (the door is paused) so the person can find the best angle; the face box turns
   green when a face is in view. Tap **CAPTURE**, or **CANCEL** to go back (photo mode closes by itself after 60 s).
3. The captured frame freezes: **SAVE**, or **DISCARD** to go back to photo mode and try another angle
   (unanswered after 30 s: dropped).
4. SAVE uploads it to the register app's **"Taken at the door"** list, where someone gives it a name; it then becomes a
   registered face and the door syncs it like any other.

Calibration (`TOUCH_CAL`, raw ADC values at the left, right, top and bottom edges) was measured on this 3.5" panel;
re-measure it if a different screen is used. Photos taken by the door camera match best, so this is also the easiest way
to add more photos of a person who is sometimes not recognised.

## One-time Pi setup (Raspberry Pi OS trixie 32-bit)

```bash
# 3.5" SPI LCD (ILI9486, 480x320); add to /boot/firmware/config.txt, then reboot:
#   dtparam=spi=on
#   dtoverlay=piscreen,speed=16000000,rotate=90
# small SD card: zram-only swap instead of the /var/swap file
printf "[Main]\nMechanism=zram\n" | sudo tee /etc/rpi/swap.conf.d/90-zram-only.conf
# Docker from Debian (no 32-bit ARM builds from docker.com); the CLI is a separate package on trixie
sudo apt-get install -y --no-install-recommends docker.io docker-cli docker-compose docker-buildx
sudo usermod -aG docker $USER
```

## Configure

The register app runs on Vercel (`https://face-door-register.vercel.app`). Create `.env` next to `docker-compose.yml` (never committed):

```bash
cp .env.example .env
nano .env        # API_TOKEN = the register app's API_TOKEN
```

To use the register app's Docker compose on this same Pi instead, set `REGISTER_URL=http://host.docker.internal:3000`.

## Run

```bash
docker compose up -d --build
docker compose logs -f
```

LCD preview from another machine: `http://<pi-ip>:8080` (or `http://grimaldo.local:8080`). If the token is wrong, the LCD status line shows `token rejected`;
without network the door keeps working with the cached faces (`offline (cached)`).

Starts on boot (`restart: unless-stopped`). The LCD is found by driver name (its `/dev/fbN` number changes between boots).

| Var | Default | |
|---|---|---|
| `REGISTER_URL` | `https://face-door-register.vercel.app` | Register app base URL |
| `API_TOKEN` | required | Must match the register app |
| `FRAMEBUFFER` | `auto` | Finds the SPI LCD by driver name; or `/dev/fbN`, `none` |
| `ROTATE` | 0 | 0/90/180/270 |
| `MATCH_THRESHOLD` | 0.50 | Cosine similarity of the averaged embedding; higher is stricter |
| `AVG_WINDOW` | 3 | Recognitions averaged before each decision |
| `CONFIRM_HITS` / `DENY_MISSES` | 2 / 4 | Averaged decisions needed to grant / deny |
| `TOUCH_CAL` | `3750,520,450,3650` | Touch calibration: raw x at left/right, raw y at top/bottom |
| `FRAMING_SECONDS` / `REVIEW_SECONDS` | 60 / 30 | Photo mode / a captured photo without an answer is closed after this |
| `MIN_FACE_PX` | 100 | Minimum face width (camera pixels); farther faces are not recognised |

Access events are appended to `/data/access.log` in the `door-data` volume.

**Limitation:** no liveness check — a printed photo of a registered person can open the door. Fine for a simulation, not for a real lock.
