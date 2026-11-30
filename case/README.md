# Printable case

A wall or desk case for the door: the 3.5" touch LCD in front, the Pi Zero 2 W plugged behind it, a chin
underneath for the USB OTG adapter and plugs, and the Intelbras WCI1080P webcam bolted on top.

![front](img/assembly_front.png) ![back, cover pulled off](img/assembly_back.png)

Outer size: **90.6 × 106.5 × 25.8 mm**. The model is parametric: [`face_door_case.scad`](face_door_case.scad)
(OpenSCAD 2021.01+).

## Parts

| File | Print orientation | Notes |
|---|---|---|
| [`stl/testfit.stl`](stl/testfit.stl) | face down | First 3.5 mm of the front, ~25 min. **Print this first.** |
| [`stl/front.stl`](stl/front.stl) | face down (as exported) | bezel, walls, screw bosses; no supports |
| [`stl/back.stl`](stl/back.stl) | outer face down (as exported) | posts, vents, wall keyholes; no supports |

Suggested settings: PETG or PLA, 0.2 mm layers, 3 walls, 20 % infill. PETG is better if the door gets sun.

## Hardware

* 4 × M3 × 10 mm self-tapping screws (or M3 × 10 machine screws into heat-set inserts: set `screw_pilot = 4.0`).
* 1 × 1/4"-20 × 3/8" (9.5 mm) hex bolt for the webcam (a standard tripod thread). If it is too long for the
  camera's thread, add a washer under the camera.
* A short micro-USB OTG adapter or pigtail for the camera, and the power cable.

## Assembly

1. Plug the Pi Zero onto the LCD's header as now (Zero top side facing the LCD, header at the top).
2. Drop the LCD face down into the front part. The glass rests on the bezel, the two small ribs below the board and
   the top bosses hold it in place.
3. Connect the OTG adapter and the camera's USB plug in the chin. The camera cable comes in through the **top**
   slot (right, seen from the front), runs down the right side behind the LCD, and the power cable leaves through
   the **bottom** slot. Both slots open to the back edge, so the cables are laid in, not threaded.
4. Close with the back cover: its short pins go into the Zero's 4 holes, the two long pins into the LCD's lower
   holes, and they press the stack against the bezel. 4 screws from the back.
5. The micro-SD card stays reachable through the slot in the left wall.
6. Fix the webcam, see below.

Wall mounting: two keyholes for screws with heads up to 8 mm. Slide the case down onto them.

## Webcam fixation

The WCI1080P has a 1/4" tripod thread under its folding clip, and the body turns 360° on the clip (manual:
90.0 × 23.5 × 51 mm, pan 360°, tilt 0–90°).

1. Before closing the case, slide the hex bolt into the channel under the top wall from the back edge, head down,
   shank up through the slot. The channel is narrower than the head's corners, so the bolt cannot turn.
2. Fold the clip flat and turn it 90° under the camera, so it lies across the top (44 mm along the width, ~30 mm
   deep, it fits the 26 mm top with a small overhang at the front).
3. Screw the camera onto the bolt and tighten. The bolt slides along the slot, so the thread lines up wherever it
   is on the clip. Then turn the camera body back to face forward and tilt it to the face height.
4. Close the back cover: it also closes the channel, so the bolt cannot slide out.

Keep the clip flush with the back edge (not past it) if the case goes on a wall.

## Fit check with the components

`face_door_case.scad` also models the parts that go in the case: the LCD (glass, board, header), the Pi Zero 2 W
(SoC, ports, SD card), the OTG adapter, the webcam's USB-A plug, the power plug, both cables and the webcam with its
folded clip and the bolt. The default `part = "assembly"` shows them in place (set `explode = 30` to pull the back
off), and `part = "collisions"` intersects the case with every component: it renders empty when everything fits
(only a 0.1 mm numerical sliver at the end of the bolt channel remains).

![side](img/assembly_side.png)

The sizes not in a datasheet are estimates under "Estimates for the fit check": webcam body depth (24 mm), the
folded clip (44 × 9 × 30 mm), the OTG adapter (14 × 20 × 7.5 mm), the USB-A plug (16 × 28 × 8 mm) and the
power plug (10.5 × 18 × 7 mm). Measure yours and run the collision check again. The two micro-USB ports are only
12.6 mm apart: an OTG adapter wider than ~15 mm or a thick power plug will not fit side by side; a short OTG cable
(pigtail) always does.

## Measure before printing

These come from the common MPI3501 / Waveshare 3.5" (A) board and the Pi Zero drawing. Check yours with a caliper
and change the values at the top of the `.scad` if needed:

| Parameter | Default | What it is |
|---|---|---|
| `lcd_pcb` | 85.6 × 56.0 | LCD board outline |
| `lcd_glass_h` | 4.5 | from the board's front face to the touch surface |
| `lcd_aa`, `lcd_aa_center` | 73.4 × 49.0 at (42.8, 28.0) | visible area and its centre from the board's bottom-left, seen from the front with the header on top |
| `header_gap` | 11 | gap between the LCD board and the Zero |
| `chin` | 38 | room under the LCD; make it longer if your OTG adapter + USB plug are longer than ~60 mm |

The test-fit print shows if the board fits and if the window lines up with the picture.

## Screen orientation

The case holds the board with the header at the top. If the picture or the touch come out upside down after you
assemble it, set in the door app's `.env`:

```
ROTATE=180
TOUCH_CAL=520,3750,3650,450
```

## Rebuild the STLs

```
openscad -D 'part="front"'   -o stl/front.stl   face_door_case.scad
openscad -D 'part="back"'    -o stl/back.stl    face_door_case.scad
openscad -D 'part="testfit"' -o stl/testfit.stl face_door_case.scad
```
