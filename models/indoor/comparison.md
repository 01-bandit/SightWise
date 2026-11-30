# Quantization comparison — indoor_v2a

Model `runs\detect\indoor_v2a-2\weights\best.pt` · val subset 500 images (seed 0) · conf 0.001 / IoU 0.6 · laptop CPU latency (indicative only)

| variant | imgsz | size MB | mAP50 | Δ vs ONNX FP32 | mAP50-95 | worst safety-class Δ AP50 | CPU infer ms | status |
|---|---|---|---|---|---|---|---|---|
| pytorch_fp32 | 640 | 5.21 | 0.6281 | +0.0084 | 0.4780 | -0.064 (stairs) | 93.4 | ok |
| onnx_fp32 | 640 | 10.13 | 0.6197 | +0.0000 | 0.4708 | +0.000 (chair) | 48.1 | ok |
| onnx_int8 | 640 | 4.25 | 0.3896 | -0.2301 | 0.2834 | -0.995 (stool) | 47.9 | ok |
| ncnn_fp32 | 640 | 9.99 | 0.6197 | +0.0000 | 0.4708 | +0.000 (chair) | 73.6 | ok |
| ncnn_fp16 | 640 | 5.07 | 0.6179 | -0.0018 | 0.4707 | -0.065 (stairs) | 71.6 | ok |
| pytorch_fp32 | 416 | 5.21 | 0.5978 | -0.0017 | 0.4457 | -0.249 (stool) | 76.7 | ok |
| onnx_fp32 | 416 | 10.04 | 0.5995 | +0.0000 | 0.4472 | +0.000 (chair) | 22.2 | ok |
| onnx_int8 | 416 | 4.15 | 0.3808 | -0.2187 | 0.2616 | -0.452 (stool) | 23.1 | ok |
| ncnn_fp32 | 416 | 9.93 | 0.5995 | +0.0000 | 0.4472 | +0.000 (chair) | 31.0 | ok |
| ncnn_fp16 | 416 | 5.01 | 0.5997 | +0.0002 | 0.4486 | -0.000 (door) | 31.8 | ok |