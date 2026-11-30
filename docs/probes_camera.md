# Camera modes probe (Phase 1.3)

- Date: 2026-11-30 23:40 · 20 s per mode · indoor model loaded
- Stream B sensor mode: {'bit_depth': 10, 'output_size': (2304, 1296)}

## A current 4608x2592

- frame (2592, 4608, 3), 2.15 frames/s, this process 208 % CPU (100 % = one core)

| stage | n | p50 ms | p95 ms | max ms |
|---|---|---|---|---|
| capture_array | 43 | 72.5 | 78.2 | 83.5 |
| RGB→BGR copy | 43 | 49.9 | 55.6 | 78.6 |
| detect (indoor) | 43 | 194.7 | 223.2 | 6436.0 |

## B stream 1280x720

- frame (720, 1280, 3), 5.30 frames/s, this process 348 % CPU (100 % = one core)

| stage | n | p50 ms | p95 ms | max ms |
|---|---|---|---|---|
| capture_array | 107 | 5.4 | 6.7 | 9.0 |
| RGB→BGR copy | 107 | 0.0 | 0.0 | 0.0 |
| detect (indoor) | 107 | 181.4 | 197.2 | 217.7 |

## B camera only (no detector)

- 30.1 frames/s, 23 % CPU, capture p50 33.3 ms

## Full-res still from stream B (autofocus cycle + switch + capture + back)

| run | AF ms | switch+capture ms | total ms | AF ok | shape |
|---|---|---|---|---|---|
| 1 | 395 | 394 | 789 | True | (2592, 4608, 3) |
| 2 | 25676 | 493 | 26169 | True | (2592, 4608, 3) |
| 3 | 26003 | 482 | 26485 | True | (2592, 4608, 3) |
| 4 | 26370 | 497 | 26867 | True | (2592, 4608, 3) |
| 5 | 26770 | 494 | 27264 | True | (2592, 4608, 3) |

Colour check: open docs/probe_frame_raw.jpg and docs/probe_frame_converted.jpg; the natural-looking one shows the right order (see the note at the top of tools/probes/camera_modes.py).
