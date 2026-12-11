# SightWise

Smart glasses for visually impaired people, running fully offline on a Raspberry Pi 4.
SightWise warns the wearer about obstacles at head height, names hazards it sees through the camera
("chair ahead, left"), reads text aloud, identifies Pakistani currency notes, and gives walking
directions, all controlled by voice. A small local language model answers general questions, also offline.

Final Year Project, BS Software Engineering, FAST-NUCES Islamabad (2026).

![System architecture](report/figs/architecture_v3.png)

## What it does

| Feature | How |
|---|---|
| Obstacle beeps (left / right / ahead) | 2 x VL53L0X time-of-flight sensors at the hinges + HC-SR04 ultrasonic over the bridge, handled by a C++ real-time layer (`reflex/`) |
| Hazard announcements | YOLO detectors (indoor: 27 classes incl. stairs, doors, medicine; outdoor: 18 classes incl. cars, potholes, speed breakers) exported to NCNN, plus a tracker and a hazard scorer |
| Read text | Tesseract OCR on the 720p camera frame (denoise, contrast, adaptive threshold) |
| Identify currency | Image classifier for Pakistani rupee notes |
| Navigation | Offline OpenStreetMap graph of Islamabad + NEO-M8N GPS |
| Voice control | Moonshine tiny speech recognition, re-checked by Whisper tiny.en when unsure (Vosk as last fallback); Piper neural TTS + ~2,700 cached replies |
| Questions | Qwen2.5-0.5B-Instruct (Q4) on llama.cpp's `llama-server`, answers streamed sentence by sentence |

Voice commands include: "safety on" / "safety off", "indoor mode" / "outdoor mode", "what is in front of me",
"is there a chair", "where is my phone", "read text", "what note is this", "take me to ...", "where am i",
"stop navigation", "say that again", "standby" / "sight wise wake up", "goodbye". Anything else phrased
as a question goes to the language model. The system starts with safety alerts off.

## Architecture

Three services on the Pi, started at boot by systemd:

- **sw-reflex** (C++, `reflex/`, pinned to CPU core 3): reads the three range sensors, decides
  when to beep (median filter + confirmation + cooldown), and owns the audio output. A priority
  arbiter makes sure a safety beep is never delayed by speech. It also logs every sensor reading
  to CSV (`logs/`).
- **sw-main** (Python, `main.py`, cores 0-2): camera, perception (YOLO NCNN, tracker, hazard
  scoring), voice commands, OCR, currency, GPS navigation. It sends alerts to sw-reflex over ZeroMQ,
  and falls back to playing audio itself if sw-reflex is not running. A speech gate slows detection
  to 1 frame/s while the language model, OCR or currency work (the beeps are never slowed) and keeps
  the microphone from hearing the glasses' own speech and beeps.
- **sw-llm** (`llama-server`, port 8090, nice 10): the question-answering model. Its system prompt is
  cached at start-up so the first answer does not pay for it.

Audio goes to the PipeWire sink `sightwise_out`, which feeds the 3.5 mm jack and a Bluetooth
speaker at the same time.

## Hardware

Raspberry Pi 4 (4 GB), Camera Module 3, 2 x VL53L0X, HC-SR04, SPH0645 I2S microphone, NEO-M8N GPS,
2S 18650 battery pack with BMS and a 5.1 V buck converter, cooling fan, and a shutdown button.
Wiring and pinout: [`docs/shop_spec.md`](docs/shop_spec.md) and
[`docs/diagram/sightwise_wiring_v3.png`](docs/diagram/sightwise_wiring_v3.png).
Bring-up notes: [`docs/bringup.md`](docs/bringup.md).

## Results (measured on the Raspberry Pi 4)

| | Indoor model | Outdoor model |
|---|---|---|
| Format | NCNN FP16, 416 px | NCNN FP32, 512 px |
| mAP50 | 0.600 | 0.747 |
| End-to-end per frame | 182 ms (5.5 FPS) | 257 ms (3.9 FPS) |

- Side sensor beep: ~62 ms from the obstacle crossing the threshold to the beep (measured sensor
  rate plus the confirmation rule). Processing alone: median 0.3 ms, p95 1.6 ms.
