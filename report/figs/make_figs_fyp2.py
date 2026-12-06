"""FYP-2 redraws of the design diagrams that were carried over from FYP-1 (use case, DFDs, on-request activity,
sequence and state diagrams, domain model), drawn for the v3 system with fonts large enough to read in print.

    python3 report/figs/make_figs_fyp2.py           # writes report/figs/*_v3.svg + .png (headless Chrome)

Rule of thumb for print: a figure W px wide shown at the full text width (~453 pt) prints a font of f px at
f * 453 / W pt. Every drawing here keeps that at 8 pt or more.
"""

from make_figs import Svg, PAL

F = 26  # base font (px)


# ------------------------------------------------------------------------------------------------ helpers
def lines_t(s, x, y, lines, size=F, w="normal", a="middle", fill="#111", it=False):
    """Several centred text lines whose block is vertically centred on y."""
    n = len(lines)
    top = y - (n - 1) * (size + 6) / 2 + size * 0.35
    for i, ln in enumerate(lines):
        s.t(x, top + i * (size + 6), ln, size, w, a, fill, it)


def node(s, x, y, w, h, lines, kind="py", size=F, bold_first=False, rx=14, dash=None):
    f, st = PAL[kind]
    d = f' stroke-dasharray="{dash}"' if dash else ""
    s.o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{f}" stroke="{st}" stroke-width="2.5"{d}/>')
    n = len(lines)
    top = y + h / 2 - (n - 1) * (size + 6) / 2 + size * 0.35
    for i, ln in enumerate(lines):
        s.t(x + w / 2, top + i * (size + 6), ln, size, "bold" if (bold_first and i == 0) else "normal", fill="#111")


