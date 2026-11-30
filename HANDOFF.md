# SightWise v3 — handoff (2026-11-30 19:30 PKT) — for Claude Code on the laptop

Read this first, then `CLAUDE.md` (working rules, commands) and `plans/pending/sightwise-v3-demo.md`
(plan, **Re-plan (2026-11-30)** table, decisions D1–D38).
Companion doc: https://claude.ai/artifact/JmGnnTVAxU3WgegN3GnYwt · Wiring diagram v3: https://claude.ai/artifact/WryCGpvtEDoQrc3HgvnEJ4 (pinout valid; headband artboard stale since D26).
Copies of this file: repo `HANDOFF.md` and claude.ai Project doc `claude/iteration3_handoff.md` (keep identical).

## Goal and dates
- Proactive SightWise: hazards announced automatically while walking (beeps from range sensors, short phrases from the camera); "what's in front", reading (English + Urdu) and currency on request.
- Report due **Dec 6** (user's template still not received: needed by Dec 4). Demo **Dec 10**, freeze **Dec 8**. Day-by-day plan: the Re-plan table in the plan.

## Latest (19:30): frame is now a clip-on bar (D39–D41)
- The user rejected the v2 full frame (cluttered, uncomfortable; he wears prescription glasses). **v3 = slim sensor bar that clamps onto his own glasses' top rim** (`cad/clipbar.py`, `cad/checks_v3.py`: all 8 checks pass, `--prove` 11/11). ToF sensors in pods on the glasses' arms behind the hinges; speakers in pods on the arms. Renders `cad/exports/v3_*.png`.
- His glasses (from his photos, 2026-11-30): thin black metal full rim, lens ~48 x 36, bridge ~20, rim top ~13 mm above the pupils → `clipbar.FRAMES[0]`. HC-SR04 pins stand straight up: cut to 3 mm before soldering (envelope in `glasses.sensor_bodies`).
- Camera ribbon length unknown (stock 20 cm vs 50 cm): both routes designed — direct ribbon (slack 65 mm) or CSI→HDMI adapter pod on the right arm + adapter inside the neck unit behind an HDMI window. Ribbon now: stock 15 cm in hand, 50 cm on order (2026-11-30) → 50 cm direct route is primary; backup = 15 cm to the arm adapter pod (126 mm needed, slack 24, checked in `checks_v3.py wiring`). Parts list ordered via his contact (see thread). He is collecting design references with `docs/design_reference_prompt.md`; restyle the bar from those before printing. Waiting on his OK to print.
- **The Pi went offline at ~18:33 during `tools/probes/camera_modes.py`** (no ping). Ask him to check power/cable, then re-run the probe.
- v2 (`glasses.py`, `checks_v2.py`) stays in the repo for reference; D32's frame is superseded.

## Decisions taken on 2026-11-30 (D31–D38 in the plan)
- **D31 C++:** sw-reflex in C++ = VL53L0X x2 driver (i2c-dev), HC-SR04 (libgpiod), arbiter, ALSA audio, ZMQ. Camera + YOLO stay Python for the demo; C++ NCNN detector is post-demo.
- **D32 frame:** full printed sports-style frame: brow bar with the sensors, straight temples with splay pivot (-4…+16°), elastic band through the temple tips, 3 nose saddles (S/M/L) printed together, sliding speaker pods. Head sizes from published anthropometrics (`cad/anthro.py`), no measurements.
- **D33 angles (user 1.70 m, sensor row 1.60 m):** camera 13° down (ground from 2.42 m), HC-SR04 7° down (ground at 3.97 m), ToF level + 11° outward in fixed pockets.
- **D34 harness:** soldered 26-28 AWG, 16 wires (12 sensor + 4 speaker) to one 16-pin connector at the neck unit.
- **D35:** camera is 28 mm right of the nose bridge (the HC-SR04 bay is over the nose).
- **D36 FFC:** 435 of 500 mm used, slack 65 mm (60 needed) → neck unit worn with its top edge at the nape hairline, max 10 mm lower. FFC exits the neck unit's outer wall in front of the CSI connector.
- **D37:** single print validated by `cad/checks_v2.py` (8 checks) + `--prove` (13 broken designs, all caught).
- **D38:** ~116 g on the head; the elastic band + brow foam carry it. Print with 2-3 walls, 10-15 % infill.

## Status
- **Phase 0: done.** Folder renamed `pi_code` → `sightwise` (a `pi_code` symlink is left in `~/Desktop/SightWise`); git repo with history (import → cleanup → tools/CAD/docs → requirements + baseline). Pi at **10.42.0.254** (laptop Ethernet share), key-based SSH works: `export SW_PI=bandit@10.42.0.254`.
- **Baseline (5 V/3 A wall adapter, throttled=0x0):** indoor frame 316 ms p50 (capture 120 + detect 196), outdoor 416 ms (116 + 299), espeak first audio 20 ms p50, aplay start 138 ms. On the laptop's USB-A port it was 549/679 ms with under-voltage (`docs/baseline_laptop_usb.md`): **never power the Pi from a laptop port again.**
- **CAD v2: done, all checks pass, waiting for the user's review.** Files: `cad/anthro.py` (head models + sources), `cad/glasses.py` (frame, cradles, temples, saddles, pods), `cad/neck_unit.py`, `cad/checks_v2.py`, `cad/render_v2.py`. Renders in `cad/exports/v2_*.png`, check reports `v2_checks_report.txt`, `v2_prove_report.txt`, plate STL `v2_plate_all_parts.stl`.
- Wire lengths redone: `docs/wiring_lengths.md`.
- Parts NOT bought yet. Report template not received.

## Open questions for the user
1. Glasses arm marking + photos (for the clip), then OK to print the v3 clip-on bar.
2. Parts purchase date (blocks Phase 8 assembly from Dec 3).
3. Report template (needed by Dec 4).
4. Optional hedge: a 1 m camera FFC (~Rs 300-500) would remove the tightest constraint (D36). D29 says no new parts, so only if he agrees.

## Next action (in order, each with the user's go-ahead)
1. User approves v3 → slice `cad/exports/v3_plate_all_parts.stl` in PrusaSlicer (PLA, 0.2 mm, 2-3 walls, 10-15 % infill, no supports needed) → print.
2. Phase 1 probes on the Pi (camera modes, TTS bench, RAM, Urdu OCR) and Phase 3.1-3.2 (720p stream + still, class map).
3. sw-reflex C++ (Phase 4, D31).
4. Then the Re-plan table day by day.

## Environment
- Laptop: Fedora, user `Bandit`, repo `~/Desktop/SightWise/sightwise`. CAD venv `~/.venvs/cad` (Python 3.12: cadquery 2.8, trimesh, rtree, networkx, matplotlib). FreeCAD via Flatpak; PrusaSlicer.
- Pi 4 4GB, Raspberry Pi OS 64-bit, Python 3.13.5, `bandit@10.42.0.254`, `/home/bandit/sightwise`, venv with system site packages (versions in `requirements-pi.txt`, full list `docs/pip_freeze_pi_2026-11-30.txt`). `sightwise.service` disabled until the freeze.

## Current code (unchanged since Nov 24)
- Vosk ASR, espeak-ng + aplay, Tesseract OCR, currency `.pt`, Ultralytics NCNN (indoor `indoor_v2a_416_fp16`, outdoor `outdoor_512_fp32`), GPS NEO-M8N + OSM navigation.
- Problems: 12 MP continuous capture (120 ms/frame); SafetyMonitor and Speaker fight over aplay; navigation blocks commands; "goodbye" stops everything; duplicate outdoor classes.

## Skills review
- ✅ verification: every CAD check was proven able to fail (13 broken designs caught) before being trusted; baseline re-run once the power fault was found.
- ✅ the checks found real design faults that would have cost the single print: frame exported front-face-down, duct/bosses hanging in the print orientation, 0.6 mm walls around the temple pivot, saddles placed inside the nose, a 39 mm FFC slack.
- ⚠️ head sizes are population averages, not measurements: the adjustments (3 saddles, splay, sliding pods, band) are the safety net.
