# SightWise v3 — proactive glasses for the Dec 10 final demo

Owner: Muhammad Hammad ur Rehman · Team (as in the FYP-1 report): Anhar Munir, Muhammad Hammad ur Rehman, Ali Hamza
Status: v7 (2026-12-04 18:00 PKT). Hardware is being fitted onto a pair of glasses by a shop (D45): no CAD print, Phase 2 cancelled. Headphones replace the speakers (D46). HC-SR04 re-aimed 42° down at the floor (D47). Shop spec + wiring diagram sent (D49). Report is on the FAST LaTeX template with labelled projected numbers (D50). Day plan: "Re-plan (2026-12-04)". Earlier status v6 (2026-12-01 01:00 PKT). One-piece frame part on a bought plastic frame (D42) + restyled neck unit (D43), designed and validated (checks.py all pass, --prove 12/12); old designs deleted. Waiting on the bought frame (Dec 1) and the user's OK to print. Earlier status v5 (19:30): Frame changed to a clip-on sensor bar for the user's own glasses (D39-D41), designed and validated; waiting on the user's glasses size marking/photos and review before printing. Earlier status v4 (18:45): Phase 0 done; CAD v2 (printed glasses frame + neck unit) designed and digitally validated, waiting for the user's review before the single print. Re-planned against Dec 6 / Dec 8 / Dec 10 (see "Re-plan (2026-11-30)"). Parts still to buy.
Created: 2026-11-24 · Demo: 2026-12-10 (final, no changes after)
Companion doc (architecture + learning path): https://claude.ai/artifact/JmGnnTVAxU3WgegN3GnYwt

## Goal

While the user walks, SightWise warns them about obstacles and hazards without being asked:
beeps from the range sensors, short spoken phrases from the camera. "What's in front of me?",
reading (English + Urdu) and currency still work on request, with a much better voice.
Sensors sit on a pair of glasses (camera, HC-SR04, 2 x VL53L0X) and everything else is in a box worn at the
nape (Pi 4, battery chain, mic, GPS), fitted by a shop (D45), running on battery. Audio through wired headphones (D46).

## Success criteria (measured, not felt)

| Path | Target |
| --- | --- |
| Range obstacle → beep | p95 < 100 ms |
| Camera hazard → start of spoken phrase | p95 < 500 ms |
| "What's in front of me?" → start of answer | p95 < 1.5 s |
| Walk test (fixed indoor route) | 0 missed stairs/doors in 3 runs; ≤ 2 false alerts/min; ≤ 1 repeat of the same object per 8 s |
| Endurance | 60 min on battery, alerts on, no crash, `vcgencmd get_throttled` = 0x0 |
| Reading | English page read correctly on demo pages; Urdu page read with the accuracy measured in P1.4 (reported honestly) |

## How work flows (every phase)

Each phase runs the same five stages:
1. **Plan:** confirm the phase's open questions are answered (see "Not yet specified").
2. **Implement:** I write code into the laptop repo; you deploy to the Pi with `tools/deploy.sh`.
3. **Test:** unit tests on Fedora (`pytest`), hardware/latency scripts on the Pi (you run, paste output).
4. **Cross-check:** an independent review of the phase's diff plus checking results against the success criteria.
5. **Next:** update the Progress table, commit, tag if it's a checkpoint.

## Re-plan (2026-12-04): what is left, against the real dates

Today is Fri Dec 4, 18:00. Report due **Sun Dec 6**, hardware back from the shop **Mon Dec 7** (the Pi and all
sensors are with them until then), freeze **Tue Dec 8**, demo **Thu Dec 10**. This table wins over every older
dated section. Rule: every feature is code-complete and tested on the laptop (webcam / recorded video, fake
sensors) before Dec 7; Dec 7-8 is wiring checks, calibration and tuning only.

| Day | Work | Done when |
|---|---|---|
| Fri Dec 4 | Plan, HANDOFF, CLAUDE.md updated. Shop spec + diagram sent (`docs/shop_spec.md`, `docs/diagram/sightwise_wiring_v3.png`). Commit the perception core (3.2-3.4, 19 unit tests). TeX Live installed (user runs the sudo command); report skeleton on the FAST template builds | `make` builds an empty-but-valid `thesis.pdf`; `git status` clean |
| Sat Dec 5 | **Report draft** (all chapters, remarks addressed: see Phase 10). Perception core run on recorded indoor + outdoor video on the laptop (real run, feeds the report). Perception wired into `main.py` | Draft PDF sent to the team; laptop video run logged |
| Sun Dec 6 | **Report final + submit.** Then: router fixes (7.1), phrase catalog + clips (5.1-5.2, Piper rendered on the laptop), bring-up script (8.0) | Submitted; `pytest` green |
| Mon Dec 7 | sw-reflex C++ with fake sensors in the morning (4.1-4.3); hardware back: bring-up script, measure the real angles + camera height into `config.py`, HC-SR04 floor baseline on the demo floor, sensors on the Pi. If the C++ VL53L0X driver isn't reading by evening → Python (Adafruit) sensors, C++ keeps arbiter + audio (D7) | `i2cdetect` shows 0x29 + 0x30; beep on obstacle; first walk run |
| Tue Dec 8 | Two systemd services (7.2), walk runs 2-3, tuning. **Freeze**: tag `demo-final`, services enabled at boot | `git tag demo-final` |
| Wed Dec 9 | 60 min battery run, two rehearsals, backup demo video | Video saved |
| Thu Dec 10 | Demo | |

Cut to fit: Urdu reading (needs the Pi + real pages; English only unless Dec 8 is free); offline neural voice at
runtime (espeak-ng stays for free text; alerts use pre-rendered Piper clips); mode persistence (3.5); 360° room
reconstruction (D44, future work only); cloud TTS (dropped). Biggest risks: (1) the shop build differs from the
spec (pins, angles, missing XSHUT wires) and eats Dec 7; (2) only ~1.5 days with hardware before the freeze;
(3) the HC-SR04 floor mode on a shiny demo floor (D47).

## Re-plan (2026-11-30) - SUPERSEDED by the 2026-12-04 table above, kept for history

Today is Mon Nov 30. Report Dec 6 (template not received yet), freeze Dec 8, demo Dec 10. Every dated
phase below this section is older than this table; this table wins.

