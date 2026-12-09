# sw-reflex — range sensors, alert arbiter and audio for SightWise (C++)

`sw-reflex` is the fast "reflex layer" of the SightWise glasses (plan Phase 4,
decisions D1, D7, D31, D46, D49, D51). It:

* reads the two side **VL53L0X** ToF sensors (head-height guard, left/right) and the
  forward **HC-SR04** (7° down, head/chest-height guard ahead, D51; `sonar.mode = floor`
  switches it to the old floor monitor of D47 if the sensor is re-tilted to 42°);
* beeps within milliseconds when something is too close — **left sensor → left ear,
  right sensor → right ear** (stereo headphones on the Pi jack, D46);
* is the **only program that plays audio**: Python sends spoken alerts to it over
  ZeroMQ and the arbiter decides what plays when (**P0 beep > P1 hazard > P2 info**);
* publishes range / floor / beep events to Python for the world model.

The Python client is `ipc/reflex_client.py` (protocol in `ipc/protocol.py`).

---

## Build

### Laptop (Fedora)

```bash
sudo dnf install cmake gcc-c++ zeromq-devel alsa-lib-devel libgpiod-devel   # libs optional
cmake -S reflex -B reflex/build
cmake --build reflex/build -j
ctest --test-dir reflex/build --output-on-failure
```

Every library is optional. CMake prints which backends it found:

```
-- sw-reflex backends: gpiod=ON alsa=ON zmq=ON
```

| missing library | effect |
|-----------------|--------|
| libgpiod (v2)   | real sensors unavailable → use `--fake` |
| ALSA            | audio goes to the null sink (silent, real-time paced) |
| ZeroMQ          | no-IPC mode (events dropped, no commands) |

Force a backend off with `-DREFLEX_WITH_GPIOD=OFF` (also `_ALSA`, `_ZMQ`).

### Raspberry Pi (Raspberry Pi OS trixie)

```bash
sudo apt install cmake g++ libgpiod-dev libasound2-dev libzmq3-dev
cmake -S reflex -B reflex/build && cmake --build reflex/build -j4
ctest --test-dir reflex/build
```

I2C must be enabled (`raspi-config` → Interface → I2C) and the user must be in the
`i2c` and `gpio` groups. Run from the repo root so `data/clips` and `reflex/reflex.ini`
are found (or pass `--config`).

---

## Run modes

| command | what it does |
|---------|--------------|
| `reflex/build/sw-reflex` | service mode: real sensors, ALSA, ZeroMQ |
| `sw-reflex --fake` | simulated sensors (built-in timeline: wall approaching on the left, head nod, step down, low obstacle, right-side object, no-echo burst) |
| `sw-reflex --fake --scenario reflex/scenarios/stairs_and_wall.txt` | your own timeline |
| `sw-reflex --sensors-only` | print readings and rates (bring-up; add `--fake` on a laptop) |
| `sw-reflex --selftest` | beeps (L, R, drop, obstacle), then a P2 clip interrupted by a P1 clip, then a mute check; exit code 0 = pass |
| `sw-reflex --latency-log 60` | run 60 s, log sensor-timestamp → ALSA-write per beep, print p50/p95 |

Options: `--config FILE`, `--set section.key=value` (repeatable), `--audio-device DEV`
(`null`, `file:/tmp/out.wav` to record the output, `alsa:NAME` to force an ALSA device),
`--no-ipc`, `--duration SECONDS`.

All logs go to stdout with timestamps (→ the systemd journal).

### Bring-up checklist on the Pi (Dec 7)

1. `i2cdetect -y 1` before starting: 0x29 (both ToFs share it until boot) + 0x40 (INA219).
2. `reflex/build/sw-reflex --sensors-only`: log lines `tof_left moved 0x29 -> 0x30`,
   `tof_left ready at 0x30`, `tof_right ready at 0x29`, `HC-SR04 ready`; rates ~30 / 30 / 15 Hz.
   `i2cdetect -y 1` while it runs: 0x29, 0x30, 0x40.
3. Hand in front of each ToF → that column drops below 500. Face a wall 1 m away → sonar ≈ 1000; face open space → sonar mostly none (the floor must not echo).
4. `sw-reflex --selftest` with headphones: left beep in the left ear, right in the right.
5. `sw-reflex --latency-log 60` and walk at a wall: p95 must be < 100 ms.

---

## Protocol (JSON, UTF-8, ZeroMQ)

reflex **binds** both sockets; Python **connects**.

**Commands** — Python PUSH → reflex PULL, `ipc:///tmp/sw-reflex-cmd`

```json
{"type":"alert","priority":1,"clip":"car_left","ttl_ms":1500,"t":1764850000.25}
{"type":"alert","priority":2,"wav":"/tmp/tts_123.wav","ttl_ms":1500,"t":1764850000.25}
{"type":"mute","on":true}
{"type":"recalibrate"}
{"type":"ping","id":7}
```

