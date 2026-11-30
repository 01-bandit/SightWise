# Baseline latency (current code, before v3 changes)

- Date: 2026-11-30 17:41
- Host: SightWise · Python 3.13.5
- Loop length per mode: 60 s · throttled at end: throttled=0x0
- Inherited numbers for comparison (test images, not the camera): indoor 416 NCNN 182 ms, outdoor 512 NCNN 257 ms end-to-end.

## indoor

- Model: `models/indoor/exports/indoor_v2a_416_fp16_ncnn_model` · load + warm-up 7.9 s
- Camera frame: (2592, 4608, 3) · missed frames: 0
- Throughput: 3.17 frames/s (from p50 frame time)
- RSS after loop: 562 MB · SoC 50.6 → 59.9 °C
- Last summary: "I cannot see any objects clearly."

| stage | n | p50 ms | p95 ms | max ms |
|---|---|---|---|---|
| capture | 189 | 119.9 | 127.3 | 134.2 |
| detect | 189 | 196.2 | 209.9 | 295.4 |
| describe | 189 | 0.0 | 0.0 | 0.0 |
| frame | 189 | 315.5 | 333.5 | 417.2 |

## outdoor

- Model: `models/outdoor/exports/outdoor_512_fp32_ncnn_model` · load + warm-up 2.4 s
- Camera frame: (2592, 4608, 3) · missed frames: 0
- Throughput: 2.41 frames/s (from p50 frame time)
- RSS after loop: 566 MB · SoC 58.9 → 62.8 °C
- Last summary: "I cannot see any objects clearly."

| stage | n | p50 ms | p95 ms | max ms |
|---|---|---|---|---|
| capture | 145 | 115.9 | 118.2 | 120.6 |
| detect | 145 | 299.4 | 306.1 | 321.6 |
| describe | 145 | 0.0 | 0.0 | 0.0 |
| frame | 145 | 415.6 | 423.1 | 437.4 |

## Audio

| stage | n | p50 ms | p95 ms | max ms |
|---|---|---|---|---|
| tts_first_audio (espeak-ng) | 10 | 19.8 | 197.3 | 197.3 |
| aplay_50ms_clip | 10 | 138.0 | 140.5 | 140.5 |

> **Power note:** this run is on a 5 V / 3 A wall adapter, `throttled=0x0` before and after. The earlier run on the
> laptop's USB-A port (under-voltage + throttling, `0x50000`) is kept in `baseline_laptop_usb.md`: every stage was
> ~1.4-1.9x slower there, so a weak supply alone nearly halves the frame rate. The battery chain (XL4015 at 5.1 V)
> must be checked with `vcgencmd get_throttled` under full load in Phase 8.