| Day | Work (owner) | Done when |
|---|---|---|
| Mon Nov 30 | Phase 0 (done). CAD v2 + validation (done). | Baseline committed; `checks_v2.py` all pass and `--prove` catches 13/13 |
| Tue Dec 1 | **You:** review renders, buy parts (nothing below can be assembled without them), start the single print (~1 plate). **Me:** Phase 1 probes on the Pi (camera modes, TTS bench, RAM, Urdu OCR); Phase 3.1-3.2 (720p stream + still, merged class map) | Probe table in `docs/probes.md`; capture < 20 ms/frame |
| Wed Dec 2 | **Me:** sw-reflex in C++ (D31): VL53L0X driver on i2c-dev, HC-SR04 on libgpiod, arbiter + ALSA audio, ZMQ. Phase 3.3-3.4 tracker + hazard scorer | `sw-reflex --sensors-only` reads the ToF on the bench; beep p95 < 100 ms |
| Thu Dec 3 | **You:** assemble frame + harness (soldered), battery chain at 5.1 V. **Me:** Phase 5 phrase catalog + offline clips (Piper/Kokoro, no cloud), Phase 6 reading/currency on the still, Phase 7 router + two services | All sensors read from inside the printed frame on battery; commands work while alerts fire |
| Fri Dec 4 | Phase 9: latency suite, 3 indoor walk runs + 1 outdoor, 30-60 min endurance | `docs/results.md` with every success-criterion number (data freeze for the report) |
| Sat Dec 5 | Phase 10: report draft on your template (needs the template by Dec 4), independent code review | Draft sent to you |
| Sun Dec 6 | Report final + submit | Submitted |
| Mon Dec 7 | Fixes from walk tests and review; rehearsal 1 | |
| Tue Dec 8 | **Freeze**: tag `demo-final`, services enabled at boot | `git tag demo-final` |
| Wed Dec 9 | Rehearsal 2, backup demo video | Video saved |
| Thu Dec 10 | Demo | |

Cut to fit the dates: cloud TTS tier (D10 tier 2) dropped entirely; Urdu reading kept only if probe 1.4 passes;
navigation only made non-blocking (no new features); tracker = IoU + Kalman, no re-ID; C++ detector (D16) stays
post-demo unless Dec 7 is free. The biggest schedule risk is the parts purchase, then the single print.

---

## Phases

### Phase 0: Setup and baseline (Nov 25)
Verified when: the repo is in git, deploys to the Pi with one command, and the "before" latency table exists.
Files to touch: `.gitignore`, `requirements-pi.txt`, `tools/deploy.sh`, `tools/latency_probe.py`, `plans/`

#### Step 0.1: Git repo and cleanup (Size: S)
- Acceptance: repo initialised in the laptop folder; first commit = the code as copied from the Pi; second commit deletes `.bak`/`.save`/`.before_*` files and empty stubs; big data (`*.osm.pbf`, `*.graphml`, `cache/`, `pi_images/`, `val/`) in `.gitignore`.
- Verification: `git log --oneline` shows both commits; `git status` clean.
- Files: `.gitignore`
- Test seams: none (housekeeping)
- Blocked by: none

#### Step 0.2: Real requirements + deploy script (Size: S)
- Acceptance: `requirements-pi.txt` lists only what the code imports, pinned to the Pi's versions (opencv-python 5.0.0.93, ultralytics 8.4.172, vosk 0.3.45, ncnn, pyzmq 26.4.0, picamera2 0.3.37…); `tools/deploy.sh` rsyncs laptop → Pi excluding venv/data/cache.
- Verification: `./tools/deploy.sh --dry-run` lists only code files.
- Files: `requirements-pi.txt`, `tools/deploy.sh`
- Test seams: dry-run output
- Blocked by: 0.1

#### Step 0.3: Baseline latency probe (Size: S)
- Acceptance: `tools/latency_probe.py` times camera capture, detector, describe, TTS start for the CURRENT code; writes `docs/baseline.md`.
- Verification (Pi): `venv/bin/python tools/latency_probe.py --seconds 60` → table with p50/p95 per stage.
- Files: `tools/latency_probe.py`, `docs/baseline.md`
- Test seams: probe output
- Blocked by: 0.2

### Phase 1: Risk probes — fail fast (Nov 25–26)
Verified when: every risky dependency has a measured yes/no, and the plan is adjusted where a probe failed.
Files to touch: `tools/probes/*`, `docs/probes.md`

#### Step 1.1: C++ VL53L0X read on the Pi (Size: M)
- Acceptance: a minimal C++ program (port of the Pololu VL53L0X driver to Linux i2c-dev) prints distances from the existing ToF at ≥ 20 Hz.
- Verification (Pi): `./build/tof_probe` prints mm values matching `tests/hardware/test_tof.py` within ±30 mm.
- Files: `reflex/src/vl53l0x.{h,cpp}`, `reflex/tools/tof_probe.cpp`, `reflex/CMakeLists.txt`
- Test seams: side-by-side with the Python reading
- Blocked by: 0.2
- **Fallback trigger:** not reading by end of Nov 28 → sensors stay in Python (Adafruit lib), C++ keeps only arbiter + audio (decision D7).

#### Step 1.2: Offline neural voice speed (Size: S)
- Acceptance: measure time-to-first-audio and real-time factor on the Pi for Kokoro-82M (int8 ONNX), Piper en (medium), Piper ur (Fasih + Aegis).
- Verification (Pi): `venv/bin/python tools/probes/tts_bench.py` → table; pick the offline English voice = fastest one with RTF < 1.0 (Kokoro preferred).
- Files: `tools/probes/tts_bench.py`
- Test seams: bench table
- Blocked by: 0.2

#### Step 1.3: Camera mode switching (Size: S)
- Acceptance: stream at 1280×720 full field of view; full-res still (4608×2592) with autofocus cycle; measure switch-and-capture time and stream CPU use vs the current 12 MP loop.
- Verification (Pi): `venv/bin/python tools/probes/camera_modes.py` → CPU %, fps, still time.
- Files: `tools/probes/camera_modes.py`
- Test seams: probe output
- Blocked by: 0.2

#### Step 1.4: Urdu OCR on your real pages (Size: S)
- Acceptance: Tesseract `urd` + `eng` on 3 photos of your demo pages (taken with the CM3 full-res still); script auto-detect (Latin vs Arabic) correct on all; character accuracy estimated.
- Verification (Pi): `venv/bin/python tools/probes/ocr_urdu.py data/ocr_samples/*.jpg`
- Files: `tools/probes/ocr_urdu.py`
- Test seams: printed text vs ground truth
- Blocked by: 1.3, `sudo apt install tesseract-ocr-urd`

#### Step 1.5: RAM budget with everything loaded (Size: XS)
- Acceptance: RSS of detector + Vosk + navigation graph + TTS together < 2.5 GB.
- Verification (Pi): `venv/bin/python tools/probes/ram_budget.py`
- Files: `tools/probes/ram_budget.py`
- Blocked by: 0.2

**Checkpoint A (end Nov 27):** probes reviewed together, plan updated, commit + tag `probes-done`.

### Phase 2: Frame CAD v1 and print (Nov 25–28) - CANCELLED 2026-12-04 (D45)
The shop fits the hardware onto a plain pair of glasses; nothing is printed. `cad/` stays in the repo as design
history (report: design alternatives). Steps below are kept for history only.

