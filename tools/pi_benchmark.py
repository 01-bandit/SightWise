"""Benchmark exported models ON THE RASPBERRY PI 4 (run over SSH).

Uses Ultralytics on the Pi so every format goes through identical pre/post-processing; the
'inference' column isolates the runtime/precision difference. Also records RSS memory, CPU load,
SoC temperature and throttling flags.

Setup on the Pi (64-bit Raspberry Pi OS):
  python3 -m venv ~/sw-venv && source ~/sw-venv/bin/activate
  pip install ultralytics onnxruntime ncnn psutil ai-edge-litert
Copy from the laptop:  scp -r quantization/results/<name> pi@<pi>:~/sightwise/
Run:  python tools/pi_benchmark.py --results ~/sightwise/<name> --runs 100
"""
import argparse
import json
import statistics
import subprocess
import time
from pathlib import Path, PureWindowsPath

import psutil
from ultralytics import YOLO


def soc_temp() -> float:
    try:
        return int(Path("/sys/class/thermal/thermal_zone0/temp").read_text()) / 1000
    except Exception:
        return float("nan")


def throttled() -> str:
    try:
        return subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True).stdout.strip()
    except Exception:
        return "n/a"


def pct(v: list[float], q: float) -> float:
    v = sorted(v)
    return v[min(len(v) - 1, int(round(q * (len(v) - 1))))]


def bench(weights: str, imgsz: int, images: list[Path], runs: int, warmup: int) -> dict:
    proc = psutil.Process()
    rss0 = proc.memory_info().rss
    t_load = time.perf_counter()
    model = YOLO(weights, task="detect")
    for p in images[:warmup]:
        model.predict(str(p), imgsz=imgsz, device="cpu", verbose=False)
    load_s = time.perf_counter() - t_load
    pre, inf, post, wall, cpu = [], [], [], [], []
    temp0 = soc_temp()
    psutil.cpu_percent(None)
    for i in range(runs):
        p = images[i % len(images)]
        t0 = time.perf_counter()
        r = model.predict(str(p), imgsz=imgsz, device="cpu", verbose=False)[0]
        wall.append((time.perf_counter() - t0) * 1000)
        pre.append(r.speed["preprocess"]); inf.append(r.speed["inference"]); post.append(r.speed["postprocess"])
        cpu.append(psutil.cpu_percent(None))
    return {
        "load_and_warmup_s": round(load_s, 1),
        "preprocess_ms_median": round(statistics.median(pre), 1),
        "inference_ms_median": round(statistics.median(inf), 1),
        "inference_ms_p95": round(pct(inf, 0.95), 1),
        "postprocess_ms_median": round(statistics.median(post), 1),
        "end_to_end_ms_median": round(statistics.median(wall), 1),
        "end_to_end_ms_p95": round(pct(wall, 0.95), 1),
        "fps": round(1000 / statistics.median(wall), 2),
        "rss_mb": round(proc.memory_info().rss / 2**20, 1),
        "rss_delta_mb": round((proc.memory_info().rss - rss0) / 2**20, 1),
        "cpu_percent_mean": round(statistics.mean(cpu), 1),
        "temp_start_c": temp0, "temp_end_c": soc_temp(), "throttled": throttled(),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", required=True, help="copied quantization/results/<name> folder")
    ap.add_argument("--runs", type=int, default=100)
    ap.add_argument("--warmup", type=int, default=10)
    ap.add_argument("--only", default="", help="comma list of variants to run, e.g. onnx_fp32,ncnn_fp16")
    ap.add_argument("--cooldown", type=int, default=30, help="seconds between variants so heat doesn't bias later runs")
    a = ap.parse_args()

    root = Path(a.results).expanduser()
    lap = json.loads((root / "results.json").read_text())
    images = sorted((root / "pi_images").glob("*"))
    only = {s for s in a.only.split(",") if s}
    out = []
    for rec in lap:
        if rec.get("status") != "ok" or (only and rec["variant"] not in only):
            continue
        w = root / "exports" / PureWindowsPath(rec["path"]).name  # results.json was written on Windows
        print(f"\n=== {rec['variant']} @ {rec['imgsz']} :: {w.name} ===")
        try:
            res = bench(str(w), rec["imgsz"], images, a.runs, a.warmup)
            res.update({"variant": rec["variant"], "imgsz": rec["imgsz"], "mAP50": rec.get("mAP50"),
                        "mAP50_95": rec.get("mAP50_95"), "size_mb": rec.get("size_mb"), "status": "ok"})
        except Exception as exc:
            res = {"variant": rec["variant"], "imgsz": rec["imgsz"], "status": f"failed: {exc}"}
        print(res)
        out.append(res)
        (root / "pi_results.json").write_text(json.dumps(out, indent=2))
        time.sleep(a.cooldown)

    lines = ["| variant | imgsz | mAP50 | infer ms (med/p95) | end-to-end ms (med/p95) | FPS | RSS MB | CPU % | temp °C | throttled |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r in out:
        if r["status"] != "ok":
            lines.append(f"| {r['variant']} | {r['imgsz']} | | | | | | | | {r['status'][:50]} |"); continue
        lines.append(f"| {r['variant']} | {r['imgsz']} | {r['mAP50']} | {r['inference_ms_median']}/{r['inference_ms_p95']} | "
                     f"{r['end_to_end_ms_median']}/{r['end_to_end_ms_p95']} | {r['fps']} | {r['rss_mb']} | {r['cpu_percent_mean']} | "
                     f"{r['temp_start_c']}→{r['temp_end_c']} | {r['throttled']} |")
    (root / "pi_comparison.md").write_text("\n".join(lines))
    print("\n" + "\n".join(lines))


if __name__ == "__main__":
    main()
