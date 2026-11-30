# SightWise v3 — handoff (2026-11-30 00:40 PKT) — for Claude Code on the laptop

Read this first, then `CLAUDE.md` (working rules, commands) and `plans/pending/sightwise-v3-demo.md` (plan + decisions D1–D30).
Companion doc: https://claude.ai/artifact/JmGnnTVAxU3WgegN3GnYwt · Wiring diagram v3: https://claude.ai/artifact/WryCGpvtEDoQrc3HgvnEJ4 (pinout valid; headband artboard stale since D26).
Copies of this file: repo `HANDOFF.md` and claude.ai Project doc `claude/iteration3_handoff.md` (keep identical).

## Goal and dates
- Proactive SightWise: hazards announced automatically while walking (beeps from range sensors, short phrases from the camera); "what's in front", reading (English + Urdu) and currency on request.
- Report due **Dec 6** (user's template, not yet received). Demo **Dec 10**, freeze Dec 8. Today is Nov 30: everything is behind the plan's dates; re-plan the remaining phases with the user first.

## What changed on 2026-11-30 (decisions D26–D30 in the plan)
- **Form factor (D26):** glasses-mounted sensor pod + **neck unit worn high at the nape**: Pi, battery chain, PAM8403, fan, mic, GPS, button, switch. The headband (D13) is dropped. About 70 g on the head instead of 330 g, and it matches "smart glasses".
- **Sensor layout (D27):** along the brow bar:
  - ToF left and right at the hinges, level, tilted 10–12° outward: a side guard at head level within ~1.2 m.
  - HC-SR04 forward, 5–8° down: head/chest obstacles from 0.5 to 3.5 m.
  - Camera forward, ~12° down: ground visible from ~2.4 m. Keep it within ~20 mm of the bridge.
  - Every mount keeps its tilt slot.
- **Why the HC-SR04 does not point at the ground:** the user asked for 2–2.5 m ahead, which needs 33–39° down. With no IMU, a ±5° head nod moves the reading ~0.4 m (dr/dθ = −h·cosθ/sin²θ ≈ −4.6 m/rad at 33°, h = 1.6 m), but a 15 cm step only changes it ~0.28 m. Smooth floors also reflect the ping away, which reads as a fake drop-off. The user accepted the forward placement.
- **Speakers (D28):** one 20 mm speaker per temple arm in an open-ear pod, 1–2 cm in front of the ear canal. The amp stays in the neck unit. The harness is now 12 sensor wires + 4 speaker wires + the camera FFC.
- **Parts (D29):** no new items beyond the existing shopping list, so no IMU, no second HC-SR04 and no 1 m FFC. The 50 cm FFC must reach the neck unit: bridge → temple → behind the ear → nape is a ~41 cm budget.
- **Known limitation (D30):** ground drop-offs closer than ~2.4 m aren't covered by any range sensor. The camera's stairs/pothole/speed-breaker classes cover them from ~2.4 m. SightWise is a secondary aid used **with a white cane**; say so in the report.

## Status
- Plan, architecture, pinout, shopping list: done. `sightwise.service` disabled on the Pi.
- **Phase 0: files written, NOT run** (the folder still has no `.git` as of Nov 30). Files: `.gitignore`, `tools/deploy.sh`, `tools/latency_probe.py`, smoke-tested only with stand-in modules. Missing: `requirements-pi.txt`.
- **CAD v1 (headband): done but superseded.** `cad/parts.py` (every dimension with source + confidence; no calipers), `geom.py`, `front_pod.py` (tilting holders: M3 pivot + curved lock slot, peg on the inner side, collision check), `rear_module.py` (boards, fit check with envelopes), `fov_check.py` (ray test), `plate.py` (one 256 mm bed), `render.py`. All checks passed, and each was proven able to fail. Reuse the holder, slot and check code for v2.
- Parts not bought yet (the user's contact was due to reply). Report template not received.

## Open questions for the user
1. Glasses: clip the pod onto an **existing pair of glasses/sunglasses** he owns (recommended: no fit risk), or print a full frame (needs nose-bridge width and temple length)?
2. Front pod wiring: solder 26–28 AWG wires to the ToF/HC-SR04 boards plus one 16-pin connector at the neck unit (recommended), or keep Dupont plugs? Dupont makes the pod bigger.
3. Head size (circumference above the eyebrows) and height (eye height for the sensor angles; 1.6 m assumed).
4. The C++ VL53L0X gate (D7, Nov 26/28) has passed with no hardware: confirm Python sensors for the demo, with C++ only for the arbiter/audio if time allows.
5. Re-plan the remaining phases against Dec 6 / Dec 10.

## Next action (in order, each with the user's go-ahead)
1. **Phase 0 with the shell:**
   - The user renames the folder before opening Claude Code: `mv ~/Desktop/SightWise/pi_code ~/Desktop/SightWise/sightwise`.
   - Then: `git init -b main`; commit 1 = the code as copied; commit 2 = `git rm` of `main.py.bak*`, `main.py.before_*`, `core/*.bak*`, `core/*.save`, `hardware/*.bak`, `modules/sensors/distance.py.bak`, `modules/sensors/distance.pymain.py`, the empty `README.md` and `islamabad_map.db`; commit 3 = tools + cad + docs + CLAUDE.md + HANDOFF.md.
   - Deploy, run the latency probe on the Pi, `pip freeze` → `requirements-pi.txt`, then `./tools/deploy.sh pull docs` and commit the baseline.
2. **CAD v2:**
   - Glasses sensor pod: brow-bar clip, 4 tilt holders per D27.
   - Temple speaker pods.
   - Neck unit: adapt `rear_module.py`. Swap the head saddle and band slots for a neckband/lanyard mount, add the FFC strain relief and a harness entry for 16 wires.
   - Recompute `docs/wiring_lengths.md` for the new routing.
   - Run collision, ray, fit and plate checks; send renders to the user.
3. Rebuild the FOV side-view simulator for the new angles (optional, since the angles stay adjustable after printing).
4. Phases 1–11 per the plan (risk probes, perception core, reflex, voice, reading/currency, integration, bring-up, tests, report, freeze).

## Environment
- Laptop: Fedora, user `Bandit`. Repo at `~/Desktop/SightWise/pi_code` (→ `sightwise` after the rename). FreeCAD via Flatpak; PrusaSlicer.
- Pi 4 4GB, Raspberry Pi OS 64-bit, `bandit@SightWise`, `/home/bandit/sightwise`, venv with system site packages (Nov 24 freeze: opencv-python 5.0.0.93, ultralytics 8.4.172, torch 2.6, ncnn, pyzmq 26.4.0, vosk 0.3.45, picamera2 0.3.37, onnxruntime 1.30).
- Use the Pi's IP (`hostname -I`); `.local` doesn't resolve on Fedora.

## Current code (reviewed, unchanged since Nov 24)
- Vosk ASR (paused while speaking), espeak-ng + `aplay -D plughw:Headphones`, Tesseract OCR, currency `.pt`, Ultralytics NCNN (indoor `indoor_v2a_416_fp16`, outdoor `outdoor_512_fp32`), GPS NEO-M8N on /dev/ttyS0 + OSM navigation.
- Inherited measurements: indoor 182 ms (5.5 fps), outdoor 257 ms (3.9 fps); Python overhead 18–25 ms/frame.
- Problems: 12 MP continuous capture; SafetyMonitor and Speaker fight over aplay; navigation blocks commands; "goodbye" stops everything; duplicate outdoor classes (Car/car, Speed Breaker/speed_breaker); stale requirements.txt.

## Skills review
- ✅ planning gate respected; the user approved Phase 0 and the CAD v1 work, and agreed the D26–D30 changes.
- ✅ verification: CAD checks proven able to fail before being trusted.
- ⚠️ CAD v1 was built before the form factor settled; confirm open question 1 before drawing v2.
- ⚠️ image-blocking and onboarding hooks in claude.ai sessions; see CLAUDE.md "Gotchas".
