"""Figures for the FYP-2 report that are new in v3 (architecture, pipeline, sequence, state, charts).

    python3 report/figs/make_figs.py            # writes report/figs/*.svg, then renders PNGs with headless Chrome

Charts are drawn as plain SVG too (no matplotlib needed). Every number in a chart comes from a file in the repo:
docs/baseline.md, docs/probes_camera.md, models/*/comparison.md, models/*/pi_comparison.md. Projected values are
drawn hatched and labelled "projected".
"""

import math
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
FONT = "Noto Sans, Liberation Sans, Arial, sans-serif"

PAL = {
    "hw": ("#fff4e5", "#c77700"), "cpp": ("#e8f1fb", "#1f5fa8"), "py": ("#eaf6ea", "#2e7d32"),
    "ext": ("#f3f3f3", "#666666"), "ipc": ("#fdeef4", "#b0306a"), "out": ("#f3ecfb", "#6a3d9a"),
    "warn": ("#fff0f0", "#b00020"),
}


class Svg:
    def __init__(self, w, h):
        self.w, self.h, self.o = w, h, []
        self.o.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">')
        self.o.append('<defs><marker id="a" markerUnits="userSpaceOnUse" markerWidth="16" markerHeight="16" refX="14" refY="8" orient="auto">'
                      '<path d="M0,0 L16,8 L0,16 z" fill="#333"/></marker>'
                      '<marker id="ap" markerUnits="userSpaceOnUse" markerWidth="16" markerHeight="16" refX="14" refY="8" orient="auto">'
                      '<path d="M0,0 L16,8 L0,16 z" fill="#b0306a"/></marker>'
                      '<pattern id="hatch" width="10" height="10" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
                      '<rect width="10" height="10" fill="#ffffff"/><line x1="0" y1="0" x2="0" y2="10" stroke="#1f5fa8" stroke-width="5"/></pattern></defs>')
        self.o.append(f'<rect width="{w}" height="{h}" fill="#fff"/>')

    def t(self, x, y, s, size=20, w="normal", a="middle", fill="#111", it=False):
        s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        st = ' font-style="italic"' if it else ""
        self.o.append(f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" font-weight="{w}" text-anchor="{a}" fill="{fill}"{st}>{s}</text>')

    def box(self, x, y, w, h, title, lines=(), kind="py", size=20, rx=10, dash=None, title_size=None):
        f, s = PAL[kind]
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{f}" stroke="{s}" stroke-width="2.5"{d}/>')
        ts = title_size or size + 2
        n = 1 + len(lines)
        top = y + h / 2 - (n - 1) * (size + 6) / 2 + ts * 0.35
        self.t(x + w / 2, top, title, ts, "bold")
        for i, ln in enumerate(lines):
            self.t(x + w / 2, top + (i + 1) * (size + 6), ln, size, fill="#333")

    def group(self, x, y, w, h, label, kind="py"):
        f, s = PAL[kind]
        self.o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="16" fill="none" stroke="{s}" stroke-width="3" stroke-dasharray="12,7"/>')
        self.t(x + 18, y + 32, label, 22, "bold", "start", s)

    def ar(self, pts, color="#333", sw=2.5, dash=None, label=None, lx=None, ly=None, la="middle", pink=False):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        p = " ".join(f"{x},{y}" for x, y in pts)
        m = "ap" if pink else "a"
        self.o.append(f'<polyline points="{p}" fill="none" stroke="{color}" stroke-width="{sw}"{d} marker-end="url(#{m})"/>')
        if label:
            if lx is None:
                (x1, y1), (x2, y2) = pts[0], pts[1]
                lx, ly = (x1 + x2) / 2, (y1 + y2) / 2 - 8
            self.t(lx, ly, label, 17, "normal", la, "#444")

    def ln(self, x1, y1, x2, y2, color="#333", sw=2, dash=None):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.o.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{sw}"{d}/>')

    def rect(self, x, y, w, h, fill, stroke="none", sw=0):
        self.o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')

    def save(self, name):
        self.o.append("</svg>")
        p = HERE / f"{name}.svg"
        p.write_text("\n".join(self.o))
        png = HERE / f"{name}.png"
        subprocess.run(["google-chrome", "--headless", "--disable-gpu", "--hide-scrollbars",
                        f"--window-size={self.w},{self.h}", f"--screenshot={png}", str(p)],
                       check=True, capture_output=True)
        print(png)


# ------------------------------------------------------------------------------------------------ architecture
def architecture():
    s = Svg(2000, 1250)
    s.t(1000, 50, "SightWise v3 runtime architecture (Raspberry Pi 4)", 34, "bold")
    # hardware column
    s.group(30, 90, 400, 1120, "HARDWARE", "hw")
    hw = [("2 x VL53L0X", "left / right, head height", 145), ("HC-SR04", "7° down: head-height guard", 290),
          ("Headphones", "3.5 mm jack, stereo", 450), ("Camera Module 3", "720p stream + 12 MP still", 720),
          ("SPH0645 mic", "I2S", 900), ("NEO-M8N GPS", "UART", 1070)]
    ys = {}
    for a, b, y in hw:
        s.box(60, y, 340, 120, a, [b], "hw", 18)
        ys[a] = y + 60
    # sw-reflex
    s.group(500, 90, 620, 520, "sw-reflex  (C++, CPU core 3, highest priority)", "cpp")
    s.box(530, 150, 270, 110, "Sensor threads", ["ToF x2 @30 Hz", "sonar @15 Hz"], "cpp", 18)
    s.box(830, 150, 260, 110, "Filters", ["median of 3,", "2 readings in a row"], "cpp", 18)
    s.box(530, 300, 270, 110, "Side guard", ["ToF < 0.5 m -> beep", "5 s cooldown"], "cpp", 18)
    s.box(830, 300, 260, 110, "Front guard", ["sonar < 1.5 m -> beep", "3 s cooldown"], "cpp", 18)
    s.box(530, 450, 560, 120, "Alert arbiter + audio", ["P0 beep > P1 hazard > P2 info; stale drop", "ALSA device kept open (no 138 ms aplay start)"], "cpp", 18)
    s.ar([(665, 260), (665, 300)]); s.ar([(960, 260), (960, 300)])
    s.ar([(800, 205), (830, 205)])
    s.ar([(665, 410), (665, 450)]); s.ar([(960, 410), (960, 450)])
    # sw-main
    s.group(500, 660, 1460, 550, "sw-main  (Python, CPU cores 0-2)", "py")
    s.box(530, 720, 300, 120, "Camera thread", ["picamera2 720p,", "newest frame only"], "py", 18)
    s.box(860, 720, 520, 120, "Perception thread", ["YOLO11n NCNN -> class map -> tracker", "-> ground-plane distance -> hazard score"], "py", 18)
    s.box(1410, 720, 520, 120, "World model", ["confirmed tracks: class, side,", "distance, closing speed"], "py", 18)
    s.box(530, 900, 300, 120, "Voice thread", ["Vosk STT (offline)", "-> command router"], "py", 18)
    s.box(860, 900, 520, 120, "On-request tasks (worker)", ["scan / what's in front, OCR (Tesseract),", "currency (YOLO cls) on 12 MP still"], "py", 18)
    s.box(1410, 900, 520, 120, "Navigation thread", ["GPS + offline OSM graph (NetworkX)", "turn-by-turn, never blocks alerts"], "py", 18)
    s.box(860, 1070, 520, 110, "Alert sink + phrase catalog", ["phrase IDs -> pre-rendered clips (Piper)", "free text -> Piper (on device)"], "py", 18)
    s.ar([(830, 780), (860, 780)]); s.ar([(1380, 780), (1410, 780)])
    s.ar([(830, 960), (860, 960)])
    s.ar([(1120, 840), (1120, 900)], label="answers from tracks", lx=1240, ly=876)
    s.ar([(860, 815), (845, 815), (845, 1125), (860, 1125)])
    s.t(800, 1060, "hazard", 16, fill="#444"); s.t(800, 1080, "events", 16, fill="#444")
    s.ar([(1120, 1020), (1120, 1070)])
    s.ar([(1670, 1020), (1670, 1125), (1380, 1125)])
    # IPC
    s.box(1200, 300, 360, 130, "ZeroMQ (ipc://)", ["PUSH alerts {priority, clip, ttl}", "PUB range + beep events"], "ipc", 18)
    s.ar([(1380, 1070), (1380, 430)], color="#b0306a", pink=True, label="P1/P2 alerts", lx=1395, ly=640, la="start")
    s.ar([(1200, 500), (1090, 510)], color="#b0306a", pink=True)
    s.ar([(1090, 205), (1450, 205), (1450, 300)], color="#b0306a", pink=True, label="range / beep events", lx=1270, ly=195)
    s.ar([(1560, 365), (1700, 365), (1700, 720)], color="#b0306a", pink=True, label="range readings", lx=1715, ly=560, la="start")
    # hardware links (straight where the rows line up)
    s.ar([(400, 205), (530, 205)], label="I2C, GPIO", lx=465, ly=195)
    s.ar([(400, 350), (470, 350), (470, 235), (530, 235)])
    s.ar([(530, 510), (400, 510)], label="audio", lx=465, ly=500)
    s.ar([(400, 780), (530, 780)], label="CSI", lx=465, ly=770)
    s.ar([(400, 960), (530, 960)], label="I2S", lx=465, ly=950)
    s.ar([(400, 1130), (460, 1130), (460, 1195), (1660, 1195), (1660, 1020)], label="UART (GPS fixes)", lx=1000, ly=1188)
    s.save("architecture_v3")


# ------------------------------------------------------------------------------------------------ box and line
def box_and_line():
    s = Svg(1800, 760)
    s.t(900, 48, "SightWise v3: box-and-line overview", 32, "bold")
    s.box(60, 120, 330, 230, "Glasses", ["camera, HC-SR04,", "2 x VL53L0X"], "hw", 22)
    s.box(60, 420, 330, 230, "Neck box", ["Pi 4, 2S battery, BMS,", "buck 5.1 V, mic, GPS, fan"], "hw", 22)
    s.box(560, 120, 380, 230, "Reflex layer (C++)", ["range sensors, beeps,", "arbiter, audio owner"], "cpp", 22)
    s.box(560, 420, 380, 230, "Perception + voice (Python)", ["detector, tracker, hazards,", "commands, OCR, currency, GPS"], "py", 22)
    s.box(1120, 270, 300, 230, "User", ["headphones (alerts,", "answers), voice"], "out", 22)
    s.box(1500, 270, 250, 230, "Offline data", ["models, OSM graph,", "voice clips"], "ext", 22)
    s.ar([(390, 235), (560, 235)], label="I2C / GPIO")
    s.ar([(390, 535), (560, 535)], label="CSI, I2S, UART")
    s.ar([(750, 420), (750, 350)], color="#b0306a", pink=True, label="alerts (ZeroMQ)", lx=860, ly=392)
    s.ar([(940, 235), (1120, 330)], label="beeps + speech")
    s.ar([(1120, 440), (940, 535)], label="voice commands")
    s.ar([(1500, 385), (1420, 385)])
    s.ar([(1550, 500), (1550, 600), (940, 600)], label="loaded at start", lx=1250, ly=590)
    s.save("box_and_line_v3")


# ------------------------------------------------------------------------------------------------ perception pipeline
def pipeline():
    s = Svg(2000, 520)
    s.t(1000, 46, "Proactive perception pipeline (per camera frame)", 32, "bold")
    steps = [("Newest frame", ["1280x720,", "5 ms capture"]), ("YOLO11n NCNN", ["indoor 416 px /", "outdoor 512 px"]),
             ("Class map", ["merge duplicates,", "role + harm weight"]), ("Tracker", ["Kalman + IoU,", "stable IDs"]),
             ("World model", ["distance, side,", "closing speed"]), ("Hazard score", ["S in 0..1,", "hysteresis"]),
             ("De-dup", ["8 s per object,", "phrase ID"]), ("Arbiter", ["P1 clip,", "interrupts P2"])]
    w, g = 215, 26
    x0 = (2000 - (len(steps) * w + (len(steps) - 1) * g)) / 2
    for i, (a, b) in enumerate(steps):
        x = x0 + i * (w + g)
        kind = "cpp" if a == "Arbiter" else "py"
        s.box(x, 120, w, 170, a, b, kind, 18)
        if i:
            s.ar([(x - g, 205), (x, 205)])
    s.t(1000, 360, "Distance (no box-size guessing): ground plane d = h / tan(θ + α), α = atan((y_bottom − c_y) / f);", 22, "normal")
    s.t(1000, 395, "h = 1.60 m, θ = 13°, f = (H/2) / tan(VFOV/2). Fallback when the box touches the image bottom: d = f · H_real / h_box.", 22, "normal")
    s.t(1000, 450, "S = (0.5 + 0.5 w) × max(proximity, urgency) × direction;  urgency from time to contact τ = d / v;  alert at S ≥ 0.6.", 22, "normal", fill="#2e7d32")
    s.save("perception_pipeline")


# ------------------------------------------------------------------------------------------------ sequence (proactive alert)
def sequence():
    s = Svg(1600, 1250)
    S = 22
    s.t(800, 44, "Sequence: proactive alerts (camera hazard and range beeps)", 30, "bold")
    lanes = ["Camera", "Perception", "Hazard scorer", "Alert sink", "sw-reflex arbiter", "ToF / sonar", "Headphones"]
    xs = [110 + i * 230 for i in range(len(lanes))]
    for x, name in zip(xs, lanes):
        kind = "cpp" if name == "sw-reflex arbiter" else ("hw" if name in ("Camera", "ToF / sonar", "Headphones") else "py")
        s.box(x - 105, 76, 210, 64, name, [], kind, 21, title_size=22)
        s.ln(x, 140, x, 1180, "#999", 2, "8,6")

    def msg(i, j, y, label, pink=False, dash=None):
        s.ar([(xs[i], y), (xs[j] + (-6 if j > i else 6), y)], color="#b0306a" if pink else "#333", pink=pink, dash=dash)
        s.t((xs[i] + xs[j]) / 2, y - 12, label, S, fill="#222")

    def selfmsg(i, y, label, colour="#2e7d32"):
        s.o.append(f'<polyline points="{xs[i]},{y} {xs[i]+40},{y} {xs[i]+40},{y+26} {xs[i]+6},{y+26}" fill="none" stroke="#333" stroke-width="2.5" marker-end="url(#a)"/>')
        s.t(xs[i] + 50, y + 20, label, S, a="start", fill=colour)

    y = 200
    msg(0, 1, y, "newest 720p frame"); y += 50
    selfmsg(1, y, "detect (181 ms), class map, track"); y += 90
    msg(1, 2, y, "confirmed tracks"); y += 50
    selfmsg(2, y, "distance, side, closing speed, score S"); y += 90
    msg(2, 3, y, "event: person ahead, 1.8 m (S >= 0.6)"); y += 75
    msg(3, 4, y, "P1 alert: clip person_ahead_close, ttl 1.5 s", pink=True); y += 50
    selfmsg(4, y, "drop if stale; interrupt a P2 phrase", "#1f5fa8"); y += 90
    msg(4, 6, y, "play cached clip (device already open)"); y += 70
    s.rect(30, y, 1540, 3, "#ddd"); y += 40
    s.t(40, y, "In parallel, inside sw-reflex (no Python involved):", 22, "bold", "start", "#1f5fa8"); y += 70
    msg(5, 4, y, "left ToF: 2 medians < 0.5 m"); y += 60
    msg(4, 6, y, "P0 beep, left ear (pre-empts speech)"); y += 70
    msg(5, 4, y, "front sonar: 2 medians < 1.5 m"); y += 60
    msg(4, 6, y, "P0 four fast high tones, both ears"); y += 70
    msg(4, 3, y, "beep / range events (PUB)", pink=True, dash="8,6"); y += 60
    s.t(800, y + 20, "Targets (p95): side beep < 100 ms, front beep < 200 ms, camera hazard to start of phrase < 500 ms", 22, "bold", fill="#b00020")
    s.save("sequence_proactive")


# ------------------------------------------------------------------------------------------------ state diagram (front guard)
def front_state():
    s = Svg(1500, 770)
    s.o.append('<g transform="translate(0,-80)">')
    def st(x, y, name, sub, kind="cpp", w=360):
        s.box(x, y, w, 120, name, [sub], kind, 25, rx=55, title_size=28)
    def lab(x, y, t, a="start"):
        s.t(x, y, t, 25, a=a, fill="#222", it=True)
    st(70, 330, "CLEAR", "median >= 1.5 m / no echo", w=380)
    st(570, 110, "CONFIRMING", "1 close median")
    st(1060, 330, "BEEP", "4 tones, both ears", "warn")
    st(570, 560, "COOLDOWN", "3 s, no beep", "ext")
    s.o.append('<circle cx="35" cy="390" r="16" fill="#333"/>')
    s.ar([(51, 390), (70, 390)])
    s.ar([(330, 330), (570, 175)]); lab(300, 225, "median < 1.5 m", "end")
    s.ar([(600, 230), (380, 330)]); lab(500, 315, "next median >= 1.5 m")
    s.ar([(930, 175), (1150, 330)]); lab(1070, 215, "2nd close median")
    s.ar([(1200, 450), (930, 600)]); lab(1105, 560, "beep played")
    s.ar([(850, 560), (1090, 450)]); lab(800, 470, "still < 1.5 m after 3 s")
    s.ar([(570, 620), (220, 620), (220, 450)]); lab(395, 655, "obstacle gone", "middle")
    s.t(750, 780, "Median of the last 3 readings; 4 m or more, or no echo within 30 ms, counts as far away.", 24, it=True, fill="#333")
    s.t(750, 820, "The floor is never closer than 1.6 m (straight down), so the floor alone can never cause a beep.", 24, it=True, fill="#b00020")
    s.o.append("</g>")
    s.save("state_front_guard")


# ------------------------------------------------------------------------------------------------ activity (proactive detection)
def activity():
    s = Svg(1100, 1320)
    s.t(550, 46, "Activity: proactive hazard detection (every frame)", 32, "bold")
    s.o.append('<circle cx="550" cy="100" r="16" fill="#333"/>')
    items = ["Grab newest 720p frame", "Run detector (indoor or outdoor)",
             "Map classes (role, harm weight)", "Update tracker; keep confirmed",
             "Distance, side, closing speed", "Compute hazard score S"]
    y = 140
    for txt in items:
        s.ar([(550, y - 22 if y == 140 else y - 34), (550, y)])
        s.box(230, y, 640, 86, txt, [], "py", 24, title_size=27)
        y += 120
    s.ar([(550, y - 34), (550, y)])
    dy = y + 65
    s.o.append(f'<polygon points="550,{y} 760,{dy} 550,{dy+65} 340,{dy}" fill="#fff" stroke="#333" stroke-width="2.5"/>')
    s.t(550, dy + 9, "S >= 0.6 and armed?", 26, "bold")
    s.ar([(340, dy), (110, dy), (110, 183), (230, 183)])
    s.t(130, dy - 12, "no", 26, a="start", it=True)
    y = dy + 65
    s.ar([(550, y), (550, y + 45)]); s.t(570, y + 32, "yes", 26, a="start", it=True)
    y += 45
    dy2 = y + 65
    s.o.append(f'<polygon points="550,{y} 790,{dy2} 550,{dy2+65} 310,{dy2}" fill="#fff" stroke="#333" stroke-width="2.5"/>')
    s.t(550, dy2 + 9, "said in the last 8 s?", 26, "bold")
    s.ar([(310, dy2), (110, dy2), (110, 183)])
    s.t(130, dy2 - 12, "yes", 26, a="start", it=True)
    y = dy2 + 65
    s.ar([(550, y), (550, y + 45)]); s.t(570, y + 32, "no", 26, a="start", it=True)
    s.box(230, y + 45, 640, 86, "Send P1 alert (phrase ID) to arbiter", [], "cpp", 24, title_size=27)
    s.ar([(870, y + 88), (1000, y + 88), (1000, 183), (870, 183)])
    s.t(1012, 640, "next", 26, a="start", it=True)
    s.t(1012, 672, "frame", 26, a="start", it=True)
    s.save("activity_proactive")


# ------------------------------------------------------------------------------------------------ charts
def bar_chart(name, title, groups, series, unit, w=1600, h=760, note=None, maxv=None):
    """groups: list of labels; series: list of (label, colour, values, hatched_flags)."""
    s = Svg(w, h)
    s.t(w / 2, 46, title, 32, "bold")
    left, right, top, bottom = 140, 60, 110, 180
    pw, ph = w - left - right, h - top - bottom
    vmax = maxv or max(v for _, _, vals, _ in series for v in vals if v is not None) * 1.15
    # axis + grid
    step = 10 ** math.floor(math.log10(vmax / 5))
    for m in (1, 2, 5, 10):
        if vmax / (step * m) <= 8:
            step *= m
            break
    v = 0
    while v <= vmax:
        y = top + ph - v / vmax * ph
        s.ln(left, y, left + pw, y, "#e3e3e3", 1.5)
        s.t(left - 12, y + 8, f"{v:g}", 24, a="end", fill="#555")
        v += step
    s.ln(left, top, left, top + ph, "#333", 2)
    s.ln(left, top + ph, left + pw, top + ph, "#333", 2)
    s.o.append(f'<text x="40" y="{top + ph/2}" transform="rotate(-90 40 {top + ph/2})" font-family="{FONT}" font-size="26" text-anchor="middle" fill="#333">{unit}</text>')
    gw = pw / len(groups)
    bw = gw * 0.75 / len(series)
    for gi, g in enumerate(groups):
        gx = left + gi * gw + gw * 0.125
        for si, (lab, col, vals, hatch) in enumerate(series):
            val = vals[gi]
            if val is None:
                continue
            bh = val / vmax * ph
            x = gx + si * bw
            fill = "url(#hatch)" if hatch[gi] else col
            s.o.append(f'<rect x="{x:.1f}" y="{top + ph - bh:.1f}" width="{bw - 6:.1f}" height="{bh:.1f}" fill="{fill}" stroke="{col}" stroke-width="2"/>')
            s.t(x + (bw - 6) / 2, top + ph - bh - 8, f"{val:g}", 24, "bold", fill="#222")
        s.t(left + gi * gw + gw / 2, top + ph + 38, g, 26, fill="#222")
    lx = left
    for lab, col, _, _ in series:
        s.rect(lx, h - 82, 30, 24, col)
        s.t(lx + 40, h - 62, lab, 24, a="start")
        lx += 70 + 13.2 * len(lab)
    if any(any(hh) for _, _, _, hh in series):
        s.o.append(f'<rect x="{lx}" y="{h-82}" width="30" height="24" fill="url(#hatch)" stroke="#1f5fa8" stroke-width="2"/>')
        s.t(lx + 40, h - 62, "projected", 24, a="start")
    if note:
        s.t(w / 2, h - 16, note, 21, it=True, fill="#555")
    s.save(name)


def charts():
    # measured on the Pi 4 (docs/baseline.md 2026-11-30, docs/probes_camera.md 2026-11-30)
    bar_chart("chart_latency_stages", "Per-frame latency on the Raspberry Pi 4, indoor model (p50, ms)",
              ["capture_array", "RGB→BGR copy", "detection", "whole frame"],
              [("v2: 12 MP frames (mode A)", "#c77700", [72.5, 49.9, 194.7, 317.1], [0, 0, 0, 0]),
               ("v3: 720p stream (mode B)", "#1f5fa8", [5.4, 0.0, 181.4, 186.8], [0, 0, 0, 0])],
              "milliseconds",
              note="One probe, same model (NCNN FP16, 416 px) in both modes: docs/probes_camera.md. Whole frame = sum of the three stages.")
    bar_chart("chart_alert_paths", "Alert latency: measured audio start and projected end-to-end paths (ms)",
              ["audio start", "side beep", "front beep", "hazard phrase (indoor)", "hazard phrase (outdoor)"],
              [("v2: aplay per alert (measured)", "#c77700", [138.0, None, None, None, None], [0, 0, 0, 0, 0]),
               ("v3: ALSA kept open, C++ reflex", "#1f5fa8", [10.0, 77.0, 143.0, 388.0, 538.0], [1, 1, 1, 1, 1])],
              "milliseconds", maxv=650, w=1700,
              note="Targets: side < 100, front < 200, hazard phrase < 500 ms. v3 bars are budgets from measured stage times (latency-budget table).")
    # quantization (models/*/comparison.md: laptop accuracy; models/*/pi_comparison.md: Pi latency)
    bar_chart("chart_quant_map", "Accuracy after export / quantization (mAP50 on a 500-image validation subset)",
              ["indoor 416 px", "indoor 640 px", "outdoor 512 px"],
              [("ONNX FP32", "#666666", [0.5995, 0.6197, 0.7470], [0, 0, 0]),
               ("NCNN FP16", "#2e7d32", [0.5997, 0.6179, 0.7469], [0, 0, 0]),
               ("ONNX INT8", "#b00020", [0.3808, 0.3896, 0.7358], [0, 0, 0])],
              "mAP50", maxv=0.9,
              note="Indoor INT8 lost 0.22 mAP50 and the 'stool' class almost entirely (−0.995 AP50); outdoor INT8 lost only 0.011.")
    bar_chart("chart_quant_pi", "Inference time on the Raspberry Pi 4 by model format (median ms)",
              ["indoor 416 px", "indoor 640 px", "outdoor 512 px"],
              [("ONNX FP32", "#666666", [194.7, 443.4, 323.5], [0, 0, 0]),
               ("NCNN FP32", "#1f5fa8", [157.1, 372.4, 238.5], [0, 0, 0]),
               ("NCNN FP16", "#2e7d32", [157.4, 369.5, 243.1], [0, 0, 0])],
              "milliseconds",
              note="Source: models/indoor/pi_comparison.md, models/outdoor/pi_comparison.md. FP16 gives no speed-up on the Cortex-A72.")


if __name__ == "__main__":
    architecture()
    box_and_line()
    pipeline()
    sequence()
    front_state()
    activity()
    charts()
