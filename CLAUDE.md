# SightWise — Claude Code project notes

Smart glasses for visually impaired users (FYP, FAST-NUCES). Raspberry Pi 4 4GB runs YOLO (Ultralytics NCNN),
Vosk ASR, TTS, Tesseract OCR, currency classifier, GPS/OSM navigation. v3 goal: proactive hazard alerts while
walking. **Report due Dec 6, 2026. Final demo Dec 10, 2026 (freeze Dec 8).** Sole developer: Muhammad Hammad ur Rehman.

**Read `HANDOFF.md` first** (current state, open questions, next action). Full plan + decision log D1–D43 (re-plan table dated 2026-11-30):
`plans/pending/sightwise-v3-demo.md`. Wire lengths: `docs/wiring_lengths.md` (from `cad/checks.py wiring`).

## HARD RULE (user, 2026-11-30): ask before ANY change
- Ask Hammad and wait for an explicit yes before changing anything: code, CAD, docs, plan, files on the
  Pi, deleting or moving files, commits. If you need information, ask first and record the answer here.
  Plans, questions, analysis and running read-only checks are fine without asking.

## How the user wants to work (always)
- Explain every line of code you write: why it exists and what it does to the system. Reteach fundamentals with
  resources (YouTube, articles, papers). He learns by doing and wants under-the-hood detail and the math.
- Plan → ask → approve → execute. No implementation without his go-ahead. Ask before commits/pushes unless he said so.
- He writes English, sometimes Roman Urdu.
- Verify before claiming done: run it, show the output. For CAD, every check must be shown able to fail.

## Hardware (decisions in the plan; D42–D43 are the newest)
- Form factor: glasses-mounted sensor pod + neck unit worn high at the nape (Pi, 2S 18650 + HW-391 BMS, 3A fuse,
  INA219 0x40, KCD1, XL4015 5.1 V, PAM8403, 30 mm fan on GPIO17, shutdown button GPIO27, SPH0645 I2S mic, NEO-M8N GPS).
- Glasses (D42): ONE printed part on a bought plastic frame (~52-18-140, not bought yet as of Nov 30): brow enclosure on
  the top rim with both ToF pockets at its ends (level, 11° out) + wire tunnel + one cable out of the left end; HC-SR04
  housing over the nose bridge (7° down); camera housing at the right lens's top outer corner (13° down). Angles ±4°
  via shim strips (HC) / washers (camera). Speaker pods clip on the arms. Held by foam tape + 2 zip ties + the band.
  Glasses cable: 11 sensor wires + 4 speaker = 15 of the 16-pin connector. User 1.70 m (D33). C++ sw-reflex (D31).
- Neck unit (D43): chamfered box, rocker + button on top, USB-C on the outer face, GPS under the cap.
- No new parts beyond the shopping list. Camera FFC: 50 cm on order (420 mm used, slack 80); stock 15 cm + CSI-HDMI
  adapter is the backup. Rule: never undersize, larger dimension wins (parts.py).
- Pinout: wiring diagram artifact https://claude.ai/artifact/WryCGpvtEDoQrc3HgvnEJ4 (pinout valid; headband artboard stale).

## Machines
- Laptop: Fedora, user `Bandit`, this repo. Pi: hostname `SightWise`, user `bandit`, code `/home/bandit/sightwise`,
  venv `/home/bandit/sightwise/venv` (system site packages). Pi IP **10.42.0.254** (laptop Ethernet share), SSH key set up:
  `export SW_PI=bandit@10.42.0.254`. Power the Pi from a 5 V/3 A adapter, never a laptop port (under-voltage halved the speed).
- `sightwise.service` is DISABLED on the Pi until the Dec 8 freeze (`sudo systemctl enable --now sightwise.service`).
- Pi audio out `plughw:Headphones`, mic `plughw:CARD=sph0645` (S32_LE, left channel). I2C today: 0x29 only.

## Commands
- Deploy: `./tools/deploy.sh` (push; `--dry-run`; `pull docs`). Excludes venv/, data/, cache/, cad/, plans/, .git/.
- Baseline probe (on the Pi, service stopped): `venv/bin/python tools/latency_probe.py --seconds 60` → `docs/baseline.md`.
- CAD (laptop, `cd cad`, python = `~/.venvs/cad/bin/python`): `python frame.py && python neck_unit.py` (exports),
  `python checks.py` (all 8 checks), `python checks.py --prove` (each check on a broken design: 12 cases),
  `python render_views.py` (PNG previews). FreeCAD: `exports/glasses_assembly.step`, `exports/neck_unit_assembly.step`.
  Venv: `python3.12 -m venv ~/.venvs/cad && ~/.venvs/cad/bin/pip install cadquery trimesh matplotlib rtree networkx`
  (Fedora's default Python 3.15 is too new for the cadquery-ocp wheels; python3.12 is installed).
  Outputs in `cad/exports/` (gitignored). STEP opens in FreeCAD (`flatpak run org.freecad.FreeCAD file.step`).
- Printer: 256 mm cube, PLA, single print, no test coupon → slotted holes, foam, generous clearance.

## Repo map
- `main.py`, `core/` (command_router, conversation, model_manager), `hardware/` (camera, speaker, microphone, gps),
  `modules/` (indoor/outdoor detectors, ocr, currency, outdoor navigation/router, sensors/distance), `models/`, `data/`.
- `cad/` parametric CadQuery: `parts.py` (part dimensions + sources), `anthro.py` (head models + sources), `frame.py`
  (glasses part, covers, shims, pods, glasses-frame model), `neck_unit.py`, `checks.py` + `checklib.py` (validation),
  `render.py` + `render_views.py` (previews), `geom.py`. Older designs (headband, full frame, clip-on bar) were deleted
  on 2026-11-30 at the user's request; they remain in git history.
- `tools/` deploy + probes. `docs/` results. `plans/pending/` the v3 plan.

## Gotchas
- A Token Optimizer plugin hook blocks image reads in some Claude sessions; if so, verify geometry numerically and
  send renders to the user instead of bypassing the hook. (Image reads worked in the 2026-11-30 laptop session.)
- CAD printability: the frame part prints UPSIDE DOWN (flat top on the bed), so anything facing up in use hangs in
  the print (hence the 45° wedges on the housings). Never let two solids only touch on a coplanar face (non-manifold
  STL): overlap them by 0.5 mm.
- An onboarding hook may ask unrelated questions (framework/OS/app type); they don't apply to SightWise.
- Camera owned by one process at a time: stop `sightwise.service` before probes.