* `priority` 1 = hazard, 2 = info (0 is reserved for reflex's own beeps).
* exactly one of `clip` (→ `<clips_dir>/<clip>.wav`, relative id, no `..`) or `wav` (absolute path).
* `t` = `time.time()` when sent; the alert is dropped if `now - t > ttl_ms` when it would start.
* `mute` silences P1/P2 only (and stops a playing P1/P2); P0 beeps always play.

**Events** — reflex PUB → Python SUB, `ipc:///tmp/sw-reflex-evt`

```json
{"type":"range","sensor":"tof_left","mm":432,"t":1764850000.123}
{"type":"range","sensor":"sonar","mm":null,"t":1764850000.123}
{"type":"floor","state":"drop","baseline_mm":2401,"delta_mm":346,"t":1764850000.5}
{"type":"beep","sensor":"tof_right","mm":419,"t":1764850001.0}
{"type":"pong","id":7,"t":1764850001.1}
```

* `range`: raw latest reading per sensor, at most `ipc.range_hz` (10) per sensor; `null` = nothing in range / no echo.
* `floor`: sent on every state change (`ok`, `drop`, `obstacle`, `unknown`).
* `beep`: a P0 beep was triggered (`mm` = the filtered distance that caused it).

Python:

```python
from ipc.reflex_client import ReflexClient
rc = ReflexClient(on_floor=lambda ev: print("floor", ev["state"]))
rc.send_alert(1, clip="car_left")      # True if handed to reflex, False if reflex is down
rc.ping(0.5)                           # round trip in seconds or None
rc.latest_range("tof_left")            # last range event dict or None
rc.close()
```

---

## Config keys (`reflex/reflex.ini`)

| key | default | meaning |
|-----|---------|---------|
| `tof.close_mm` | 500 | ToF median closer than this = hazard |
| `tof.confirm` | 2 | consecutive close medians before a beep |
| `tof.cooldown_ms` | 5000 | per-sensor gap between beeps (repeats if still close) |
| `tof.median_window` | 3 | |
| `tof.out_of_range_mm` | 8000 | ≥ this = nothing in range (chip reports ~8190) |
| `tof.i2c_bus`, `tof.gpiochip` | `/dev/i2c-1`, `/dev/gpiochip0` | |
| `tof.left_xshut/left_int/left_addr` | 21 / 26 / 0x30 | VL53L0X #1 LEFT (D49) |
| `tof.right_xshut/right_int/right_addr` | 16 / 6 / 0x29 | VL53L0X #2 RIGHT |
| `tof.timing_budget_us` | 33000 | ~30 Hz back-to-back |
| `tof.use_int_pin` | true | wait on INT edges (auto-fallback to polling) |
| `tof.left_enabled`, `tof.right_enabled` | true | |
| `tof.rate_hz` | 30 | fake sensors only |
| `floor.calib_ms` | 2000 | baseline window (stand still) |
| `floor.calib_min_valid` | 0.5 | fraction of echoes needed, else `unknown` + retry |
| `floor.drop_mm` | 200 | median > baseline + this … |
| `floor.obstacle_mm` | 180 | median < baseline − this … |
| `floor.confirm` | 4 | … for this many consecutive readings |
| `floor.median_window` | 5 | |
| `floor.cooldown_ms` | 4000 | gap between floor beeps |
| `floor.unknown_after` | 4 | consecutive lost pings → `unknown` |
| `sonar.trig`, `sonar.echo` | 23, 24 | BCM numbers |
| `sonar.ping_interval_ms` | 66 | ~15 Hz (clamped to ≥ 60) |
| `sonar.echo_timeout_ms` | 30 | no falling edge within 30 ms = no echo |
| `sonar.min_mm`, `sonar.max_mm` | 20, 4500 | plausible range |
| `sonar.enabled` | true | |
| `audio.device` | auto | Pi: `pipewire:NODE=sightwise_out\|plughw:Headphones` (jack + Bluetooth, else jack; D52), `default` elsewhere; `null`, `file:…`, `alsa:…`; `a\|b` tries each in order |
| `audio.rate` | 48000 | output rate (clips are resampled) |
| `audio.period_us`, `audio.buffer_periods` | 10000, 4 | 10 ms periods, 40 ms buffer |
| `audio.clips_dir` | `data/clips` | relative to the working directory |
| `audio.beep_volume` | 0.6 | 0..1 |
| `audio.beep_ttl_ms` | 1000 | |
| `ipc.enabled` | true | |
| `ipc.cmd_endpoint`, `ipc.evt_endpoint` | `ipc:///tmp/sw-reflex-cmd`, `…-evt` | |
| `ipc.range_hz` | 10 | max range events per sensor per second |
| `ipc.default_ttl_ms` | 1500 | for alerts without `ttl_ms` |

Unknown keys are reported at startup (typo guard).

---

## How it works

```
 VL53L0X L ─thread─┐                                  ┌─> AudioPlayer thread ─> ALSA (open once)
 VL53L0X R ─thread─┼─> mailboxes ─> LOGIC thread ─────┤      (arbiter P0>P1>P2)
 HC-SR04   ─thread─┘   (latest     ToF policy x2      └─> Ipc PUB ──> Python SUB (events)
                        value)     floor detector
 Python PUSH ──> Ipc PULL thread ──> alerts / mute / recalibrate / ping
```

**Threads never wait on each other.** Each sensor thread overwrites a one-slot
"latest value" mailbox and rings a shared doorbell (condition variable). The logic
thread wakes immediately, processes only the newest sample of each sensor, and hands
beeps to the audio thread through a mutex-protected queue (a few microseconds; it
never waits for sound to play).

**VL53L0X driver** (`src/hw/vl53l0x.cpp`) — a port of Pololu's Arduino library onto
Linux `i2c-dev` (`I2C_RDWR` ioctl, repeated-start register reads). Init: model id
check (0xEE) → read the "stop variable" → disable MSRC/pre-range limit checks →
signal-rate limit 0.25 MCPS (Q9.7: 0.25 × 128 = 32) → reference-SPAD setup from
factory NVM → ST's tuning table → "data ready" interrupt on GPIO1, active low →
timing budget (overheads + step timeouts; final-range gets the rest) → VHV and phase
calibration → back-to-back continuous mode.

**XSHUT re-addressing** — every VL53L0X boots at 0x29. Hold both XSHUT low, raise
#1 (GPIO21), write 0x30 into its address register, raise #2 (GPIO16, stays at 0x29).

**HC-SR04 timing** (`src/hw/sensors_real.cpp`) — a 10 µs TRIG pulse, then the echo
pulse width is measured from **kernel timestamps** of libgpiod v2 edge events
(`CLOCK_MONOTONIC`), so thread scheduling delay does not enter the measurement.
`distance_mm = width_µs × 0.1715` (343 m/s ÷ 2), e.g. a wall 1.5 m ahead → ~8.7 ms pulse.
At 7° down the lower edge of the ±15° cone (22° down) meets the floor 1.60 / tan 22° = 3.96 m
ahead, past the 4 m limit, so the floor does not echo in front mode.

**ToF beep rule** (`src/core/tof_policy.cpp`) — median of the last 3 (none = far);
close if < 500 mm; beep after 2 consecutive close medians; then a 5 s cooldown per
sensor; still close after the cooldown → beep again.

**Front guard** (`sonar.mode = front`, default, D51) — the ToF rule with its own numbers
(`[front]`): median of 3 (no echo / ≥ 4000 mm = far); close if < 1500 mm (~1.2 s of
warning at 1.2 m/s); beep after 2 consecutive close medians (four fast high tones, both
ears); 3 s cooldown, then repeat while still close.

**Floor monitor** (`sonar.mode = floor` only, `src/core/floor_detector.cpp`, D47) — 2 s baseline (median, needs
≥ 50 % valid echoes, otherwise `unknown` and retry); then median-of-5 per reading;
> baseline + 200 mm for 4 consecutive → `drop` (two low tones); < baseline − 180 mm for
4 consecutive → `obstacle` (four fast high tones); lost pings never count as a drop
(4 in a row → `unknown`). A 2-reading head-nod spike cannot move a median of 5.

**Arbiter** (`src/core/arbiter.cpp`) — a queue per priority; a more urgent item
interrupts a less urgent one (the player checks between 10 ms periods and calls
`snd_pcm_drop`, the interrupted item is dropped); same priority is FIFO; items older
than their `ttl_ms` are dropped; mute affects P1/P2 only.

**ALSA** (`src/hw/audio_alsa.cpp`) — opened once at startup (the old per-alert
`aplay` cost 138 ms). 10 ms period, 4-period (40 ms) buffer, start threshold one
period. Beeps are synthesised in RAM (sine + 5 ms raised-cosine fade); clips are
loaded on first use (any PCM WAV, resampled/upmixed to 48 kHz stereo) and cached.

**Latency log** — from the timestamp of the sensor reading that triggered a beep to
the return of the first `snd_pcm_writei` of that beep. Sound reaches the jack at most
one buffer (40 ms) later. The confirmation delay (2 ToF readings ≈ 33 ms after the
first close reading; ≥ 4 sonar readings ≈ 0.27–0.4 s) is a deliberate part of the
rule and is not included.

## Files

```
reflex/
  CMakeLists.txt  reflex.ini  README.md  scenarios/stairs_and_wall.txt
  src/core/   pure logic: json, protocol, config, median, mailbox, tof_policy,
              floor_detector, arbiter, pcm (beeps/WAV), scenario, sonar_math, latency, clock, log
  src/hw/     i2c_dev, vl53l0x, gpio (libgpiod v2), sensors_real, sensors_fake,
              audio_alsa, audio_null, ipc_zmq
  src/app/    main, reflex_app (logic thread + command handler), audio_player
  ../tests/reflex/  check.h + test_{median,floor,tof_policy,arbiter,protocol,misc,sensor_log,audio_player}.cpp
              (kept with the project's other tests; CMakeLists.txt builds them from there)
```
