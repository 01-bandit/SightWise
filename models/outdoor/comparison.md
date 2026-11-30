# Quantization comparison — outdoor

Model `models/outdoor/sightwise_outdoor_v1-5/weights/best.pt` · val subset 500 images (seed 0) · conf 0.001 / IoU 0.6 · laptop CPU latency (indicative only)

| variant | imgsz | size MB | mAP50 | Δ vs ONNX FP32 | mAP50-95 | worst safety-class Δ AP50 | CPU infer ms | status |
|---|---|---|---|---|---|---|---|---|
| pytorch_fp32 | 512 | 5.96 | 0.7317 | -0.0153 | 0.5183 | -0.070 (motorcycle) | 68.8 | ok |
| onnx_fp32 | 512 | 11.65 | 0.7470 | +0.0000 | 0.5327 | +0.000 (Poles) | 38.1 | ok |
| onnx_int8 | 512 | 5.39 | 0.7358 | -0.0112 | 0.5322 | -0.060 (pothole) | 39.3 | ok |
| ncnn_fp32 | 512 | 11.61 | 0.7470 | +0.0000 | 0.5327 | +0.000 (Poles) | 50.4 | ok |
| ncnn_fp16 | 512 | 5.88 | 0.7469 | -0.0001 | 0.5329 | -0.002 (car) | 49.2 | ok |
| tflite_fp16 | 512 | | | | | | | failed: AssertionError: ERROR ❌️ quantize=16 (FP16) is not s |
| tflite_int8 | 512 | | | | | | | failed: AssertionError: LiteRT export only supported on Linu |
| openvino_int8 | 512 | 3.42 | 0.7440 | -0.0030 | 0.5325 | -0.031 (Traffic Lights) | 25.2 | ok |