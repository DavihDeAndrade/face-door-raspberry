# Face Door — Raspberry Pi

Face-recognition door simulator for a **Raspberry Pi 3** (1 GB, 32-bit Raspberry Pi OS) with a USB camera and a 3.5" SPI LCD.
It shows the live camera on the LCD with a LOCKED / SCANNING / GRANTED / DENIED status, and recognises people registered in the
[face-door-register](https://github.com/DavihDeAndrade/face-door-register) app from a single photo each.

```
register app ◄── polls every 15 s (small JSON) ── door app (Pi)
                                                    │ downloads NEW photos once, embeds them, caches on disk
                                                    USB cam ─► YuNet ─► SFace ─► LCD framebuffer
```

## Why it is light

* **Models:** OpenCV-zoo YuNet face detector (0.1 MB) and SFace recognizer (128-d, 19 MB fp16), converted to **ncnn**
  (`tools/convert_models.sh`), a NEON-optimised engine. The only armv7 OpenCV wheels (piwheels) have no NEON:
  1.8 s detect / 4.3 s recognise on a Pi 3, versus ~20–85 ms / 351 ms with ncnn. OpenCV is used only for camera, resize and drawing.
* Detection runs on a 160 px copy of each frame; recognition runs in its own thread, throttled, on the full frame.
* Display writes RGB565 straight into the Linux framebuffer (no X11/browser). MJPEG preview on `:8080` only encodes while watched.
* ~13 fps, ~85–115 MB RAM.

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

LCD preview from another machine: `http://<pi-ip>:8080`. If the token is wrong, the LCD status line shows `token rejected`;
without network the door keeps working with the cached faces (`offline (cached)`).

Starts on boot (`restart: unless-stopped`). The LCD is found by driver name (its `/dev/fbN` number changes between boots).

| Var | Default | |
|---|---|---|
| `REGISTER_URL` | `https://face-door-register.vercel.app` | Register app base URL |
| `API_TOKEN` | required | Must match the register app |
| `FRAMEBUFFER` | `auto` | Finds the SPI LCD by driver name; or `/dev/fbN`, `none` |
| `ROTATE` | 0 | 0/90/180/270 |
| `MATCH_THRESHOLD` | 0.40 | Cosine similarity; higher is stricter |
| `CONFIRM_HITS` / `DENY_MISSES` | 2 / 4 | Recognitions needed to grant / deny |

Access events are appended to `/data/access.log` in the `door-data` volume.

**Limitation:** no liveness check — a printed photo of a registered person can open the door. Fine for a simulation, not for a real lock.