Verified when: v1 front pod + rear module are printed and every board fits.
Files to touch: `cad/*.py`, `cad/exports/*.step|*.stl`, `docs/wiring_lengths.md`

#### Step 2.0: Fit-test coupon (Size: S)
- Acceptance: a thin plate (~15 min print) with every board's hole pattern and outline, plus HC-SR04 barrel bezels and the strap slot; confirms dimensions before the full print.
- Verification: each board drops onto its pattern and screws in; deviations recorded in `cad/measured.yaml`.
- Files: `cad/coupon.py`, `cad/measured.yaml`
- Blocked by: missing part dimensions (amp, buck, BMS, charger, battery holder, INA219, fan, 2 speakers, strap)

#### Step 2.1: Parametric parts library (Size: M)
- Acceptance: one CadQuery file of measured part envelopes (Pi 4, CM3, 2× VL53L0X, HC-SR04, GPS + antenna, PAM8403, XL4015, BMS, charger, 2×18650 pack, INA219, fan, 2 speakers) with 0.4 mm clearance, slotted mounting holes (±1 mm) and room for Dupont headers (14 mm).
- Verification: `python cad/parts.py --check` prints every part envelope; renders preview PNGs.
- Files: `cad/parts.py`
- Blocked by: 2.0 (printer: 256 × 256 × 256 mm, PLA, STL)

#### Step 2.2: Front sensor pod with angle slots (Size: M)
- Acceptance: camera mount 15–20° down; HC-SR04 level; ToF #1 15° down; ToF #2 60–70° down; each mount has detent slots 0/15/30/45/60/70°; strap slots; cable exit.
- Verification: `python cad/front_pod.py` → STEP + STL + section renders; you check renders.
- Files: `cad/front_pod.py`
- Blocked by: 2.1

#### Step 2.3: Rear module (Size: M)
- Acceptance: Pi 4 on standoffs with vent slots (+ optional 30 mm fan mount), battery bay, BMS/charger/buck/amp/USB card bays, USB-C charge port opening, GPS antenna on top, mic port, strap slots.
- Verification: `python cad/rear_module.py` → STEP + STL + renders.
- Files: `cad/rear_module.py`
- Blocked by: 2.1

#### Step 2.4: Wire lengths + print (Size: S)
- Acceptance: `docs/wiring_lengths.md` lists every cable run (front pod ↔ rear, speaker), including camera ribbon length to buy; parts sent to print.
- Verification: printed parts in hand; boards test-fitted.
- Blocked by: 2.2, 2.3

### Phase 3: Proactive perception core, Python (Nov 25–28)
Verified when: on the Pi, walking past objects produces de-duplicated hazard events in the log at the target rate.
Files to touch: `hardware/camera.py`, `modules/perception/{detector,tracker,world_model,hazard}.py`, `config.py`, `tests/unit/*`

#### Step 3.1: Camera modes (Size: S)
- Acceptance: `CameraHandler` streams 1280×720 (full FoV) into a single-slot latest-frame buffer; `capture_still()` does autofocus + full-res still and returns to the stream.
- Verification: `pytest tests/unit/test_camera_buffer.py`; Pi: `tools/probes/camera_modes.py` numbers match 1.3.
- Blocked by: 1.3

#### Step 3.2: Detector wrapper + class map (Size: S)
- Acceptance: one detector for indoor/outdoor (merges Car/car, Speed Breaker/speed_breaker); returns boxes with class, side, box height; hazard class weights from D2.
- Verification: `pytest tests/unit/test_class_map.py`
- Blocked by: 0.2

#### Step 3.3: Tracker (Size: M)
- Acceptance: SORT-style tracker (Kalman + IoU matching) gives stable IDs across frames; closing speed from box-height growth.
- Verification: `pytest tests/unit/test_tracker.py` (synthetic boxes: ID kept through 3 missed frames, new ID for new object).
- Blocked by: 3.2

#### Step 3.4: World model + hazard scorer (Size: M)
- Acceptance: per-track class, side, distance (ToF inside its cone, pinhole estimate outside), closing speed, score S; emits events above threshold with per-object cooldown (8 s) and hysteresis.
- Verification: `pytest tests/unit/test_hazard.py`; Pi: `venv/bin/python -m modules.perception.run --log` shows events.
- Blocked by: 3.3

#### Step 3.5: Mode persistence (Size: XS)
- Acceptance: last indoor/outdoor mode saved to `data/state.json`, loaded and announced at boot.
- Verification: `pytest tests/unit/test_state.py`
- Blocked by: 3.2

### Phase 4: sw-reflex (C++): range sensors, arbiter, audio (Nov 26–30)
Verified when: obstacle → beep p95 < 100 ms on the Pi, and Python events/speech play through the arbiter by priority.
Files to touch: `reflex/src/*`, `reflex/CMakeLists.txt`, `ipc/protocol.py`, `ipc/reflex_client.py`