def ellipse(s, cx, cy, rx, ry, lines, size=F):
    s.o.append(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="#eef4fb" stroke="#1f5fa8" stroke-width="2.5"/>')
    lines_t(s, cx, cy, lines, size)


def actor(s, x, y, label_lines, size=F):
    """Stick figure with its head centre at (x, y)."""
    o = s.o
    o.append(f'<circle cx="{x}" cy="{y}" r="20" fill="#fff" stroke="#333" stroke-width="3"/>')
    o.append(f'<line x1="{x}" y1="{y+20}" x2="{x}" y2="{y+85}" stroke="#333" stroke-width="3"/>')
    o.append(f'<line x1="{x-35}" y1="{y+45}" x2="{x+35}" y2="{y+45}" stroke="#333" stroke-width="3"/>')
    o.append(f'<line x1="{x}" y1="{y+85}" x2="{x-30}" y2="{y+130}" stroke="#333" stroke-width="3"/>')
    o.append(f'<line x1="{x}" y1="{y+85}" x2="{x+30}" y2="{y+130}" stroke="#333" stroke-width="3"/>')
    for i, ln in enumerate(label_lines):
        s.t(x, y + 165 + i * (size + 4), ln, size, "bold")


def store(s, x, y, w, h, sid, name, size=F):
    """DFD data store: open-ended box with an ID cell (Gane-Sarson)."""
    o = s.o
    o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#f3ecfb" stroke="none"/>')
    o.append(f'<polyline points="{x+w},{y} {x},{y} {x},{y+h} {x+w},{y+h}" fill="none" stroke="#6a3d9a" stroke-width="2.5"/>')
    o.append(f'<line x1="{x+62}" y1="{y}" x2="{x+62}" y2="{y+h}" stroke="#6a3d9a" stroke-width="2.5"/>')
    s.t(x + 31, y + h / 2 + size * 0.35, sid, size, "bold", fill="#6a3d9a")
    s.t(x + 62 + (w - 62) / 2, y + h / 2 + size * 0.35, name, size)


def entity(s, x, y, w, h, lines, size=F):
    s.o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#fff" stroke="#333" stroke-width="3"/>')
    lines_t(s, x + w / 2, y + h / 2, lines, size, "bold")


def proc(s, x, y, w, h, pid, lines, size=F, kind="py"):
    """DFD process: rounded box with its number in a header strip."""
    f, st = PAL[kind]
    s.o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="16" fill="{f}" stroke="{st}" stroke-width="2.5"/>')
    s.o.append(f'<line x1="{x}" y1="{y+38}" x2="{x+w}" y2="{y+38}" stroke="{st}" stroke-width="2"/>')
    s.t(x + w / 2, y + 28, pid, size - 2, "bold", fill=st)
    lines_t(s, x + w / 2, y + 38 + (h - 38) / 2, lines, size)


def arrow(s, pts, label=None, lx=None, ly=None, la="middle", size=22, dash=None, color="#333", pink=False):
    s.ar(pts, color=color, dash=dash, pink=pink)
    if label:
        if lx is None:
            (x1, y1), (x2, y2) = pts[0], pts[1]
            lx, ly = (x1 + x2) / 2, (y1 + y2) / 2 - 10
        for i, ln in enumerate(label if isinstance(label, (list, tuple)) else [label]):
            s.t(lx, ly + i * (size + 4), ln, size, "normal", la, "#333", it=True)


def line(s, pts, dash=None, color="#333", sw=2.5):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    p = " ".join(f"{x},{y}" for x, y in pts)
    s.o.append(f'<polyline points="{p}" fill="none" stroke="{color}" stroke-width="{sw}"{d}/>')


def diamond(s, cx, cy, w, h, lines, size=F - 2):
    s.o.append(f'<polygon points="{cx},{cy-h/2} {cx+w/2},{cy} {cx},{cy+h/2} {cx-w/2},{cy}" fill="#fff" stroke="#333" stroke-width="2.5"/>')
    lines_t(s, cx, cy, lines, size)


def start(s, cx, cy):
    s.o.append(f'<circle cx="{cx}" cy="{cy}" r="16" fill="#333"/>')


def end(s, cx, cy):
    s.o.append(f'<circle cx="{cx}" cy="{cy}" r="18" fill="#fff" stroke="#333" stroke-width="3"/>')
    s.o.append(f'<circle cx="{cx}" cy="{cy}" r="10" fill="#333"/>')


# ------------------------------------------------------------------------------------------------ use case
def usecase():
    s = Svg(1500, 1300)
    s.o.append('<rect x="350" y="30" width="840" height="1250" rx="12" fill="#fafcff" stroke="#333" stroke-width="3"/>')
    s.t(770, 70, "Sight Wise (FYP-2 demonstration build)", 28, "bold")
    ucs = [("Receive range beep", 150), ("Receive hazard announcement", 250),
           ("Switch indoor / outdoor mode", 370), ("Ask what is in front", 460), ("Read printed text", 550),
           ("Identify currency note", 640), ("End conversation (goodbye)", 730), ("Stop navigation", 820),
           ("Ask where am I", 910), ("Navigate to a destination", 1000)]
    cx, R = 610, 220
    for name, y in ucs:
        ellipse(s, cx, y, R, 38, [name])
    # primary actor and associations
    ax, ay = 150, 520
    actor(s, ax, ay, ["Visually", "impaired user"])
    for _, y in ucs:
        line(s, [(ax + 40, ay + 50), (cx - R, y)], sw=2)
    # secondary actors
    actor(s, 1350, 110, ["Obstacle or", "hazard"])
    line(s, [(1310, 160), (cx + R, 150)], sw=2)
    line(s, [(1310, 165), (cx + R - 7, 262)], sw=2)
    # include: every voice use case includes Issue voice command
    vx, vy = 1030, 560
    ellipse(s, vx, vy, 150, 38, ["Issue voice command"])
    for _, y in ucs[2:]:
        arrow(s, [(cx + R, y), (vx - 146, vy + (y - vy) * 0.045)], dash="9,6")
    s.t(vx, 505, "«include»", 22, it=True, fill="#444")
    # navigation: include GPS, extend re-route
    gx, gy = 1030, 980
    ellipse(s, gx, gy, 150, 38, ["Get GPS location"])
    arrow(s, [(cx + R, 1000), (gx - 150, gy + 6)], dash="9,6")
    arrow(s, [(cx + R - 4, 920), (gx - 145, gy - 12)], dash="9,6")
    s.t(gx, 1045, "«include»", 22, it=True, fill="#444")
    rx_, ry_ = 1030, 1160
    ellipse(s, rx_, ry_, 150, 38, ["Re-route on deviation"])
    arrow(s, [(rx_ - 130, ry_ - 20), (cx + 110, 1037)], dash="9,6")
    s.t(760, 1100, "«extend»", 22, it=True, a="end", fill="#444")
    s.t(760, 1126, "(off route > 40 m)", 22, it=True, a="end", fill="#444")
    actor(s, 1350, 880, ["GPS", "satellites"])
    line(s, [(gx + 150, gy), (1310, 935)], sw=2)
    s.t(770, 1250, "Location sharing (FYP-1, optional) is disabled in this build and not shown.", 22, it=True, fill="#555")
    s.save("usecase_v3")


# ------------------------------------------------------------------------------------------------ DFD level 0
def dfd0():
    s = Svg(1400, 820)
    proc(s, 520, 300, 360, 200, "0", ["Sight Wise", "(on-device)"], 30)
    entity(s, 60, 80, 300, 110, ["User", "(microphone)"])
    entity(s, 60, 600, 300, 110, ["User", "(headphones)"])
    entity(s, 1040, 60, 300, 110, ["Surroundings", "(obstacles, text, notes)"], 24)
    entity(s, 1040, 620, 300, 110, ["GPS satellites"])
    arrow(s, [(360, 135), (520, 340)], "voice commands", lx=430, ly=215, la="start")
    arrow(s, [(520, 460), (360, 650)], ["beeps, hazard phrases,", "spoken answers"], lx=300, ly=520, la="start")
    arrow(s, [(1040, 120), (880, 330)], ["camera images,", "ultrasonic / ToF echoes"], lx=980, ly=225, la="start")
    arrow(s, [(1040, 675), (880, 470)], "GPS signal", lx=985, ly=585, la="start")
    s.t(700, 790, "No camera image, audio or location leaves the device.", 24, it=True, fill="#555")
    s.save("dfd0_v3")


# ------------------------------------------------------------------------------------------------ DFD level 1
def dfd1():
    s = Svg(1700, 1340)
    S = 23
    # external entities
    entity(s, 60, 40, 300, 90, ["User (microphone)"], S)
    entity(s, 560, 40, 300, 90, ["Camera Module 3"], S)
    entity(s, 1340, 40, 320, 90, ["Range sensors", "(2 x ToF, ultrasonic)"], S)
    entity(s, 1000, 660, 240, 80, ["GPS receiver"], S)
    entity(s, 600, 1250, 400, 80, ["User (headphones)"], S)
    # processes
    proc(s, 60, 230, 300, 130, "P1", ["Voice command", "processing"], S)
    proc(s, 560, 230, 300, 130, "P2", ["Perception", "(detect, track, score)"], S)
    proc(s, 1340, 230, 320, 130, "P3", ["Range guard", "(sw-reflex)"], S, kind="cpp")
    proc(s, 60, 610, 250, 130, "P4", ["Read text", "(OCR)"], S)
    proc(s, 360, 610, 250, 130, "P5", ["Identify", "currency"], S)
    proc(s, 1340, 610, 320, 130, "P6", ["Navigation"], S)
    proc(s, 600, 960, 400, 140, "P7", ["Alert arbiter", "and audio (sw-reflex)"], S, kind="cpp")
    # data stores
    store(s, 960, 245, 300, 56, "D1", "Detection models", S)
    store(s, 560, 440, 300, 56, "D2", "World model (tracks)", S)
    store(s, 360, 830, 250, 56, "D3", "Currency model", S)
    store(s, 1340, 830, 320, 56, "D4", "Road graph + places", S)
    store(s, 60, 1160, 330, 56, "D5", "Pre-rendered clips", S)
    # flows
    arrow(s, [(210, 130), (210, 230)], "voice", lx=222, ly=190, la="start", size=S - 1)
    arrow(s, [(710, 130), (710, 230)], "720p frames", lx=722, ly=190, la="start", size=S - 1)
    arrow(s, [(1500, 130), (1500, 230)], "distances", lx=1512, ly=190, la="start", size=S - 1)
    arrow(s, [(960, 280), (860, 280)])
    arrow(s, [(360, 280), (560, 280)], "mode", lx=460, ly=268, size=S - 1)
    arrow(s, [(710, 360), (710, 440)], "tracks", lx=722, ly=410, la="start", size=S - 1)
    arrow(s, [(560, 470), (420, 470), (420, 330), (360, 330)])
    s.t(570, 530, "objects for", S - 1, it=True, a="start", fill="#333")
    s.t(570, 556, "\"what is in front\"", S - 1, it=True, a="start", fill="#333")
    # stills from the camera to P4 / P5
    line(s, [(560, 100), (520, 100), (520, 560)])
    arrow(s, [(520, 560), (520, 610)])
    arrow(s, [(520, 560), (185, 560), (185, 610)])
    s.t(530, 598, "12 MP still", S - 1, it=True, a="start", fill="#333")
    # commands from P1
    arrow(s, [(110, 360), (110, 610)], ["read", "command"], lx=120, ly=470, la="start", size=S - 1)
    arrow(s, [(300, 360), (300, 520), (440, 520), (440, 610)], ["currency", "command"], lx=310, ly=420, la="start", size=S - 1)
    line(s, [(250, 360), (250, 395), (940, 395), (940, 580)])
    arrow(s, [(940, 580), (1440, 580), (1440, 610)])
    s.t(950, 568, "destination, \"stop navigation\"", S - 1, it=True, a="start", fill="#333")
    arrow(s, [(1240, 700), (1340, 700)], "GPS fixes", lx=1245, ly=688, la="start", size=S - 1)
    arrow(s, [(485, 830), (485, 740)])
    arrow(s, [(1500, 830), (1500, 740)])
    # to the arbiter
    arrow(s, [(860, 330), (900, 330), (900, 960)], ["P1 hazard", "alerts"], lx=910, ly=820, la="start", size=S - 1, pink=True, color="#b0306a")
    arrow(s, [(1660, 300), (1690, 300), (1690, 1030), (1000, 1030)], ["P0 beeps", "(never wait", "for Python)"], lx=1540, ly=1080, la="start", size=S - 1, pink=True, color="#b0306a")
    arrow(s, [(1390, 740), (1390, 990), (1000, 990)], ["P2 turn", "instructions"], lx=1250, ly=930, la="start", size=S - 1, pink=True, color="#b0306a")
    arrow(s, [(485, 886), (485, 990), (600, 990)], ["P2", "answers"], lx=495, ly=940, la="start", size=S - 1, pink=True, color="#b0306a")
    arrow(s, [(185, 740), (185, 1030), (600, 1030)], ["P2 text", "(Piper)"], lx=195, ly=850, la="start", size=S - 1, pink=True, color="#b0306a")
    arrow(s, [(60, 330), (30, 330), (30, 1070), (600, 1070)], "P2 replies", lx=40, ly=1095, la="start", size=S - 1, pink=True, color="#b0306a")
    arrow(s, [(390, 1188), (700, 1188), (700, 1100)])
    arrow(s, [(800, 1100), (800, 1250)], "beeps + speech", lx=812, ly=1190, la="start", size=S - 1)
    s.save("dfd1_v3")


# ------------------------------------------------------------------------------------------------ DFD level 2 (navigation)
def dfd2():
    s = Svg(1500, 1150)
    S = 24
    entity(s, 60, 40, 300, 90, ["GPS receiver"], S)
    entity(s, 1100, 40, 340, 90, ["P1 Voice command", "processing"], S)
    proc(s, 60, 230, 300, 130, "P6.1", ["Read GPS fix", "(NMEA)"], S)
    proc(s, 1100, 230, 340, 130, "P6.2", ["Find destination", "(place search)"], S)
    proc(s, 580, 420, 340, 130, "P6.3", ["Plan route", "(shortest path)"], S)
    proc(s, 580, 760, 340, 140, "P6.4", ["Follow route", "every 10 s"], S)
    store(s, 60, 470, 300, 56, "D6", "Latest GPS fix", S)
    store(s, 1100, 470, 340, 56, "D4b", "Place names (SQLite)", S)
    store(s, 1100, 640, 340, 56, "D4a", "Road graph (GraphML)", S)
    entity(s, 580, 1040, 340, 80, ["P7 Alert arbiter"], S)
    arrow(s, [(210, 130), (210, 230)], "NMEA sentences", lx=222, ly=190, la="start")
    arrow(s, [(210, 360), (210, 470)], "lat, lon", lx=222, ly=425, la="start")
    arrow(s, [(1270, 130), (1270, 230)], "spoken destination", lx=1282, ly=190, la="start")
    arrow(s, [(1270, 470), (1270, 360)], "matches", lx=1282, ly=425, la="start")
    arrow(s, [(1100, 300), (760, 300), (760, 420)], "destination lat, lon", lx=780, ly=285, la="start")
    arrow(s, [(360, 498), (580, 480)], "start position", lx=380, ly=470, la="start")
    arrow(s, [(1100, 668), (920, 520)], "graph", lx=1030, ly=580, la="start")
    arrow(s, [(750, 550), (750, 760)], "route (node list)", lx=738, ly=660, la="end")
    arrow(s, [(360, 515), (450, 515), (450, 830), (580, 830)], "current position", lx=300, ly=860, la="start")
    arrow(s, [(880, 760), (880, 550)], ["off route > 40 m:", "re-plan"], lx=892, ly=650, la="start")
    arrow(s, [(750, 900), (750, 1040)], ["turn instruction /", "\"you have arrived\" (P2)"], lx=762, ly=960, la="start")
    s.t(750, 1145, "", 2)
    s.save("dfd2_v3")


# ------------------------------------------------------------------------------------------------ on-request activity diagrams
def _flow(name, title, steps, w=840, h=None):
    """steps: list of ('a', text_lines) actions, ('d', text_lines, no_label, no_target_lines) decisions that exit to
    a side end node, or ('e', text) final speech. Drawn top to bottom."""
    y = 70
    rows = []
    for st in steps:
        rows.append((st, y))
        y += 125 if st[0] == "a" else (165 if st[0] == "d" else 125)
    s = Svg(w, h or y + 60)
    s.t(w / 2, 40, title, 28, "bold")
    cx = 300
    start(s, cx, 90)
    prev = 106
    for st, yy in rows:
        yy += 40
        if st[0] == "a":
            arrow(s, [(cx, prev), (cx, yy)])
            node(s, cx - 210, yy, 420, 90, st[1], "py", 24)
            prev = yy + 90
        elif st[0] == "d":
            arrow(s, [(cx, prev), (cx, yy)])
            diamond(s, cx, yy + 60, 360, 120, st[1], 23)
            # side exit
            node(s, w - 290, yy + 15, 270, 90, st[3], "out", 22)
            arrow(s, [(cx + 180, yy + 60), (w - 290, yy + 60)], st[2], lx=cx + 200, ly=yy + 48, la="start", size=22)
            s.t(cx + 12, yy + 145, "yes" if st[2] == "no" else "no", 22, it=True, a="start", fill="#333")
            prev = yy + 120
        else:
            arrow(s, [(cx, prev), (cx, yy)])
            node(s, cx - 210, yy, 420, 90, st[1], "out", 24)
            prev = yy + 90
    end(s, cx, prev + 45)
    arrow(s, [(cx, prev), (cx, prev + 27)])
    s.save(name)


def activities():
    _flow("act_scan_v3", "(a) \"What is in front of me?\"", [
        ("a", ["Router matches the scan", "command (whole words)"]),
        ("d", ["Camera frame", "newer than 3 s?"], "no", ["\"The camera is not", "giving pictures\""]),
        ("a", ["Read confirmed tracks", "from the world model"]),
        ("d", ["Any objects?"], "no", ["\"Nothing detected", "in front\""]),
        ("a", ["Sort nearest first;", "keep up to 4"]),
        ("a", ["Phrase per object:", "class, side, distance"]),
        ("e", ["Speak answer", "(P2, Piper voice)"]),
    ])
    _flow("act_ocr_v3", "(b) \"Read text\"", [
        ("a", ["Autofocus; capture", "12 MP still"]),
        ("d", ["Image blank", "or black?"], "yes", ["\"I could not", "read any text\""]),
        ("a", ["Find page: Canny edges,", "largest contour, crop"]),
        ("a", ["Straighten (min-area", "rectangle angle)"]),
        ("a", ["Denoise, CLAHE,", "adaptive threshold"]),
        ("a", ["Tesseract LSTM", "(--oem 3 --psm 6)"]),
        ("d", ["Enough text", "found?"], "no", ["\"I could not", "read any text\""]),
        ("e", ["Speak sentence by", "sentence (Piper)"]),
    ])
    _flow("act_currency_v3", "(c) \"Identify currency\"", [
        ("a", ["Load classifier", "(once, YOLOv8n-cls)"]),
        ("a", ["Autofocus; capture", "12 MP still"]),
        ("a", ["Classify at 224 px:", "14 classes (7 notes x 2 sides)"]),
        ("d", ["Top-1 confidence", ">= 0.85?"], "no", ["\"Not confident.", "It may be Rs. N\""]),
        ("e", ["\"You are holding a", "N rupee note, front side\""]),
    ])
    _flow("act_nav_v3", "(d) \"Take me to ...\"", [
        ("a", ["Start planning thread;", "router answers at once"]),
        ("d", ["Destination in", "place database?"], "no", ["\"I could not", "find that place\""]),
        ("d", ["GPS fix?"], "no", ["\"Waiting for", "GPS signal\" (retry)"]),
        ("a", ["Shortest path on the", "offline road graph"]),
        ("d", ["Within 20 m of", "destination?"], "yes", ["\"You have arrived\""]),
        ("d", ["More than 40 m", "off the route?"], "yes", ["Re-plan from the", "current position"]),
        ("e", ["Speak next turn (P2);", "wait 10 s, repeat"]),
    ])


# ------------------------------------------------------------------------------------------------ sequence (on-request)
def sequence_requests():
    s = Svg(1600, 1810)
    S = 22
    lanes = [("User", "out"), ("Voice thread", "py"), ("Command router", "py"), ("World model", "py"),
             ("Camera", "hw"), ("OCR / currency", "py"), ("Navigation thread", "py"), ("sw-reflex arbiter", "cpp")]
    xs = [95 + i * 201 for i in range(len(lanes))]
    for x, (name, k) in zip(xs, lanes):
        node(s, x - 92, 30, 184, 64, [name], k, 21)
        s.ln(x, 94, x, 1760, "#999", 2, "8,6")

    def msg(i, j, y, label, ret=False, la="middle"):
        if i == j:
            line(s, [(xs[i], y), (xs[i] + 45, y), (xs[i] + 45, y + 26)])
            arrow(s, [(xs[i] + 45, y + 26), (xs[i] + 4, y + 26)])
            labs = label if isinstance(label, list) else [label]
            for k, lab in enumerate(labs):
                if la == "end":
                    s.t(xs[i] - 12, y + 20 + k * (S + 4), lab, S, a="end", fill="#333")
                else:
                    s.t(xs[i] + 55, y + 20 + k * (S + 4), lab, S, a="start", fill="#333")
            return
        arrow(s, [(xs[i], y), (xs[j] + (-4 if j > i else 4), y)], dash="8,6" if ret else None)
        s.t((xs[i] + xs[j]) / 2, y - 9, label, S, fill="#333")

    def frag(y0, y1, title):
        s.o.append(f'<rect x="20" y="{y0}" width="1560" height="{y1-y0}" fill="none" stroke="#1f5fa8" stroke-width="2.5"/>')
        s.o.append(f'<rect x="20" y="{y0}" width="{14*len(title)+30}" height="34" fill="#e8f1fb" stroke="#1f5fa8" stroke-width="2"/>')
        s.t(34, y0 + 25, title, 22, "bold", "start", "#1f5fa8")

    y = 140
    msg(0, 1, y, "speaks a command"); y += 50
    msg(1, 1, y, "Vosk: final text after 0.5 s of silence"); y += 75
    msg(1, 2, y, "route(text)"); y += 55
    frag(y, y + 250, "alt  [what is in front of me]")
    y += 60
    msg(2, 3, y, "describe()"); y += 55
    msg(3, 2, y, "nearest tracks: class, side, distance", ret=True); y += 55
    msg(2, 7, y, "P2 alert: answer text"); y += 55
    msg(7, 0, y, "spoken answer", ret=True); y += 80
    frag(y, y + 450, "[read text]  /  [identify currency]")
    y += 60
    msg(2, 4, y, "capture_still() (autofocus, 12 MP)"); y += 55
    msg(4, 2, y, "4608 x 2592 image", ret=True); y += 55
    msg(2, 5, y, "read(image)  /  classify(image)"); y += 55
    msg(5, 5, y, ["page, deskew, Tesseract", "/ top-1 class + confidence"], la="end"); y += 85
    msg(5, 2, y, "text  /  denomination", ret=True); y += 55
    msg(2, 7, y, "P2 alert: text (Piper, sentence by sentence)"); y += 55
    msg(7, 0, y, "spoken result", ret=True); y += 80
    frag(y, y + 620, "[take me to <place>]")
    y += 60
    msg(2, 6, y, "start planning thread (returns at once)"); y += 55
    msg(2, 7, y, "P2: \"Planning a route\""); y += 55
    msg(6, 6, y, ["find place; wait for GPS fix;", "shortest path on road graph"], la="end"); y += 85
    s.o.append(f'<rect x="40" y="{y}" width="1520" height="270" fill="none" stroke="#2e7d32" stroke-width="2.5"/>')
    s.o.append(f'<rect x="40" y="{y}" width="330" height="34" fill="#eaf6ea" stroke="#2e7d32" stroke-width="2"/>')
    s.t(54, y + 25, "loop  [every 10 s until arrived]", 21, "bold", "start", "#2e7d32")
    y += 70
    msg(6, 6, y, ["locate on route;", "off route > 40 m: re-plan"], la="end"); y += 85
    msg(6, 7, y, "P2: next turn"); y += 55
    msg(7, 0, y, "turn instruction", ret=True); y += 100
    s.t(xs[2] + 10, y - 10, "Other commands are still answered while", S, a="start", it=True, fill="#2e7d32")
    s.t(xs[2] + 10, y + 18, "navigating; \"stop navigation\" cancels the loop.", S, a="start", it=True, fill="#2e7d32")
    y += 70
    s.t(800, 1795, "P0 beeps from the range sensors can interrupt any of these answers.", 22, it=True, fill="#555")
    s.save("sequence_requests_v3")


# ------------------------------------------------------------------------------------------------ state machine (system)
def state_system():
    s = Svg(1600, 1560)
    S = 23

    def st(x, y, w, h, lines, kind="py"):
        node(s, x, y, w, h, lines, kind, S, bold_first=True, rx=40)

    def region(x, y, w, h, title, kind):
        f, c = PAL[kind]
        s.o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="20" fill="none" stroke="{c}" stroke-width="3" stroke-dasharray="12,7"/>')
        s.t(x + 18, y + 34, title, 24, "bold", "start", c)

    start(s, 800, 40)
    st(620, 80, 360, 90, ["Booting", "load models, open audio"], "ext")
    arrow(s, [(800, 56), (800, 80)])
    s.o.append('<rect x="20" y="230" width="1560" height="1230" rx="24" fill="none" stroke="#333" stroke-width="3"/>')
    s.t(40, 265, "Running (four regions run at the same time)", 25, "bold", "start")
    arrow(s, [(800, 170), (800, 230)], "ready", lx=812, ly=210, la="start")
    # region A: safety
    region(40, 290, 500, 520, "A. Range guard (sw-reflex)", "cpp")
    st(110, 380, 360, 100, ["Monitoring", "ToF 30 Hz, sonar 15 Hz"], "cpp")
    st(110, 620, 360, 100, ["Beeping (P0)", "side ear or both ears"], "warn")
    arrow(s, [(220, 480), (220, 620)], ["2 close", "medians"], lx=100, ly=545, la="start", size=21)
    arrow(s, [(340, 620), (340, 480)], ["beep done;", "cooldown", "5 s / 3 s"], lx=352, ly=530, la="start", size=21)
    s.t(290, 780, "never paused, never muted", 22, it=True, fill="#1f5fa8")
    # region B: perception
    region(580, 290, 980, 520, "B. Perception (Python)", "py")
    st(640, 380, 380, 100, ["Indoor mode", "27-class model, 416 px"])
    st(1120, 380, 400, 100, ["Outdoor mode", "18-class model, 512 px"])
    arrow(s, [(1020, 410), (1120, 410)], "\"outside\"", lx=1070, ly=398, size=21)
    arrow(s, [(1120, 455), (1020, 455)], "\"inside\"", lx=1070, ly=490, size=21)
    st(860, 620, 440, 100, ["Announcing hazard", "P1 phrase to the arbiter"], "warn")
    arrow(s, [(830, 480), (930, 620)], ["S >= 0.6, armed,", "not said in 8 s"], lx=640, ly=560, la="start", size=21)
    arrow(s, [(1230, 620), (1320, 480)], "sent", lx=1290, ly=560, la="start", size=21)
    # region C: conversation
    region(40, 850, 1520, 360, "C. Conversation (Python)", "py")
    st(80, 940, 300, 100, ["Listening", "Vosk on the mic"])
    st(470, 940, 330, 100, ["Routing", "match whole words"])
    st(900, 940, 330, 100, ["Working", "answer / OCR / currency"])
    st(1280, 940, 250, 100, ["Speaking", "P2 via arbiter"])
    arrow(s, [(380, 990), (470, 990)], "text", lx=425, ly=978, size=21)
    arrow(s, [(800, 990), (900, 990)], "task", lx=850, ly=978, size=21)
    arrow(s, [(1230, 990), (1280, 990)])
    arrow(s, [(1405, 1040), (1405, 1080), (300, 1080), (300, 1040)], "reply played", lx=850, ly=1070, size=21)
    st(560, 1100, 360, 90, ["Conversation ended", "(\"goodbye\")"], "ext")
    arrow(s, [(560, 1040), (640, 1100)], "\"goodbye\"", lx=470, ly=1075, la="start", size=21)
    arrow(s, [(560, 1160), (150, 1160), (150, 1040)], "any command reopens it", lx=170, ly=1150, la="start", size=21)
    # region D: navigation
    region(40, 1240, 1520, 190, "D. Navigation (background thread)", "py")
    st(120, 1300, 300, 100, ["Idle"])
    st(760, 1300, 420, 100, ["Navigating", "turn every 10 s; re-plan > 40 m"])
    arrow(s, [(420, 1330), (760, 1330)], "\"take me to <place>\" (from Routing)", lx=590, ly=1318, size=21)
    arrow(s, [(760, 1375), (420, 1375)], "arrived or \"stop navigation\"", lx=590, ly=1405, size=21)
    s.t(1200, 1340, "other commands are still", 21, it=True, a="start", fill="#2e7d32")
    s.t(1200, 1366, "answered meanwhile", 21, it=True, a="start", fill="#2e7d32")
    # shutdown
    end(s, 800, 1530)
    arrow(s, [(800, 1460), (800, 1510)])
    s.t(820, 1495, "shutdown button (SIGTERM)", 22, a="start", it=True, fill="#333")
    s.save("state_system_v3")


# ------------------------------------------------------------------------------------------------ domain model
def domain():
    """Portrait layout (1200 x 1560) so the model fits a normal page at a readable size (22 px -> ~8.3 pt)."""
    s = Svg(1240, 1560)
    S = 22
    W = 300
    X = [20, 440, 860]          # three columns, 120 px gaps for association labels
    xc = [x + W / 2 for x in X]

    def cls(x, y, name, attrs, kind="py"):
        f, c = PAL[kind]
        h = 44 + 30 * len(attrs) + 12
        s.o.append(f'<rect x="{x}" y="{y}" width="{W}" height="{h}" fill="#fff" stroke="{c}" stroke-width="2.5"/>')
        s.o.append(f'<rect x="{x}" y="{y}" width="{W}" height="44" fill="{f}" stroke="{c}" stroke-width="2.5"/>')
        s.t(x + W / 2, y + 30, name, 24, "bold")
        for k, a in enumerate(attrs):
            s.t(x + 14, y + 74 + 30 * k, a, S, a="start", fill="#222")
        return y + h

    def lab(x, y, text, a="start"):
        s.t(x, y, text, 21, it=True, a=a, fill="#444")

    def mult(x, y, text, a="start"):
        s.t(x, y, text, 21, "bold", a, "#6a3d9a")

    def h(y, x1, x2, label, m1, m2):
        """Horizontal association across a column gap: label above, multiplicities below at each end."""
        line(s, [(x1, y), (x2, y)], sw=2.2)
        lab((x1 + x2) / 2, y - 9, label, "middle")
        mult(x1 + 5, y + 24, m1)
        mult(x2 - 5, y + 24, m2, "end")

    def v(x, y1, y2, label, m1, m2):
        """Vertical association: multiplicities at both ends, label in the middle, all right of the line."""
        line(s, [(x, y1), (x, y2)], sw=2.2)
        mult(x + 10, y1 + 26, m1)
        mult(x + 10, y2 - 8, m2)
        lab(x + 10, (y1 + y2) / 2 + 8, label)

    b_user = cls(X[0], 30, "User", ["mode: indoor | outdoor", "height: 1.70 m"], "out")
    b_cmd = cls(X[1], 30, "VoiceCommand", ["text", "intent", "time"])
    b_still = cls(X[2], 30, "StillImage", ["image 4608 x 2592", "time"], "hw")
    b_ci = cls(X[0], 300, "ClassInfo", ["role: hazard|info|ignore", "harm weight w", "typical height"])
    b_frame = cls(X[1], 300, "CameraFrame", ["image 1280 x 720", "time"], "hw")
    b_read = cls(X[2], 270, "ReadingResult", ["text"])
    b_cur = cls(X[2], 430, "CurrencyResult", ["denomination, side", "confidence"])
    b_det = cls(X[1], 530, "Detection", ["class, confidence", "box (x1, y1, x2, y2)"])
    b_rng = cls(X[2], 650, "RangeReading", ["sensor: left|right|front", "distance mm, time"], "cpp")
    b_haz = cls(X[0], 770, "HazardEvent", ["class, side", "distance, score S", "time"])
    b_trk = cls(X[1], 770, "Track", ["id, class", "Kalman state", "hits, misses", "distance, side, v_c"])
    b_alert = cls(X[0], 1070, "Alert", ["priority P0 | P1 | P2", "clip id or text", "ttl, time"], "cpp")
    b_nav = cls(X[1], 1070, "NavigationSession", ["destination", "active"])
    b_gps = cls(X[2], 1070, "GPSFix", ["lat, lon, time"], "hw")
    b_arb = cls(X[0], 1330, "Arbiter", ["queue (by priority)", "audio device (open)"], "cpp")
    b_route = cls(X[1], 1330, "Route", ["node list", "length m"])
    b_place = cls(X[2], 1330, "Place", ["name, lat, lon"], "ext")

    h(85, X[0] + W, X[1], "issues", "1", "0..*")
    h(85, X[1] + W, X[2], "requests", "1", "0..1")
    v(xc[2] - 60, b_still, 270, "read into", "1", "0..1")
    # StillImage classified into CurrencyResult: down the right margin
    line(s, [(X[2] + W, 120), (1215, 120), (1215, 480), (X[2] + W, 480)], sw=2.2)
    s.o.append('<text x="1220" y="300" font-family="Noto Sans, Liberation Sans, Arial, sans-serif" font-size="21" '
               'font-style="italic" fill="#444" text-anchor="middle" transform="rotate(90 1220 300)">classified into</text>')
    mult(X[2] + W + 5, 144, "1"); mult(X[2] + W + 5, 504, "0..1")
    v(xc[1], b_frame, 530, "contains", "1", "0..*")
    # ClassInfo describes Detection
    line(s, [(xc[0], b_ci), (xc[0], 580), (X[1], 580)], sw=2.2)
    mult(xc[0] + 10, b_ci + 26, "1"); lab(xc[0] + 10, 540, "describes"); mult(X[1] - 5, 604, "0..*", "end")
    v(xc[1], b_det, 770, "updates", "1..*", "1")
    h(850, X[0] + W, X[1], "raises", "0..*", "1")
    v(xc[0] - 70, b_haz, 1070, "becomes", "1", "1")
    # RangeReading triggers Alert (P0)
    line(s, [(xc[2], b_rng), (xc[2], 1000), (xc[0] + 70, 1000), (xc[0] + 70, 1070)], sw=2.2)
    mult(xc[2] + 10, b_rng + 26, "1..*"); lab(xc[2] + 10, 940, "triggers (P0)"); mult(xc[0] + 80, 1062, "0..1")
    v(xc[0], b_alert, 1330, "queued in", "0..*", "1")
    # VoiceCommand starts NavigationSession: down the gap between columns 2 and 3
    line(s, [(X[1] + W, 150), (800, 150), (800, 1110), (X[1] + W, 1110)], sw=2.2)
    mult(X[1] + W + 5, 142, "1"); lab(806, 610, "starts"); mult(X[1] + W + 5, 1102, "0..1")
    v(xc[1], b_nav, 1330, "follows", "1", "1..*")
    h(1160, X[1] + W, X[2], "tracks", "1", "0..*")
    h(1395, X[1] + W, X[2], "to", "1..*", "1")
    s.t(620, 1540, "Alert texts come from the phrase catalogue (one pre-rendered clip per phrase ID).", 21, it=True, fill="#555")
    s.save("domain_v3")


if __name__ == "__main__":
    import sys
    todo = sys.argv[1:] or ["usecase", "dfd0", "dfd1", "dfd2", "activities", "sequence_requests", "state_system", "domain"]
    for name in todo:
        globals()[name]()
