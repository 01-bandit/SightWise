# SightWise — Claude Code project notes

Smart glasses for visually impaired users (FYP, FAST-NUCES). Raspberry Pi 4 4GB runs YOLO (Ultralytics NCNN),
Vosk ASR, TTS, Tesseract OCR, currency classifier, GPS/OSM navigation. v3 goal: proactive hazard alerts while
walking. **Report due Dec 6, 2026. Final demo Dec 10, 2026 (freeze Dec 8).** Sole developer: Muhammad Hammad ur Rehman.

**Read `HANDOFF.md` first** (current state, open questions, next action). Full plan + decision log D1–D30:
`plans/pending/sightwise-v3-demo.md`. Wire lengths: `docs/wiring_lengths.md` (headband-era, must be redone for D26).

## How the user wants to work (always)
- Explain every line of code you write: why it exists and what it does to the system. Reteach fundamentals with
  resources (YouTube, articles, papers). He learns by doing and wants under-the-hood detail and the math.
- Plan → ask → approve → execute. No implementation without his go-ahead. Ask before commits/pushes unless he said so.
- He writes English, sometimes Roman Urdu.
- Verify before claiming done: run it, show the output. For CAD, every check must be shown able to fail.

## Hardware (decisions in the plan; D26–D30 are the newest)
- Form factor: glasses-mounted sensor pod + neck unit worn high at the nape (Pi, 2S 18650 + HW-391 BMS, 3A fuse,
  INA219 0x40, KCD1, XL4015 5.1 V, PAM8403, 30 mm fan on GPIO17, shutdown button GPIO27, SPH0645 I2S mic, NEO-M8N GPS).
- Pod: ToF L + ToF R (VL53L0X, I2C 0x29 → readdressed via XSHUT) at the hinges, level, 10–12° outward;
  HC-SR04 forward 5–8° down; Camera Module 3 forward ~12° down. Speakers: 20 mm 8 Ω per temple arm, open-ear.
- No new parts beyond the shopping list. Camera FFC is 50 cm → neck unit must sit high at the nape.
- Pinout: wiring diagram artifact https://claude.ai/artifact/WryCGpvtEDoQrc3HgvnEJ4 (pinout valid; headband artboard stale).

## Machines
- Laptop: Fedora, user `Bandit`, this repo. Pi: hostname `SightWise`, user `bandit`, code `/home/bandit/sightwise`,
  venv `/home/bandit/sightwise/venv` (system site packages). `.local` names don't resolve: `export SW_PI=bandit@<Pi IP>`.
- `sightwise.service` is DISABLED on the Pi until the Dec 8 freeze (`sudo systemctl enable --now sightwise.service`).
- Pi audio out `plughw:Headphones`, mic `plughw:CARD=sph0645` (S32_LE, left channel). I2C today: 0x29 only.

## Commands
- Deploy: `./tools/deploy.sh` (push; `--dry-run`; `pull docs`). Excludes venv/, data/, cache/, cad/, plans/, .git/.
- Baseline probe (on the Pi, service stopped): `venv/bin/python tools/latency_probe.py --seconds 60` → `docs/baseline.md`.
- CAD (laptop): `cd cad && python front_pod.py && python rear_module.py && python fov_check.py && python plate.py`;
  previews `python render.py front|rear`. Needs CadQuery: `python3 -m venv ~/.venvs/cad && ~/.venvs/cad/bin/pip install cadquery trimesh matplotlib`
  (if Fedora's Python is too new for the cadquery-ocp wheels: `uv venv --python 3.12 ~/.venvs/cad`).
  Outputs in `cad/exports/` (gitignored). STEP opens in FreeCAD (`flatpak run org.freecad.FreeCAD file.step`).
- Printer: 256 mm cube, PLA, single print, no test coupon → slotted holes, foam, generous clearance.

## Repo map
- `main.py`, `core/` (command_router, conversation, model_manager), `hardware/` (camera, speaker, microphone, gps),
  `modules/` (indoor/outdoor detectors, ocr, currency, outdoor navigation/router, sensors/distance), `models/`, `data/`.
- `cad/` parametric CadQuery: `parts.py` (all dimensions + sources), `geom.py`, headband v1 (`front_pod.py`,
  `rear_module.py`, superseded by D26 but the tilting-holder and fit/collision/ray-check code is reusable).
- `tools/` deploy + probes. `docs/` results. `plans/pending/` the v3 plan.

## Gotchas
- A Token Optimizer plugin hook blocks image reads in some Claude sessions; if so, verify geometry numerically and
  send renders to the user instead of bypassing the hook.
- An onboarding hook may ask unrelated questions (framework/OS/app type); they don't apply to SightWise.
- Camera owned by one process at a time: stop `sightwise.service` before probes.