- Front sensor beep: ~134 ms by the same measure.
- Speech: Piper runs at ~0.35x real time on the Pi; common replies are pre-rendered, so most
  answers start playing at once.
- Voice commands (live test, sentences played into the glasses' microphone): median 0.7 s from the
  end of the sentence to the reply when Moonshine is sure, ~4.5 s when Whisper re-checks. Commands
  understood on a recorded-mic test: 45/52 (Whisper alone: 41/52).
- Questions: first spoken sentence 2.5-6.6 s after the question is understood (was ~19 s before
  prompt caching and streaming).
- OCR preprocessing 1.3 s -> 0.5 s with the same character accuracy (99.7 % on test pages).
- Detection while running everything: ~220 ms per frame indoors.
- Camera capture optimised from 72.5 ms to 5.4 ms per frame; whole indoor frame 317 ms -> 187 ms.

Details: [`docs/baseline.md`](docs/baseline.md), [`docs/probes_camera.md`](docs/probes_camera.md),
`models/indoor/pi_comparison.md`, `models/outdoor/pi_comparison.md`, and the report in `report/`.

## Repository layout

```
main.py, config.py     sw-main entry point and settings
core/                  command router, assistant (voice command logic), model manager
hardware/              camera, microphones (Moonshine / Whisper / Vosk), GPS drivers
modules/               perception, alerts (sinks, TTS, speech gate), OCR, currency, navigation, sensors
ipc/                   ZeroMQ client for sw-reflex
reflex/                sw-reflex C++ sources, reflex.ini, CMakeLists.txt
tests/
  unit/                pytest unit tests (run anywhere)
  reflex/              C++ unit tests (built by reflex/CMakeLists.txt, run with ctest)
  hardware/            manual checks on the Pi: camera, microphone, ToF, live detection
  models/              detector / OCR / currency checks on saved images
tools/                 deploy.sh, pi_setup.sh, bring-up and latency probes, benchmarks
  nav/                 map database and routing scripts
systemd/               service files and PipeWire / WirePlumber configs
models/, data/         model metadata, map data, test images (weights are not in git)
docs/                  measurements, wiring, bring-up notes
report/                FYP report (LaTeX)
```

## Setup

On a Raspberry Pi 4 with Raspberry Pi OS (64-bit), with the repo at `~/sightwise`:

```bash
python3 -m venv --system-site-packages venv
venv/bin/pip install -r requirements-pi.txt
sudo tools/pi_setup.sh            # apt + pip packages, config.txt overlays, groups, sudoers rule, services
cmake -S reflex -B reflex/build && cmake --build reflex/build -j3   # build sw-reflex
sudo systemctl enable --now sw-reflex sw-main
```

Model weights (YOLO, Moonshine, faster-whisper, Vosk, the LLM), the Piper voice and the map data are not stored in git
(see `.gitignore`); copy them to the same paths on the Pi. `tools/generate_clips.py` re-renders
the 260 voice clips from the phrase catalog with the Piper voice. From a laptop, `SW_PI=bandit@<pi-address> ./tools/deploy.sh` copies the code to the Pi.

Run by hand (services stopped): `venv/bin/python main.py --mode indoor`. Add `--source video.mp4`
to use a video instead of the camera, or `--text-commands` to type commands.

## Tests

```bash
python -m pytest                                   # tests/unit
cmake -S reflex -B reflex/build && cmake --build reflex/build && (cd reflex/build && ctest)
venv/bin/python tests/hardware/test_tof.py         # example manual check on the Pi
```

## Sensor logs

Each run writes `logs/<YYYY-MM-DD_HH-MM-SS>/` on the Pi:
`tof_left.csv`, `tof_right.csv`, `sonar.csv` (one row per reading: time, raw and filtered distance,
close, beep) and `frames/` (a camera frame every 2 s and one per beep, named by the same timestamp).
`logs/current` points to the newest run. The newest 20 runs are kept. Copy them to a laptop with
`scp -r bandit@<pi-address>:sightwise/logs .`

## Team

- Anhar Munir
- Muhammad Hammad ur Rehman
- Ali Hamza

Supervisor: Ms. Zoya Sumbul Zaheer. Department of Software Engineering, FAST-NUCES Islamabad.
