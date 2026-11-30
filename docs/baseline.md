# Baseline latency (current code, before v3 changes)

- Date: 2026-11-30 17:18
- Host: SightWise · Python 3.13.5
- Loop length per mode: 60 s · throttled at end: throttled=0x50000
- Inherited numbers for comparison (test images, not the camera): indoor 416 NCNN 182 ms, outdoor 512 NCNN 257 ms end-to-end.

## indoor

- Model: `models/indoor/exports/indoor_v2a_416_fp16_ncnn_model` · load + warm-up 11.2 s
- Camera frame: (2592, 4608, 3) · missed frames: 0
- Throughput: 1.82 frames/s (from p50 frame time)
- RSS after loop: 559 MB · SoC 48.2 → 50.6 °C
- Last summary: "I cannot see any objects clearly."

| stage | n | p50 ms | p95 ms | max ms |
|---|---|---|---|---|
| capture | 114 | 228.0 | 230.8 | 231.6 |
| detect | 114 | 321.3 | 330.7 | 355.0 |
| describe | 114 | 0.0 | 0.0 | 0.0 |
| frame | 114 | 548.6 | 557.0 | 570.4 |

## outdoor

- Model: `models/outdoor/exports/outdoor_512_fp32_ncnn_model` · load + warm-up 4.0 s
- Camera frame: (2592, 4608, 3) · missed frames: 0
- Throughput: 1.47 frames/s (from p50 frame time)
- RSS after loop: 565 MB · SoC 51.1 → 54.0 °C
- Last summary: "I can see pothole on left, close."

| stage | n | p50 ms | p95 ms | max ms |
|---|---|---|---|---|
| capture | 90 | 227.2 | 229.7 | 240.7 |
| detect | 90 | 452.0 | 461.5 | 465.1 |
| describe | 90 | 0.0 | 0.0 | 0.0 |
| frame | 90 | 678.7 | 689.8 | 693.6 |

## Audio

| stage | n | p50 ms | p95 ms | max ms |
|---|---|---|---|---|
| tts_first_audio (espeak-ng) | 10 | 19.5 | 247.0 | 247.0 |
| aplay_50ms_clip | 10 | 139.6 | 168.6 | 168.6 |
