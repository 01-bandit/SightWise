# SightWise — Claude Code project notes

Smart glasses for visually impaired users (FYP, FAST-NUCES). Raspberry Pi 4 4GB runs YOLO (NCNN), Moonshine +
Whisper ASR (Vosk last fallback), Piper TTS, Tesseract OCR, currency classifier, GPS/OSM navigation and a local
LLM (sw-llm, llama-server). **Final demo done Dec 10, 2026 (went well; the currency model called a blank A4
sheet a 500 rupee note).** Team (as in the FYP-1 report): Anhar Munir,
Muhammad Hammad ur Rehman, Ali Hamza. Hammad is the one working with you. Never write in the report that one member did the work (D50), and never mention the fitting shop in the report (user, 2026-12-05).

**Read `HANDOFF.md` first** (current state, open questions, next action). Full plan + decision log D1–D51 (re-plan table dated 2026-12-04):
`plans/pending/sightwise-v3-demo.md`. Shop spec + pinout: `docs/shop_spec.md`, `docs/diagram/sightwise_wiring_v3.png`.

## HARD RULE (user, 2026-11-30): ask before ANY change
- Ask Hammad and wait for an explicit yes before changing anything: code, CAD, docs, plan, files on the
  Pi, deleting or moving files, commits. If you need information, ask first and record the answer here.
  Plans, questions, analysis and running read-only checks are fine without asking.
- Exception (user, 2026-12-04): git commits as you go, one commit per logical change.

## How the user wants to work (always)
- Explain every line of code you write: why it exists and what it does to the system. Reteach fundamentals with
  resources (YouTube, articles, papers). He learns by doing and wants under-the-hood detail and the math.
- Plan → ask → approve → execute. No implementation without his go-ahead. Ask before commits/pushes unless he said so.
- He writes English, sometimes Roman Urdu.
- Verify before claiming done: run it, show the output. For CAD, every check must be shown able to fail.

## Hardware (decisions in the plan; D45–D49 are the newest)
- Built by a shop (D45) from `docs/shop_spec.md` + `docs/diagram/sightwise_wiring_v3.png`; back Dec 7. No 3D print:
  `cad/` is design history only (D42/D43 superseded). Glasses: Camera Module 3 next to the bridge 13° down, HC-SR04
  over the bridge **7° down, forward head/chest guard** (D51, supersedes D47's 42°), VL53L0X #1 LEFT / #2 RIGHT at the hinges, level, 11° out.
  Neck box at the nape: Pi 4, 2S 18650 + HW-391 BMS, 3A fuse, INA219 0x40, KCD1, XL4015 5.1 V, 30 mm fan on GPIO17,
  shutdown button GPIO27, SPH0645 I2S mic, NEO-M8N GPS. Audio: PipeWire output `sightwise_out` = Pi jack + Bluetooth speaker (JBL Go 3); demo uses the speaker only, no earphones (D52).
- As built by the shop (user, 2026-12-07, differs from the spec): INA219 removed (no battery voltage reading);
  HC-SR04 was on 3V3 without a divider (no echo); fixed the same day: VCC on 5V, 1.5k/2.2k ECHO divider, works;
  ToF sides are as in D49 (LEFT = GPIO21, RIGHT = GPIO16); the damaged RIGHT ToF was replaced and works
  (user, 2026-12-07). All sensors, camera, mic and GPS (NMEA, no fix indoors) checked OK. GPIO21 was claimed by I2S (dtparam=i2s=on muxes
  18-21); fixed 2026-12-08 by overlay `sw-i2s-no-dout` (i2s_pins = 18-20) in config.txt: both ToFs switch on via XSHUT, hand-tested
  (left = GPIO21 ~20 cm, right = GPIO16 ~14 cm, no cross-talk), mic still records.
- Glasses cable 11 wires (3V3, 5V, GND, SDA, SCL, XSHUT1/2, INT1/2, TRIG, ECHO); ECHO divider in the box. Camera:
  15-pin ribbon 30-50 cm (D48). User 1.70 m, sensors ~1.60 m above ground (D33). C++ sw-reflex (D31).
- Pinout (D49): `docs/shop_spec.md` section 3 is the source of truth; edit `docs/diagram/make_wiring_diagram.py`
  together with it and re-render.

## Machines
- Laptop: Fedora, user `Bandit`, this repo. Pi: hostname `SightWise`, user `bandit`, code `/home/bandit/sightwise`,
  venv `/home/bandit/sightwise/venv` (system site packages). Pi IP **10.42.0.254** (laptop Ethernet share), SSH key set up:
  `export SW_PI=bandit@10.42.0.254`. Power the Pi from a 5 V/3 A adapter, never a laptop port (under-voltage halved the speed).
- Services `sw-reflex`, `sw-main`, `sw-llm` are enabled at boot (the old `sightwise.service` is retired).
- Pi audio out `pipewire:NODE=sightwise_out` (jack + Bluetooth, D52; falls back to `plughw:Headphones` if PipeWire is down;
  pair the speaker in VNC: `vncviewer 10.42.0.254`, user bandit), mic `plughw:CARD=sph0645` (S32_LE, left channel). I2C today: 0x29 only.

## Commands
- Deploy: `./tools/deploy.sh` (push; `--dry-run`; `pull docs`). Excludes venv/, data/, cache/, cad/, plans/, .git/.
- Baseline probe (on the Pi, service stopped): `venv/bin/python tools/latency_probe.py --seconds 60` → `docs/baseline.md`.
- Tests (all under `tests/`): `~/.venvs/sw/bin/python -m pytest` (repo root; runs `tests/unit`). C++: `cmake -S reflex -B reflex/build && cmake --build reflex/build && (cd reflex/build && ctest)` (sources in `tests/reflex`). `tests/hardware` (Pi camera/mic/sensors) and `tests/models` (model files) are manual scripts: run from the repo root, e.g. `venv/bin/python tests/hardware/test_tof.py`. Map/GPS scripts: `tools/nav/`.
- Report: `cd ~/Desktop/SightWise/Revised___Final_Report_Development___FYP2 && make` (needs TeX Live).
- Diagram: `python3 docs/diagram/make_wiring_diagram.py`, then the chrome command in its docstring.
- CAD (history only; laptop, `cd cad`, python = `~/.venvs/cad/bin/python`): `python frame.py && python neck_unit.py` (exports),
  `python checks.py` (all 8 checks), `python checks.py --prove` (each check on a broken design: 12 cases),
  `python render_views.py` (PNG previews). FreeCAD: `exports/glasses_assembly.step`, `exports/neck_unit_assembly.step`.
  Venv: `python3.12 -m venv ~/.venvs/cad && ~/.venvs/cad/bin/pip install cadquery trimesh matplotlib rtree networkx`
  (Fedora's default Python 3.15 is too new for the cadquery-ocp wheels; python3.12 is installed).
  Outputs in `cad/exports/` (gitignored). STEP opens in FreeCAD (`flatpak run org.freecad.FreeCAD file.step`).

## Repo map
- `main.py`, `core/` (command_router, conversation, model_manager), `hardware/` (camera, microphone, whisper_mic, moonshine_stt, gps),
  `modules/` (indoor/outdoor detectors, ocr, currency, outdoor navigation/router, sensors/distance), `models/`, `data/`.
- `cad/` (design history, not printed) parametric CadQuery: `parts.py` (part dimensions + sources), `anthro.py` (head models + sources), `frame.py`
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
- Camera owned by one process at a time: `sudo systemctl stop sw-main` before probes.