#### Step 4.1: Sensor threads (Size: M)
- Acceptance: VL53L0X ×2 (XSHUT boot sequence, #1 → 0x30) and HC-SR04 (libgpiod edge timestamps) each in a thread, median-filtered, writing latest-value mailboxes. (Only ToF #1 testable until P8.)
- Verification (Pi): `./build/sw-reflex --sensors-only` prints all live sensors at target rate.
- Blocked by: 1.1

#### Step 4.2: Arbiter + audio thread (Size: M)
- Acceptance: priorities P0 beep > P1 hazard > P2 info; interruption; stale-drop (> 1 s); ALSA playback with a lock-free queue; audio device from config.
- Verification: `ctest` unit tests for the arbiter queue; Pi: `./build/sw-reflex --selftest` plays beep, P1 clip interrupting a P2 clip.
- Blocked by: 4.1

#### Step 4.3: ZeroMQ protocol (Size: S)
- Acceptance: Python → reflex: `alert{priority, clip|wav_path, ttl}`, `mute`, `quiet_mode`; reflex → Python: `range{sensor, mm, t}` for the world model.
- Verification: `pytest tests/unit/test_protocol.py` (round trip); Pi: `tools/probes/zmq_ping.py` < 5 ms.
- Blocked by: 4.2

#### Step 4.4: Latency measurement (Size: S)
- Acceptance: obstacle-to-beep measured with the sensor timestamp → ALSA write timestamp log.
- Verification (Pi): `./build/sw-reflex --latency-log 60` → p95 < 100 ms.
- Blocked by: 4.3

**Checkpoint B (end Nov 30):** perception + reflex talking; commit + tag `core-v1`.

### Phase 5: Voice output tiers (Nov 27–Dec 1)
Verified when: alerts play from pre-recorded studio clips, free text uses cloud voice online and the offline neural voice offline.
Files to touch: `modules/speech/{phrases,tts}.py`, `tools/generate_clips.py`, `data/clips/{en,ur}/*.wav`

#### Step 5.1: Phrase catalog (Size: S)
- Acceptance: every spoken phrase in one file, English + Urdu (class × side × distance, system messages); IDs used everywhere instead of raw strings.
- Verification: `pytest tests/unit/test_phrases.py` (every ID has en + ur; no missing classes).
- Blocked by: 3.2

#### Step 5.2: Clip generation on the laptop (Size: S)
- Acceptance: `tools/generate_clips.py` renders all catalog phrases with the chosen cloud voice to 22.05 kHz mono WAV, loudness-normalised.
- Verification: `python tools/generate_clips.py --check` → count matches catalog; you listen to 10 random clips.
- Blocked by: 5.1, cloud account (gate Q2)

#### Step 5.3: Runtime TTS with tiers (Size: M)
- Acceptance: `speak(text, lang)` → cloud streaming if online (sentence-by-sentence), else offline neural (choice from 1.2), else espeak-ng; output goes to sw-reflex as P2.
- Verification: `pytest tests/unit/test_tts_fallback.py` (forced offline/online); Pi: time-to-first-audio measured in both modes.
- Blocked by: 1.2, 4.3

### Phase 6: Reading and currency (Nov 29–Dec 2)
Verified when: "read text" reads an English and an Urdu demo page correctly, and currency uses the full-res still.
Files to touch: `modules/ocr/reader.py`, `modules/currency/detector.py`, `core/command_router.py`

#### Step 6.1: OCR pipeline (Size: M)
- Acceptance: full-res still → page detection on a downscaled copy → crop full-res region → script detect → Tesseract eng or urd → spoken sentence by sentence in that language.
- Verification: `pytest tests/unit/test_ocr_script.py` (sample images); Pi: read 3 demo pages, accuracy logged.
- Blocked by: 1.4, 3.1, 5.3

#### Step 6.2: Currency on full-res still (Size: S)
- Acceptance: currency uses `capture_still()`; compare accuracy full frame vs centre crop on 5 notes; keep the better one.
- Verification (Pi): `venv/bin/python tests/models/test_currency_detector.py --still`
- Blocked by: 3.1

### Phase 7: Commands and integration (Nov 30–Dec 2)
Verified when: the whole system runs as two services with all commands working while alerts keep firing.
Files to touch: `main.py`, `core/command_router.py`, `core/conversation.py`, `systemd/*.service`

#### Step 7.1: Router updates (Size: S)
- Acceptance: navigation no longer blocks scan/alerts; "what's in front" answers from the world model; voice "goodbye" never stops the safety layer (gate Q6).
- Verification: `pytest tests/unit/test_router.py`
- Blocked by: 3.4

#### Step 7.2: Slim main + services (Size: M)
- Acceptance: `main.py` = orchestrator only (no display loop); `sw-reflex.service` + `sw-main.service`, auto-restart in 2 s; old `sightwise.service` removed.
- Verification (Pi): `systemctl status sw-reflex sw-main` active; kill -9 sw-main → beeps continue.
- Blocked by: 4.3, 7.1

### Phase 8: Hardware bring-up and assembly (shop build; bring-up Dec 7)
Verified when: all sensors read at target rates on the shop-built glasses, on battery.
Updated 2026-12-04 (D45-D49): the shop does the wiring and assembly from `docs/shop_spec.md` +
`docs/diagram/sightwise_wiring_v3.png`. Our part is 8.0 (script, before Dec 7) and checking/calibrating on Dec 7.
Audio is headphones on the Pi jack (no PAM8403, no USB card), so 8.1's speaker items no longer apply.

#### Step 8.0: Bring-up script (Size: S) - NEW
- Acceptance: `tools/bringup.py` checks, with a clear PASS/FAIL line each: I2C (0x29 + 0x30 after the XSHUT sequence, INA219 0x40), HC-SR04 echo (a reading in 0.02-4 m), audio (a test beep on `plughw:Headphones`), fan (GPIO17 on/off), shutdown button (GPIO27 press), camera (one frame + one still), mic (1 s level), GPS (NMEA on serial0), `vcgencmd get_throttled`.
- Verification: `--fake` mode runs on the laptop; Pi run on Dec 7.
- Files: `tools/bringup.py`

#### Step 8.4: Calibration on the real glasses (Size: S) - NEW
- Acceptance: measured camera height + tilt and HC-SR04 tilt written to `config.py`; HC-SR04 flat-floor baseline recorded on the demo floor (2 s standing still); ToF left/right mapping confirmed.
- Verification: `modules.perception.run` distances within ±20 % on 3 marked floor points (1, 2, 3 m).
Files to touch: `docs/wiring_lengths.md`, `config.py`

#### Step 8.1: Bench wiring (Size: M)
- Acceptance: ToF #2, HC-SR04 (divider checked with a multimeter first), Pi jack → PAM8403 → 2 speakers, INA219, fan and shutdown button, per wiring diagram v3 (final).
- Verification (Pi): `i2cdetect -y 1` shows 0x29 + 0x30 after boot; `./build/sw-reflex --sensors-only` shows all three; `aplay -l` shows the USB card.
- Blocked by: 4.1

#### Step 8.2: Battery chain (Size: S)
- Acceptance: XL4015 set to 5.1 V with multimeter before connecting; Pi on battery under full load.
- Verification (Pi): 15 min load test, `vcgencmd get_throttled` = 0x0.
- Blocked by: none (needs parts)

#### Step 8.3: Assembly + CAD v2 (Size: M)
- Acceptance: everything in frame v1; list of fit problems → CAD v2 → reprint if needed.
- Verification: photos + fit list in `docs/assembly.md`.
- Blocked by: 2.4, 8.1, 8.2

### Phase 9: System testing (Dec 2–4)
Verified when: every success criterion has a measured number.
Files to touch: `tools/walk_test.py`, `docs/results.md`

#### Step 9.1: Latency suite (Size: S)
- Verification (Pi): `venv/bin/python tools/latency_suite.py` → all three latency targets.
- Blocked by: 7.2

#### Step 9.2: Walk tests + tuning (Size: M)
- Acceptance: 3 runs on a fixed indoor route + 1 outdoor; log missed hazards, false alerts/min, repeats; tune angles, thresholds, cooldowns between runs.
- Verification: `tools/walk_test.py --summarise logs/` → numbers in `docs/results.md`.
- Blocked by: 8.3, 9.1

#### Step 9.3: Endurance and heat (Size: S)
- Verification: 60 min on battery with alerts on; temperature, throttling, crashes logged.
- Blocked by: 8.3

### Phase 10: Report and cross-check (Dec 4–6)
Verified when: the report is submitted on Dec 6, every evaluator remark below is addressed in it, and no number is
presented as measured unless it was measured (D50).

Template: `~/Desktop/SightWise/Revised___Final_Report_Development___FYP2/` (FAST LaTeX class; build with `make`).
FYP-1 report for reuse: `~/Desktop/SightWise/FYP-1 Final Report Sightwise.pdf`.

Remarks to address (FYP-1 evaluation, FYP-1 report comments, FYP-2 mid-evaluation panel):
| Remark | Where it is answered |
|---|---|
| Outdoor testing must be done; "FYP not working properly" | Ch 4 testing: outdoor recorded-video run of the perception core on the laptop (real run) + outdoor test cases; demo includes an outdoor segment if the venue allows |
| "They don't understand the code" | Ch 4 algorithm design explains each pipeline step with the math (ground-plane distance, tracker, hazard score); viva prep notes for all three members |
| Table on p.2 runs off the page | All tables sized to `\textwidth` (tabularx), checked in the PDF |
| "4.1 4.2" doubled heading numbers | No numbers typed into headings; LaTeX numbers them |
| ToC says References, page says Bibliography | One name everywhere ("References", set by the class) |
| Justify 350 ms / 10 FPS performance NFR | NFRs derived from walking speed (1.2-1.4 m/s), camera ground visibility (2.42 m), human reaction time to sound (~0.2-0.3 s): beep p95 < 100 ms, hazard speech p95 < 500 ms |
| FP vs INT8 differences not shown | Table from `models/*/comparison.md` + `pi_comparison.md`: indoor INT8 −0.22 mAP50 (stool lost) → rejected; outdoor INT8 −0.011; FP16 = no loss and no gain on the A72 |
| Weak hardware-selection research | Comparison tables: range sensors (HC-SR04, VL53L0X, TFmini-S, RPLIDAR A1, OAK-D, ToF camera) and compute (Pi 4, Pi 5, Jetson Orin Nano, Coral), with range, FOV, mass, power, price, why chosen |
| LiDAR / 360° detection | Why a spinning 360° LiDAR does not fit on glasses (mass, power, height); what was done instead: two side ToFs, a floor-facing ultrasonic (D47), camera hazards; 360° room reconstruction analysed and deferred (D44); LiDAR/depth camera in future work |
| Reduce latency; rethink quantization + threading | Measured: 316 → ~186 ms per frame, capture 72 → 5 ms. Design: separate processes, C++ reflex path, core pinning, newest-frame-only. Quantization table above. Projected gains labelled as estimates |
| Equal contribution | Work division lists all three members as in FYP-1 (D50) |


- 10.0 FYP-2 report on the FAST template: architecture, design decisions, measured benchmark tables, projected end-to-end numbers (labelled), limitations. Draft Dec 5, final Dec 6. (Size: L)

- 10.1 Independent code review of the full diff since Phase 0 (separate reviewer agent), fixes applied. (Size: M)
- 10.2 Results vs success criteria table; anything missed gets a fix or an honest note. (Size: S)
- 10.3 Companion doc + README updated to match what shipped. (Size: S)

### Phase 11: Freeze, rehearse, next (Dec 8–9, demo Dec 10)
- 11.1 Code freeze, tag `demo-final`, services enabled at boot. (Size: XS)
- 11.2 Two full rehearsals on the demo route; backup demo video recorded. (Size: S)
- 11.3 "Next" list written (post-demo ideas: C++ NCNN detector + NMS-free YOLO26 + core pinning, Urdu commands, small VLM for on-demand descriptions, IMU for head-motion compensation). (Size: XS)

---

## Decision log

| # | Decision | Chosen option | Why |
| --- | --- | --- | --- |
| D1 | Architecture | Layered: reflex (range) + perception (camera) + voice → world model → single alert arbiter | Proactive without spam; one owner of the speaker |
| D2 | Proactive classes | Outdoor: vehicles, people, poles, potholes, speed breakers, fences, trees, bins, benches. Indoor: stairs (top), doors, people, furniture. Zebra/traffic lights = info. Small items only on request | Alert fatigue; harm + body-scale + obstacle-vs-info tests |
| D3 | Startup mode | Last-used, announced at boot; voice switch | GPS indoor/outdoor guess unreliable; wrong model silently misses hazards |
| D4 | Navigation | Never blocks alerts or scan | Safety layer must not be disabled by a task |
| D5 | Language | English commands/alerts; Urdu reading aloud; phrase catalog bilingual | Vosk is English-only; Urdu commands out of scope |
| D6 | C++ scope | sw-reflex only (range sensors, arbiter, audio); detector stays Python (measured overhead 18–25 ms/frame) | C++ only where it measurably helps |
| D7 | C++ fallback | If the C++ VL53L0X driver isn't reading by Nov 26, sensors stay in Python; C++ keeps arbiter + audio | Protects the demo date (pending gate Q5) |
| D8 | Camera | 1280×720 stream for detection; full-res still for OCR and currency, then back to stream | 12 MP continuous capture was the main waste |
| D9 | Reading language | Auto-detect script (Latin vs Arabic), Tesseract eng/urd | No extra command for the user |
| D10 | Voice | Tier 1 pre-recorded studio clips for alerts (rendered once on the laptop); tier 2 cloud neural when online (optional, off for demo); tier 3 offline neural (Kokoro/Piper; Piper Urdu); espeak-ng last resort | Best quality where it matters, works offline |
| D11 | VLM | Not used for the demo; future work | Too slow (seconds per image) and RAM-heavy on Pi 4 |
| D12 | Code | Laptop repo is master, git, deployed by rsync; sole developer | One source of truth |
| D13 | Frame | Headband: front sensor pod + rear module; adjustable angle slots | Weight balance, heat away from forehead, tune angles without reprint |
| D15 | Report | Due Dec 6 on your template; walk tests must finish Dec 4 so results are real | Report deadline is before the demo |
| D16 | C++ NCNN detector / NMS-free YOLO26 | Deferred to the post-demo list | Needs retraining both models on YOLO26; measured Python overhead is only 18–25 ms/frame, so the gain is mostly RAM, not latency |
| D17 | Voice "goodbye" | Ends the conversation, never stops the safety layer | Background speech must not disable alerts |
| D18 | Internet | Offline-first: alert clips pre-rendered on the laptop; live cloud voice optional and off for the demo | University internet is unstable |
| D19 | Audio | USB sound card dropped; Pi 3.5 mm jack (TRS: tip L, ring R, sleeve GND) → PAM8403 → 2 speakers, stereo, one per ear | Pi jack can't drive 8 Ω (current speaker too quiet); stereo gives directional alerts |
| D20 | Power additions | 3A fuse → INA219 (I2C 0x40) → KCD1 switch between BMS P+ and XL4015; software shutdown below ~6.8 V | XL4015 needs ~1.5 V headroom; Pi has no ADC |
| D21 | Cooling | Stick-on heatsink + 30 mm 5 V fan switched by GPIO17 (NPN + 1N4148, dtoverlay=gpio-fan,gpiopin=17,temp=60000) | Passive cooling throttles under YOLO in PLA; fan off when cool keeps ears free |
| D22 | Shutdown button | GPIO27 (pin 13) ↔ GND (pin 34), dtoverlay=gpio-shutdown,gpio_pin=27 | Cutting power risks SD corruption |
| D23 | Parts | Plain XL4015 (no display), PAM8403 mini (no knob), genuine 25R/HG2 cells spot-welded 2S | Size and safety |
| D25 | Speakers + grounds | 2 new matched 20 mm 8 Ω 1 W speakers (current one retired). Fan emitter → XL4015 OUT−; INA219 + harness GND on a rear perfboard ground bus | User's choice (2026-11-27); all 8 header GND pins already used |
| D24 | FOV | Camera + at least one range sensor tilted down; angles chosen with the FOV simulator (start: cam 20°, HC-SR04 0°, ToF#1 15°, ToF#2 65°) | No cane: floor hazards must be covered |
| D14 | Sensor angles (start) | HC-SR04 level; ToF #1 15° down; camera 15–20° down; ToF #2 60–70° down | No cane → must cover head height and floor drop-offs |

| D26 | Frame (supersedes D13) | Glasses-mounted sensor pod + neck unit worn high at the nape (Pi, battery chain, PAM8403, fan, mic, GPS, shutdown button, switch). Pod clips onto an existing pair of glasses/sunglasses or a printed frame (open question). Retainer strap behind the head from the headlamp band already on the list | User, 2026-11-30: keeps ~70 g on the head instead of ~330 g; matches "smart glasses"; camera at eye level. Headband CAD v1 (`cad/front_pod.py`, `cad/rear_module.py`) superseded but its holder/slot code is reused |
| D27 | Sensor layout (supersedes D14, D24) | Along the brow bar: ToF left + ToF right at the hinges, level, tilted 10–12° outward (25° cones meet in the middle; ~1.2 m side guard at head level). HC-SR04 forward, 5–8° down (head/chest obstacles 0.5–3.5 m; beam's lower edge at ~23° meets the ground at ~3.8 m, past alert range). Camera forward, ~12° down (ground visible from ~2.4 m, head height still in view). Camera within ~20 mm of the bridge. Adjustable tilt slots kept | User + Claude, 2026-11-30. Head-level collisions are the most common hazard cane users can't detect (Manduchi & Kurniawan 2011). HC-SR04 pointed at the ground (33–39° for 2–2.5 m) was rejected: with no IMU, a ±5° head nod moves the reading ~0.4 m vs ~0.28 m for a 15 cm step, and smooth floors reflect the ping away (false drop-offs) |
| D28 | Speakers (supersedes the placement in D19/D25) | One 20 mm 8 Ω 1 W speaker per temple arm in a printed open-ear pod, 1–2 cm in front of the ear canal; PAM8403 stays in the neck unit; 4 speaker wires added to the harness (now 12 sensor + 4 speaker + camera FFC) | Ears stay open for traffic sounds; loud enough at 2 cm; directional L/R alerts |
| D29 | Parts | No new items beyond the existing shopping list (no IMU, no 2nd HC-SR04, no 1 m FFC). The 50 cm camera FFC must reach the neck unit: route bridge → temple → behind the ear → nape (~41 cm budget), so the neck unit sits high at the nape | User, 2026-11-30 |
| D30 | Known limitation | Ground drop-offs / steps closer than ~2.4 m are not covered by any range sensor; the camera detects stairs (indoor) and potholes/speed breakers (outdoor) from ~2.4 m. "No cane" assumption dropped: SightWise is a secondary aid used with a white cane; state this in the report | Follows from D27 + D29 |

| D31 | C++ scope (supersedes D6, D7) | C++ wherever it saves pipeline time: **sw-reflex = VL53L0X x2 (own driver on i2c-dev, XSHUT readdressing), HC-SR04 (libgpiod edge timestamps), arbiter, ALSA audio, ZeroMQ**. Camera capture + YOLO stay Python for the demo (picamera2 + Ultralytics NCNN); a C++ NCNN detector is the first post-demo item | User, 2026-11-30. Baseline: with the 12 MP capture gone, Python overhead is ~18-25 ms of a ~200 ms frame, while sensors + audio are on the latency-critical beep path (target p95 < 100 ms), where Python's GIL and aplay start-up (138 ms p50) hurt most |
| D32 | Frame (resolves D26's open question) | **Full printed frame**, sports-glasses style: brow bar (162 x 46 x 26 mm) with the sensors, straight temples that splay -4…+16° on an M3 pivot + lock slot, headlamp elastic band through the temple tips, 3 swappable nose saddles (S/M/L) printed together, speaker pods that slide ±13 mm along the temples, foam brow pad. No calipers/tape: designed for an average adult and adjustable over a small-medium-large range (ANSUR II, Dodgson 2004, Pheasant; sources in `cad/anthro.py`), checked on 3 head models | User asked for a full frame and has no measuring tools. Adjustability + one-print validation replaces measurements |
| D33 | Sensor angles for a 1.70 m user (supersedes the angles in D27) | Eye height 0.932 x 1700 = 1584 mm, sensor row ~1604 mm. **Camera 13° down** (ground from 2.42 m, slot 0-30°), **HC-SR04 7° down** (beam's lower edge reaches the ground at 3.97 m, past the 3.5 m alert range; slot -10…+25°), **ToF level, 11° outward, fixed pockets** (25° cone, ≤ 1.2 m: ±5° of pitch moves the beam ≤ 10 cm; foam shims if needed) | Recomputed from the user's height; fixed ToF pockets save ~20 mm of width |
| D34 | Pod wiring | Soldered 26-28 AWG, 16 wires (12 sensor + 4 speaker; right speaker routed across the duct) to ONE 16-pin connector at the neck unit; camera FFC separate. Lengths in `docs/wiring_lengths.md` | User, 2026-11-30 |
| D35 | Camera position | Camera sits 28 mm right of the nose bridge (the HC-SR04 needs the 51 mm bay over the nose); left/right in phrases is computed from the camera, the 1.6° offset at 1 m is negligible | Width budget of a ~150 mm frame |
| D36 | Camera FFC route + neck unit | FFC along the INSIDE of the right temple, leaves above the ear, enters the neck unit through an outer-wall slot straight in front of the CSI connector (no internal fold). Path 435 mm of 500, slack 65 mm (60 needed for head turning) → **the neck unit is worn with its top edge at the nape hairline, at most 10 mm lower**. Neck unit = v1 rear module without saddle/band, hung on a cord | `checks_v2.py wiring`; the first route (via the right wall) left only 39 mm of slack |
| D37 | Single print, validated digitally | `cad/checks_v2.py`: collisions over every tilt/splay, head fit on 3 heads, FOV rays, wiring lengths, printability (watertight, overhang > 45° unless bridge ≤ 20 mm or hole/slot ≤ 3.5 mm, walls ≥ 1.0 mm, bed contact), one-plate packing, tolerances, mass. `--prove` feeds each a broken design (13 cases) and all are caught. All 12 parts fit one 256 mm plate (used to y = 199 mm) | One print attempt, no test coupon |
| D38 | Mass on the head | ~116 g (79 g printed at an assumed 55 % fill + 36 g parts), centre of mass 7 mm in front of the eyes, so without the band almost all of it sits on the nose. The elastic band and brow foam carry it like a headlamp. Print with 2-3 walls and 10-15 % infill to save ~20 g | Honest limitation for the report; comfort to be checked on Dec 3 |

| D39 | Frame (supersedes D32) | **Clip-on sensor bar on the user's own prescription glasses**: bar 96 x 36 mm (112 mm incl. band loops, +2 mm cover), HC-SR04 over the nose + camera beside it in tilting holders (camera range now 0-25°), 2 screw-on U clamps that grip the top rim over each lens (14 mm channel, foam + M3x20 jaw screw: rims 2-8 mm thick, ≤ 10 mm tall), elastic band through the bar's end loops + brow foam carry the weight. ~76 g added (v2: 116 g). `cad/clipbar.py`, checks `cad/checks_v3.py` (all pass, `--prove` 11/11) | User, 2026-11-30: the full frame "looks cluttered and uncomfortable", he wears glasses; parts list frozen |
| D40 | ToF placement (supersedes D33's pockets) | ToF L/R in small pods clamped onto the glasses' temple arms just behind the hinges; pocket turned 20° out on the arm because the arms splay ~6-15° inward-facing at the front → 5-14° outward on the head (checked on 5 head/frame cases) | Keeps the bar narrow; "at the hinges" as in D27 |
| D41 | Speakers (updates D28) | Speaker pods clamp onto the glasses' arms (1.2 mm inner wall), cup on the outer side looking at the head, slid to ~22 mm in front of the ear canal (25-27 mm from it). Assumes the arms hang ~2.5 mm off the skin in front of the ear | No temples of our own any more |

| D42 | Glasses (supersedes D32, D39-D41) | ONE printed part on a bought plastic frame (Gemini reference, user 2026-11-30): brow enclosure on the top rim (133 x 20 mm, 15 mm above the rim) holding both ToF pockets at its ends (level, 11° out, boards slide in from the top) and a wire tunnel with the Y-splits, ONE cable out of the left end (11 sensor wires: 3V3, 5V, GND, SDA, SCL, XSHUT1/2, INT1/2, TRIG, ECHO; ECHO divider stays in the neck unit; + 4 speaker wires = 15 of 16 pins); HC-SR04 housing over the nose bridge built in at 7° down (Ø18 holes for the Ø16 cans); camera housing at the right lens's top outer corner at 13° down (12 x 13.5 window for the 10.8 lens block). ±4° via shim strips on the HC pads / washers on the camera standoffs. No rear lip (it hit the forehead): foam tape + 2 zip ties + the band hold it. Speaker pods clip on the arms. Printed upside down; 45° wedges on the housings. Part dimensions re-researched (Camera Module 3 brief; HC-SR04 datasheet; VL53L0X listings), larger value wins | User: Gemini render, "never undersize", fixed angles + shims, delete old versions |
| D43 | Neck unit look | Chamfered (3 mm) box with a chamfered 4 mm cap; rocker + 12 mm button on the cap, GPS inside under the cap, charger flat on the floor with USB-C through the outer face; 98.8 x 135.4 x 46.9 mm. Camera ribbon slot in the outer wall + optional HDMI window kept | User: Gemini neck-unit render |
| D44 | 360° room reconstruction at startup: rejected → future work (confirmed by the user 2026-12-04: future work only, no look-around mode for the demo) | Idea (user, 2026-12-02): the user turns 360° at startup, SightWise rebuilds the room and later uses it for low obstacles and stairs. Not built: (1) turning in place is pure rotation, so one camera gets no parallax and no depth (a panorama, not 3D), and the range sensors only see head height; (2) using the map while walking needs the user's position at every step, which needs visual(-inertial) odometry, and there is no IMU (D29) and no spare CPU beside the ~180 ms detector; (3) a stale map (moved chairs, people) that says "clear" is a safety risk next to the cane. Monocular depth (MiDaS / Depth Anything) is ~1-3 s/frame on a Pi 4. Kept instead: ground-plane distance from the box bottom (step 3.4). Future work: IMU + VIO or a depth camera (e.g. OAK-D) | Decided with the user 2026-12-03; cite in the report (design alternatives + future work) |

| D45 | Hardware build (supersedes D26's printed parts, D32, D37, D38, D42, D43) | A shop fits the camera, HC-SR04 and 2 x VL53L0X onto a plain pair of glasses and the rest into a box worn at the nape, from `docs/shop_spec.md` + the v3 diagram. No 3D print; Phase 2 cancelled; `cad/` kept as design history | User, 2026-12-03/04: printing is not possible; the Pi and sensors are already with the shop |
| D46 | Audio (supersedes the speakers in D19, D25, D28, D41) | Wired headphones in the Pi's 3.5 mm jack. PAM8403 + 2 speakers + USB card dropped; glasses cable 11 wires (was 15). Recommend one earbud or open-ear headphones so traffic stays audible | User, 2026-12-02 |
| D47 | HC-SR04 angle (supersedes the HC-SR04 angle in D27/D33; reverses D27's rejection of a floor-facing ultrasonic) | **42° down** (±3°): beam axis meets the floor 1.78 m ahead (1.6-2.0 m over the tolerance), 30° beam footprint 1.0-3.1 m, flat-floor slant range ~2.4 m. Used as a floor monitor: startup baseline (2 s standing still), alert on sustained change (+0.25 m ≈ 17 cm step down, −0.22 m ≈ 15 cm obstacle) over several consecutive readings; no echo = "unknown", never "drop". Forward head height now covered only by the ToFs (≤ 1.2 m) and the camera | User, 2026-12-03: look at the ground 1.5-2 m ahead. Known trade-offs (also the reasons in D27): a ±5° head nod changes the reading +0.27/−0.20 m (≈ one step), smooth floors can scatter the ping; test on the demo floor Dec 7 |
| D48 | Camera ribbon (updates D29, D36) | A 15-pin ribbon, 30-50 cm, was found: no CSI-to-HDMI adapter. The box sits so the ribbon is not pulled tight when the head turns | User, 2026-12-04 |
| D49 | Pinout v3 (supersedes the claude.ai wiring artifact) | `docs/shop_spec.md` + `docs/diagram/sightwise_wiring_v3.png` (generated by `docs/diagram/make_wiring_diagram.py`). ToF #1 = LEFT (XSHUT GPIO21 pin 40, INT GPIO26 pin 37), ToF #2 = RIGHT (XSHUT GPIO16 pin 36, INT GPIO6 pin 31); HC-SR04 TRIG GPIO23 pin 16, ECHO GPIO24 pin 18 via 1.5k/2.2k; all glasses grounds on pin 9, glasses 3V3 pin 17, 5V pin 4; INA219 GND pin 25; fan GPIO17 via 1 kΩ + NPN; button GPIO27/pin 34; mic and GPS as in v2 | Written 2026-12-03/04 for the shop; the 11-wire cable has one GND, so one GND pin for the glasses |
| D50 | Report (supersedes D15) | FYP-2 report on the FAST LaTeX template, built locally (TeX Live). End-to-end numbers not yet measured on the shop-built glasses are projections from our measured benchmarks and are labelled "estimated/projected", never as walk-test results. Team and work division as in the FYP-1 report (Anhar Munir, Muhammad Hammad ur Rehman, Ali Hamza); the report never says one member did the implementation. Every evaluator remark is mapped in Phase 10 | User, 2026-12-03/04: hardware returns after the report deadline |
| D51 | HC-SR04 angle (supersedes D47; restores D27's forward aim at D33's 7°) | **Forward, 7° down (±3°)**, head/chest height. Front guard in sw-reflex (`sonar.mode = front`, default): median of 3, beep (4 fast high tones, both ears) when < 1.5 m for 2 consecutive readings, 3 s cooldown + repeat; out of range ≥ 4 m. At 7° the cone's lower edge (22°) meets the floor 3.96 m ahead, past the 4 m limit, so the floor never echoes. Floor monitor kept in code as `sonar.mode = floor` (not used). Floor drop-offs closer than ~2.4 m are left to the white cane (D30); the camera covers stairs/potholes from ~2.4 m. No new hardware | User, 2026-12-05, after the comparison: head-level collisions are what a cane misses (Manduchi & Kurniawan 2011); the floor mode repeated the cane's job and risked failing on the classroom tiles (head nod ≈ one step; shiny floor scatters the ping) |
| D52 | Audio output (supersedes D46's jack-only output; D46's wired earphones stay for the wearer) | Every sound goes to the PipeWire output `sightwise_out` (`systemd/pipewire/60-sightwise-out.conf`), which copies it to the Pi's 3.5 mm jack (wearer earphones, splitter) AND the paired Bluetooth speaker (JBL Go 3) so the ~15 panel members hear the system. sw-reflex `audio.device = auto` = chain `pipewire:NODE=sightwise_out|plughw:Headphones`; config.py uses the jack when the PipeWire socket is missing; services wait up to 30 s for PipeWire at boot. Jack path is not delayed to match Bluetooth. Known risks kept from D46: the speaker plays ~0.2 s behind the jack (Bluetooth latency), may sleep and clip the first word after idle, and can drop; the jack keeps working in every case. Idle-sleep clipping ("table" -> "le") fixed: WirePlumber rule `session.suspend-timeout-seconds = 0` for the jack + Bluetooth nodes and the combined sink (`systemd/pipewire/60-sightwise-nosuspend.conf`). **Update 2026-12-08: no AUX earphones available, so the demo uses the Bluetooth speaker only**; the jack branch stays (harmless, and the fallback if the speaker fails) | User, 2026-12-08: demo audience of ~15 must hear the output |

## Not yet specified

- 2026-12-04: Phase 2 cancelled (D45); the Phase 2 items below are history.
- Answered 2026-12-04 (user): demo is inside a classroom at FAST with a tiled floor (walk route = classroom aisle; test D47 on that tile on Dec 7). Title page unchanged ("Sight Wise: AI-Powered Smart Glasses for the Visually Impaired", supervisor Ms. Zoya Sumbul Zaheer, no co-supervisor). Passwordless sudo on the Pi: yes, set up on Dec 7. Work Division left to us, built on the FYP-1 split:
  - Anhar Munir: outdoor perception (outdoor model export/quantization benchmarks, outdoor video testing), camera stream optimisation.
  - Ali Hamza: currency on full-res stills, hardware selection research + power chain, phrase catalog / voice clips.
  - Muhammad Hammad ur Rehman: indoor perception core (class map, tracker, hazard scorer), C++ sw-reflex (sensors, arbiter, audio), router + integration.
  - All members: architecture, hardware spec with the shop, testing, report, demo.
- Phase 2: answered 2026-11-30: printed frame (D32), 1.70 m user (D33), soldered harness (D34). The wiring canvas's headband artboard is stale. No calipers or tape: part dimensions from `cad/parts.py`, head sizes from `cad/anthro.py`. Open: user's review of the v2 renders before printing.
- Phase 2: caliper measurements of every part after purchase (list in companion doc); head circumference; final sensor angles.
- Single print only (256 mm, PLA, STL): design with slotted holes, foam pads, generous clearance; no fit-test coupon.
- Phase 5: clips rendered offline with Piper on the laptop (no cloud account needed).
- Phase 6: script of the Urdu demo pages (Nastaliq or Naskh) — answered by probe 1.4 on real photos.
- Phase 1.2 → 5.3: offline English voice (Kokoro vs Piper) — answered by the benchmark, not a question.
- Phase 8: the shop's real angles, pins and cable routing are unknown until Dec 7 (photos requested in the spec).

## Always / Never

- Always: measure before and after every change that claims a speed-up; keep the reflex layer running whatever else fails; every spoken string comes from the phrase catalog; every phase ends with a commit.
- Never (before Dec 10): Urdu voice commands; VLMs; porting the detector to C++; training new detection models; handwriting OCR; a phone app; features not in this plan.

## Progress

| Phase | Status |
| --- | --- |
| 0 Setup and baseline | Done 2026-11-30 (git, deploy, baseline 316/416 ms on 5 V/3 A, requirements-pi.txt) |
| 1 Risk probes | Not started |
| 2 Frame CAD + print | Cancelled 2026-12-04 (D45): shop build. D42/D43 CAD kept as design history |
| 3 Perception core | 3.1 camera done (committed); 3.2 class map, 3.3 tracker, 3.4 hazard scorer written + 19 unit tests pass (2026-12-03); not yet in `main.py`; 3.5 cut |
| 4 sw-reflex (C++) | Not started |
| 5 Voice tiers | Not started |
| 6 Reading + currency | Not started |
| 7 Commands + integration | Not started |
| 8 Hardware + assembly | Shop is assembling from the v3 spec (sent 2026-12-04); bring-up Dec 7 |
| 9 System testing | Not started |
| 10 Report + cross-check | Template + FYP-1 report + remarks received 2026-12-03; remark map in Phase 10; drafting Dec 5 |
| 11 Freeze, rehearse, next | Not started |
