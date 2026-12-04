"""Generate the SightWise shop wiring + mounting diagram (A4 portrait, 300 dpi).

    python3 docs/diagram/make_wiring_diagram.py
    google-chrome --headless --disable-gpu --hide-scrollbars --window-size=2480,3508 \
        --screenshot=docs/diagram/sightwise_wiring_v3.png docs/diagram/sightwise_wiring_v3.svg

Report copy (no assembler notes):  python3 docs/diagram/make_wiring_diagram.py --report, then the same
chrome command with report/figs/wiring_v3.svg -> report/figs/wiring_v3.png

Source of truth for pins/angles: docs/shop_spec.md. Change both together.
"""

import math
import sys
from pathlib import Path

# --report: the copy used in the FYP report (report/figs/wiring_v3.svg): same drawing, without the
# notes addressed to whoever assembles the hardware (contact, send-back list, "call before changing").
REPORT = "--report" in sys.argv

W, H = 2480, 3508
FONT = "Noto Sans, Liberation Sans, Arial, sans-serif"
out = []

C = {  # wire colours
    "5V": "#d62728", "3V3": "#ff7f0e", "GND": "#222222", "SDA": "#1f77b4", "SCL": "#c9a400",
    "TRIG": "#2ca02c", "ECHO": "#8c564b", "XS1": "#9467bd", "XS2": "#e377c2", "INT1": "#17becf",
    "INT2": "#7f7f7f", "BCLK": "#006400", "LRCL": "#b8860b", "DOUT": "#4b0082", "TX": "#008080",
    "RX": "#a0522d", "FAN": "#e6550d", "BTN": "#3182bd", "MISC": "#555555",
}


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def text(x, y, s, size=22, weight="normal", anchor="start", fill="#111", italic=False):
    st = ' font-style="italic"' if italic else ""
    out.append(f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" '
               f'text-anchor="{anchor}" fill="{fill}"{st}>{esc(s)}</text>')


def rect(x, y, w, h, fill="#fff", stroke="#333", sw=2, rx=10, dash=None):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>')


def line(x1, y1, x2, y2, stroke="#333", sw=3, dash=None, arrow=False):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    a = ' marker-end="url(#arr)"' if arrow else ""
    out.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{stroke}" stroke-width="{sw}"{d}{a}/>')


def poly(pts, fill="none", stroke="#333", sw=3, opacity=1.0, arrow=False):
    p = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    a = ' marker-end="url(#arr)"' if arrow else ""
    out.append(f'<polyline points="{p}" fill="{fill}" fill-opacity="{opacity}" stroke="{stroke}" stroke-width="{sw}"{a}/>')


def circle(x, y, r, fill="#fff", stroke="#333", sw=2):
    out.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')


def section(y, title):
    rect(40, y, W - 80, 54, fill="#1f3b57", stroke="#1f3b57", rx=8)
    text(64, y + 38, title, 30, "bold", fill="#fff")


# ---------------------------------------------------------------------------- header
out.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">')
out.append('<defs><marker id="arr" markerUnits="userSpaceOnUse" markerWidth="24" markerHeight="24" refX="20" refY="12" orient="auto">'
           '<path d="M0,0 L24,12 L0,24 z" fill="#333"/></marker></defs>')
rect(0, 0, W, H, fill="#ffffff", stroke="#ffffff", rx=0)
text(40, 80, "SightWise smart glasses - wiring and mounting diagram", 54, "bold")
if REPORT:
    text(40, 130, "v3  |  Raspberry Pi 4  |  All pin numbers are PHYSICAL header pins (1-40)", 26, fill="#444")
else:
    text(40, 130, "For the fitting shop  |  v3, 5 Dec 2026  |  Raspberry Pi 4  |  All pin numbers are PHYSICAL header pins (1-40)  |  Full text: shop_spec.md", 26, fill="#444")
    text(W - 40, 80, "Contact: Muhammad Hammad ur Rehman", 26, "bold", "end", "#444")

# ---------------------------------------------------------------------------- section 1: wiring
section(160, "1. WIRING  -  every wire, both ends  (colour = suggested wire colour)")

# Pi header
pins = {  # physical pin -> (name, connection, colour key) ; None = unused
    1: ("3V3", "Mic 3V", "3V3"), 2: ("5V", "GPS VCC", "5V"),
    3: ("GPIO2 SDA", "ToF1+ToF2+INA219 SDA", "SDA"), 4: ("5V", "Glasses 5V (HC-SR04)", "5V"),
    5: ("GPIO3 SCL", "ToF1+ToF2+INA219 SCL", "SCL"), 6: ("GND", "Mic GND", "GND"),
    7: ("GPIO4", None, None), 8: ("GPIO14 TXD", "GPS RX", "RX"),
    9: ("GND", "Glasses GND (all 3)", "GND"), 10: ("GPIO15 RXD", "GPS TX", "TX"),
    11: ("GPIO17", "Fan transistor (1k)", "FAN"), 12: ("GPIO18", "Mic BCLK", "BCLK"),
    13: ("GPIO27", "Shutdown button", "BTN"), 14: ("GND", None, None),
    15: ("GPIO22", None, None), 16: ("GPIO23", "HC-SR04 TRIG", "TRIG"),
    17: ("3V3", "Glasses 3V3 (ToFs) + INA219", "3V3"), 18: ("GPIO24", "HC-SR04 ECHO via divider", "ECHO"),
    19: ("GPIO10", None, None), 20: ("GND", None, None),
    21: ("GPIO9", None, None), 22: ("GPIO25", None, None),
    23: ("GPIO11", None, None), 24: ("GPIO8", None, None),
    25: ("GND", "GPS GND + INA219 GND", "GND"), 26: ("GPIO7", None, None),
    27: ("ID_SD", "do not use", None), 28: ("ID_SC", "do not use", None),
    29: ("GPIO5", None, None), 30: ("GND", "Divider 2.2k bottom", "GND"),
    31: ("GPIO6", "ToF2 (RIGHT) GPIO1", "INT2"), 32: ("GPIO12", None, None),
    33: ("GPIO13", None, None), 34: ("GND", "Shutdown button", "GND"),
    35: ("GPIO19", "Mic LRCL", "LRCL"), 36: ("GPIO16", "ToF2 (RIGHT) XSHUT", "XS2"),
    37: ("GPIO26", "ToF1 (LEFT) GPIO1", "INT1"), 38: ("GPIO20", "Mic DOUT", "DOUT"),
    39: ("GND", "Mic SEL", "GND"), 40: ("GPIO21", "ToF1 (LEFT) XSHUT", "XS1"),
}
hx_odd, hx_even, hy0, rowh = 1195, 1285, 330, 58
rect(880, 250, 720, 1290, fill="#e8f3e8", stroke="#2e7d32", sw=3, rx=16)
text(1240, 285, "RASPBERRY PI 4  -  40-pin header", 28, "bold", "middle", "#1b5e20")
text(1240, 1500, "Odd pins = inner row, even pins = board-edge row.", 20, anchor="middle", fill="#1b5e20")
text(1240, 1526, "Pin 1 (square pad) is the end FARTHEST from the USB ports.", 20, anchor="middle", fill="#1b5e20")
rect(hx_odd - 30, hy0 - 30, hx_even - hx_odd + 60, rowh * 20 + 4, fill="#222", stroke="#222", rx=6)
for p in range(1, 41):
    row = (p - 1) // 2
    y = hy0 + row * rowh
    odd = p % 2 == 1
    x = hx_odd if odd else hx_even
    name, conn, ck = pins[p]
    used = conn is not None and ck is not None
    col = C[ck] if used else "#888"
    if p == 1:
        out.append(f'<rect x="{x-17}" y="{y-17}" width="34" height="34" fill="{col}" stroke="#fff" stroke-width="3"/>')
    else:
        circle(x, y, 17, fill=col if used else "#bbb", stroke="#fff", sw=3)
    text(x, y + 7, str(p), 17, "bold", "middle", "#fff" if used else "#333")
    if odd:
        tx, anc = x - 34, "end"
    else:
        tx, anc = x + 34, "start"
    text(tx, y - 2, name, 21, "bold", anc, "#111" if used else "#999")
    if conn:
        text(tx, y + 22, ("<- " + conn) if not odd else (conn + " ->"), 18, "normal", anc,
             col if used else "#999")


def comp(x, y, w, title, sub, rows, fill="#f7f7fb", note=None):
    """rows: (component pin, destination text, colour key)."""
    h = 70 + 44 * len(rows) + (34 * len(note) if note else 0)
    rect(x, y, w, h, fill=fill, stroke="#333", sw=2.5)
    text(x + 18, y + 38, title, 27, "bold")
    if sub:
        text(x + w - 16, y + 38, sub, 19, "normal", "end", "#555", italic=True)
    for i, (cp, dest, ck) in enumerate(rows):
        yy = y + 80 + 44 * i
        out.append(f'<rect x="{x+18}" y="{yy-18}" width="38" height="22" rx="4" fill="{C[ck]}"/>')
        text(x + 68, yy, cp, 22, "bold")
        text(x + 175, yy, dest, 21)
    if note:
        for j, n in enumerate(note):
            text(x + 18, y + 70 + 44 * len(rows) + 30 * j + 6, n, 19, "bold", fill="#b00020")
    return y + h


# glasses column
rect(40, 240, 810, 1310, fill="#fffaf0", stroke="#c77700", sw=3, rx=16, dash="14,8")
text(60, 280, "ON THE GLASSES", 28, "bold", fill="#c77700")
yy = comp(60, 300, 770, "HC-SR04 ultrasonic", "nose bridge, 7 deg down", [
    ("VCC", "-> pin 4 (5V)", "5V"),
    ("GND", "-> pin 9 (GND)", "GND"),
    ("TRIG", "-> pin 16 (GPIO23), direct", "TRIG"),
    ("ECHO", "-> 1.5k -> pin 18 (GPIO24), see box 3B", "ECHO"),
], note=["ECHO is 5 V: NEVER wire it straight to the Pi."])
yy = comp(60, yy + 18, 770, "VL53L0X #1  LEFT", "left hinge, level, 11 deg out", [
    ("VIN", "-> pin 17 (3V3), shared", "3V3"),
    ("GND", "-> pin 9 (GND), shared", "GND"),
    ("SDA", "-> pin 3 (SDA), shared", "SDA"),
    ("SCL", "-> pin 5 (SCL), shared", "SCL"),
    ("XSHUT", "-> pin 40 (GPIO21)  REQUIRED", "XS1"),
    ("GPIO1", "-> pin 37 (GPIO26)", "INT1"),
])
yy = comp(60, yy + 18, 770, "VL53L0X #2  RIGHT", "right hinge, level, 11 deg out", [
    ("VIN", "-> pin 17 (3V3), shared", "3V3"),
    ("GND", "-> pin 9 (GND), shared", "GND"),
    ("SDA", "-> pin 3 (SDA), shared", "SDA"),
    ("SCL", "-> pin 5 (SCL), shared", "SCL"),
    ("XSHUT", "-> pin 36 (GPIO16)  REQUIRED", "XS2"),
    ("GPIO1", "-> pin 31 (GPIO6)", "INT2"),
], note=["Both XSHUT wires needed or only one ToF works.", "Nothing covering the ToF windows."])
rect(60, yy + 18, 770, 112, fill="#f7f7fb", stroke="#333", sw=2.5)
text(78, yy + 56, "Camera Module 3", 27, "bold")
text(814, yy + 56, "next to bridge, 13 deg down", 19, "normal", "end", "#555", italic=True)
text(78, yy + 92, "15-pin ribbon (30-50 cm) -> Pi CAMERA port.", 21)
text(78, yy + 118, "Contacts face the HDMI ports. Lens must not see the frame.", 21)

# box column
rect(1630, 240, 810, 1310, fill="#f0f6ff", stroke="#1f5fa8", sw=3, rx=16, dash="14,8")
text(1650, 280, "IN THE NECK BOX", 28, "bold", fill="#1f5fa8")
yy = comp(1650, 300, 770, "SPH0645 I2S microphone", "wires < 10 cm", [
    ("3V", "-> pin 1 (3V3)", "3V3"),
    ("GND", "-> pin 6 (GND)", "GND"),
    ("BCLK", "-> pin 12 (GPIO18)", "BCLK"),
    ("LRCL", "-> pin 35 (GPIO19)", "LRCL"),
    ("DOUT", "-> pin 38 (GPIO20)", "DOUT"),
    ("SEL", "-> pin 39 (GND)", "GND"),
])
yy = comp(1650, yy + 18, 770, "NEO-M8N GPS", "antenna faces the sky", [
    ("VCC", "-> pin 2 (5V)", "5V"),
    ("GND", "-> pin 25 (GND)", "GND"),
    ("TX", "-> pin 10 (GPIO15 RXD)", "TX"),
    ("RX", "-> pin 8 (GPIO14 TXD)", "RX"),
])
yy = comp(1650, yy + 18, 770, "INA219 current sensor", "addr 0x40, pads open", [
    ("VCC", "-> pin 17 (3V3), shared", "3V3"),
    ("GND", "-> pin 25 (GND), shared", "GND"),
    ("SDA", "-> pin 3, shared", "SDA"),
    ("SCL", "-> pin 5, shared", "SCL"),
    ("VIN+/-", "in battery + line, see section 3", "5V"),
])
yy = comp(1650, yy + 18, 770, "Fan + shutdown button", "", [
    ("Fan", "NPN driver from pin 11 (GPIO17), box 3C", "FAN"),
    ("Button", "pin 13 (GPIO27)  and  pin 34 (GND)", "BTN"),
    ("Audio", "wired headphones -> Pi 3.5 mm jack", "MISC"),
])

# glasses cable bundle
rect(60, 1570, 2360, 80, fill="#fff8e1", stroke="#c77700", sw=2.5)
text(80, 1606, "GLASSES-TO-BOX CABLE: 11 wires, ~45 cm, 26-28 AWG silicone, soldered + heat-shrink, both ends labelled:", 22, "bold")
xx = 80
for lab, ck in [("3V3", "3V3"), ("5V", "5V"), ("GND", "GND"), ("SDA", "SDA"), ("SCL", "SCL"), ("XSHUT1", "XS1"),
                ("XSHUT2", "XS2"), ("INT1", "INT1"), ("INT2", "INT2"), ("TRIG", "TRIG"), ("ECHO (5 V level)", "ECHO")]:
    out.append(f'<rect x="{xx}" y="{1620}" width="30" height="20" rx="4" fill="{C[ck]}"/>')
    text(xx + 38, 1638, lab, 20)
    xx += 38 + 14 * len(lab) + 40
text(xx + 10, 1638, "+ camera ribbon alongside", 20, italic=True, fill="#555")

# ---------------------------------------------------------------------------- section 2: angles
section(1680, "2. SENSOR ANGLES  (measured from horizontal, as worn)  -  user 1.70 m tall, sensors ~1.60 m above ground")

# side view
S = 330.0
gx0, gy = 300, 2440
ey = gy - 1.60 * S
rect(40, 1750, 1420, 790, fill="#fcfcfc", stroke="#999", sw=2, rx=12)
text(60, 1790, "SIDE VIEW (to scale)", 26, "bold")
line(60, gy, 1440, gy, "#555", 3)
for k in range(0, 13):
    xk = 80 + k * 110
    line(xk, gy, xk - 25, gy + 25, "#bbb", 2)
# person
circle(gx0 - 25, ey - 12, 36, fill="#ddd", stroke="#555", sw=3)
line(gx0 - 25, ey + 24, gx0 - 25, gy - 280, "#555", 10)
line(gx0 - 25, gy - 280, gx0 - 55, gy, "#555", 9)
line(gx0 - 25, gy - 280, gx0 + 5, gy, "#555", 9)
# height dim
line(170, ey, 170, gy, "#333", 2)
line(155, ey, 185, ey, "#333", 2)
text(160, (ey + gy) / 2, "1.60 m", 24, "bold", "end")


def ground_x(deg_down):
    return gx0 + (1.60 / math.tan(math.radians(deg_down))) * S


# camera FOV (13 deg down, vertical FOV 41 deg)
cam_lo = ground_x(33.5)
far_x = 1440
up_y = ey - (far_x - gx0) * math.tan(math.radians(7.5))
out.append(f'<polygon points="{gx0},{ey} {cam_lo:.1f},{gy} {far_x},{gy} {far_x},{up_y:.1f}" fill="#1f77b4" fill-opacity="0.10" stroke="none"/>')
line(gx0, ey, far_x, up_y, "#1f77b4", 2, "8,6")
line(gx0, ey, cam_lo, gy, "#1f77b4", 2, "8,6")
cy13 = ey + (far_x - gx0) * math.tan(math.radians(13))
line(gx0, ey, far_x, cy13, "#1f77b4", 4)
text(far_x - 10, cy13 + 34, "CAMERA axis 13 deg down", 22, "bold", "end", "#1f77b4")
text(far_x - 10, up_y + 72, "camera top edge (sees head height)", 19, anchor="end", fill="#1f77b4")
# ultrasonic cone (7 +/- 15 deg, D51): forward at head/chest height; the lower edge (22 deg down)
# meets the floor 1.60 / tan 22 = 3.96 m ahead, past the right edge of this view (3.45 m)
uy = ey + 6
u_lo = uy + (far_x - gx0) * math.tan(math.radians(22))
u_hi = uy - (far_x - gx0) * math.tan(math.radians(8))
out.append(f'<polygon points="{gx0},{uy} {far_x},{u_hi:.1f} {far_x},{u_lo:.1f}" fill="#ff7f0e" fill-opacity="0.16" stroke="none"/>')
line(gx0, uy, far_x, u_lo, "#e65100", 2, "6,5")
line(gx0, uy, far_x, u_hi, "#e65100", 2, "6,5")
u_axis = uy + (far_x - gx0) * math.tan(math.radians(7))
line(gx0, uy, far_x, u_axis, "#e65100", 5)
# angle arc for 7
r = 170
pts = [(gx0 + r * math.cos(math.radians(-t)), uy + r * math.sin(math.radians(t))) for t in range(0, 8)]
poly(pts, stroke="#e65100", sw=3)
line(gx0, uy, gx0 + 200, uy, "#e65100", 2, "4,4")
text(gx0 + 178, uy - 8, "7 deg", 24, "bold", "start", "#e65100")
text(gx0 + 1.5 * S + 60, uy - 40, "HC-SR04 axis 7 deg down (head / chest height ahead)", 22, "bold", "start", "#e65100")
x15 = gx0 + 1.5 * S
line(x15, uy - 60, x15, uy + 120, "#e65100", 3, "3,4")
text(x15 - 10, uy - 22, "beeps under 1.5 m", 20, "bold", "end", "#e65100")
# arc for 13
pts = [(gx0 + 250 * math.cos(math.radians(-t)), ey + 250 * math.sin(math.radians(t))) for t in range(0, 14)]
poly(pts, stroke="#1f77b4", sw=3)
text(gx0 + 258, ey + 40, "13 deg", 22, "bold", "start", "#1f77b4")
# ground ticks
for d, lab, col in [(1.5, "1.5 m", "#e65100"), (2.42, "2.4 m", "#1f77b4")]:
    xd = gx0 + d * S
    line(xd, gy - 12, xd, gy + 12, col, 4)
    text(xd, gy + 38, lab, 21, "bold", "middle", col)
text(60, 2526, "Orange = ultrasonic beam (lower edge meets the floor ~4.0 m ahead, past its range).  Blue = camera view (floor from 2.4 m).  Tolerance: +/-3 deg / +/-2 deg.", 19, fill="#333")

# top view
rect(1480, 1750, 960, 790, fill="#fcfcfc", stroke="#999", sw=2, rx=12)
text(1500, 1790, "TOP VIEW (looking down on the head)", 26, "bold")
cx, cyh = 1960, 2400
St = 430.0  # px per metre


def ray(x, y, ang, rng):
    a = math.radians(ang)
    return x + rng * St * math.sin(a), y - rng * St * math.cos(a)


# camera (HFOV 66)
cp = [(cx, cyh - 60), ray(cx, cyh - 60, -33, 1.25), ray(cx, cyh - 60, 33, 1.25)]
out.append('<polygon points="' + " ".join(f"{x:.0f},{y:.0f}" for x, y in cp) + '" fill="#1f77b4" fill-opacity="0.07" stroke="#1f77b4" stroke-dasharray="6,6" stroke-width="2"/>')
for side, sx, ang, lab in [(-1, cx - 85, -11, "ToF #1 LEFT"), (1, cx + 85, 11, "ToF #2 RIGHT")]:
    p0 = (sx, cyh - 40)
    tri = [p0, ray(*p0, ang - 12.5, 1.2), ray(*p0, ang + 12.5, 1.2)]
    out.append('<polygon points="' + " ".join(f"{x:.0f},{y:.0f}" for x, y in tri) + '" fill="#9467bd" fill-opacity="0.18" stroke="#9467bd" stroke-width="2"/>')
    e = ray(*p0, ang, 1.2)
    line(p0[0], p0[1], e[0], e[1], "#6a3d9a", 4)
    line(p0[0], p0[1], p0[0], p0[1] - 300, "#6a3d9a", 2, "4,4")
    text(e[0], e[1] - 14, lab, 22, "bold", "middle", "#6a3d9a")
    text(p0[0] + side * 30, p0[1] - 170, "11 deg", 22, "bold", "start" if side > 0 else "end", "#6a3d9a")
# head + glasses
out.append(f'<ellipse cx="{cx}" cy="{cyh+10}" rx="62" ry="72" fill="#ddd" stroke="#555" stroke-width="3"/>')
line(cx - 95, cyh - 40, cx + 95, cyh - 40, "#333", 8)
text(cx, cyh + 18, "head", 18, anchor="middle", fill="#555")
text(1500, 2470, "Both ToFs LEVEL (0 deg up/down), each turned 11 deg OUTWARD.", 20, fill="#333")
text(1500, 2496, "Range ~1.2 m each.  Dashed blue = camera width (66 deg).", 20, fill="#333")
text(1500, 2522, "ToF tolerance +/-3 deg.  Label the boards #1 LEFT and #2 RIGHT.", 19, fill="#333")

# ---------------------------------------------------------------------------- section 3: power + small circuits
section(2570, "3. POWER CHAIN  AND  SMALL CIRCUITS")
by, bh, bw = 2660, 150, 290
blocks = [("2 x 18650", "in series, 7.4 V", "spot-welded"), ("HW-391 2S BMS", "B-, BM, B+ to cells", "P+ / P- out"),
          ("3 A fuse", "on P+", ""), ("INA219", "VIN+ -> VIN-", "(in series)"), ("KCD1 switch", "rocker", ""),
          ("XL4015 buck", "SET 5.1 V FIRST", "with multimeter"), ("Raspberry Pi 4", "USB-C power in", "short thick cable")]
gap = (W - 80 - len(blocks) * bw) / (len(blocks) - 1)
xs = []
for i, (t1, t2, t3) in enumerate(blocks):
    x = 40 + i * (bw + gap)
    xs.append(x)
    hot = t1.startswith("XL4015")
    rect(x, by, bw, bh, fill="#fff3e0" if hot else "#f5f5f5", stroke="#d62728" if hot else "#333", sw=4 if hot else 2.5)
    text(x + bw / 2, by + 46, t1, 25, "bold", "middle")
    text(x + bw / 2, by + 86, t2, 20, "bold" if hot else "normal", "middle", "#d62728" if hot else "#333")
    text(x + bw / 2, by + 116, t3, 19, "normal", "middle", "#555")
    if i:
        line(xs[i - 1] + bw + 4, by + bh / 2, x - 6, by + bh / 2, C["5V"], 5, arrow=True)
text(xs[1] + bw + 10, by + bh / 2 - 20, "P+", 20, "bold", fill=C["5V"])
text(xs[5] + bw + 6, by + bh / 2 - 20, "5.1 V", 20, "bold", fill=C["5V"])
# negative return
line(xs[1] + bw / 2, by + bh, xs[1] + bw / 2, by + bh + 50, "#222", 5)
line(xs[1] + bw / 2, by + bh + 50, xs[5] + bw / 2, by + bh + 50, "#222", 5)
line(xs[5] + bw / 2, by + bh + 50, xs[5] + bw / 2, by + bh + 6, "#222", 5, arrow=True)
text((xs[1] + xs[5]) / 2 + bw / 2, by + bh + 40, "BMS P-  ->  XL4015 IN-   (common ground)", 20, "bold", "middle")
# charger
rect(xs[0], by + bh + 80, bw + 130, 90, fill="#e8f5e9", stroke="#2e7d32", sw=2.5)
text(xs[0] + (bw + 130) / 2, by + bh + 118, "USB-C 2S charger (8.4 V)", 22, "bold", "middle")
text(xs[0] + (bw + 130) / 2, by + bh + 150, "output -> BMS P+ / P-, never to cells", 19, anchor="middle")
# fan branch
rect(xs[6], by + bh + 80, bw, 90, fill="#f5f5f5", stroke="#333", sw=2.5)
text(xs[6] + bw / 2, by + bh + 118, "Fan +  (5.1 V)", 22, "bold", "middle")
text(xs[6] + bw / 2, by + bh + 150, "switched by box 3C", 19, anchor="middle")
line(xs[5] + bw, by + bh - 20, xs[5] + bw + gap / 2, by + bh - 20, C["5V"], 4)
line(xs[5] + bw + gap / 2, by + bh - 20, xs[5] + bw + gap / 2, by + bh + 125, C["5V"], 4)
line(xs[5] + bw + gap / 2, by + bh + 125, xs[6] - 6, by + bh + 125, C["5V"], 4, arrow=True)


def resistor(x, y, w, lab, vertical=False):
    if vertical:
        rect(x - 14, y, 28, w, fill="#fff", stroke="#333", sw=3, rx=3)
        text(x + 24, y + w / 2 + 8, lab, 22, "bold")
    else:
        rect(x, y - 14, w, 28, fill="#fff", stroke="#333", sw=3, rx=3)
        text(x + w / 2, y - 22, lab, 22, "bold", "middle")


# 3B echo divider
ty = 3040
rect(40, ty, 760, 400, fill="#fcfcfc", stroke="#999", sw=2, rx=12)
text(60, ty + 40, "3B. HC-SR04 ECHO divider (in the box)", 25, "bold")
y0 = ty + 140
text(60, y0 + 8, "ECHO", 24, "bold", fill=C["ECHO"])
line(140, y0, 220, y0, C["ECHO"], 4)
resistor(220, y0, 120, "1.5 kOhm")
line(340, y0, 470, y0, C["ECHO"], 4)
circle(470, y0, 7, fill="#333")
line(470, y0, 560, y0, C["ECHO"], 4)
text(570, y0 - 2, "pin 18", 24, "bold")
text(570, y0 + 26, "(GPIO24) ~3.0 V", 20)
line(470, y0, 470, y0 + 50, "#333", 4)
resistor(470, y0 + 50, 110, "2.2 kOhm", vertical=True)
line(470, y0 + 160, 470, y0 + 200, "#222", 4)
text(470, y0 + 230, "pin 30 (GND)", 22, "bold", "middle")

# 3C fan driver
fx = 830
rect(fx, ty, 800, 400, fill="#fcfcfc", stroke="#999", sw=2, rx=12)
text(fx + 20, ty + 40, "3C. Fan driver (NPN: 2N2222 / S8050 / BC547)", 25, "bold")
bx, byy = fx + 430, ty + 250  # transistor centre
circle(bx, byy, 48, fill="#fff", stroke="#333", sw=3)
text(bx, byy + 8, "NPN", 20, "bold", "middle")
text(fx + 30, byy + 8, "pin 11", 24, "bold", fill=C["FAN"])
text(fx + 30, byy + 34, "(GPIO17)", 19)
line(fx + 125, byy, fx + 190, byy, C["FAN"], 4)
resistor(fx + 190, byy, 110, "1 kOhm")
line(fx + 300, byy, bx - 48, byy, C["FAN"], 4)
text(bx - 70, byy - 14, "B", 20, "bold")
# collector up to fan
line(bx + 20, byy - 44, bx + 20, ty + 190, "#333", 4)
text(bx + 30, byy - 54, "C", 20, "bold")
rect(bx - 40, ty + 120, 120, 70, fill="#fff3e0", stroke="#333", sw=3, rx=8)
text(bx + 20, ty + 165, "FAN", 24, "bold", "middle")
line(bx + 20, ty + 120, bx + 20, ty + 80, C["5V"], 4)
text(bx + 34, ty + 92, "Fan +  -> 5.1 V (XL4015 out)", 20, "bold", fill=C["5V"])
# diode
line(bx + 80, ty + 100, bx + 150, ty + 100, "#333", 3)
line(bx + 150, ty + 100, bx + 150, ty + 210, "#333", 3)
line(bx + 80, ty + 210, bx + 150, ty + 210, "#333", 3)
out.append(f'<polygon points="{bx+136},{ty+170} {bx+164},{ty+170} {bx+150},{ty+145}" fill="#333"/>')
line(bx + 134, ty + 142, bx + 166, ty + 142, "#333", 4)
text(bx + 172, ty + 150, "1N4148", 20, "bold")
text(bx + 172, ty + 174, "band to Fan +", 18)
line(bx + 20, ty + 210, bx + 80, ty + 210, "#333", 3)
line(bx + 80, ty + 100, bx + 20, ty + 100, "#333", 3)
# emitter down
line(bx + 20, byy + 44, bx + 20, ty + 360, "#222", 4)
text(bx + 30, byy + 64, "E", 20, "bold")
text(bx + 36, ty + 372, "XL4015 OUT- (GND)", 20, "bold")

# checklist
kx = 1660
rect(kx, ty, 780, 400, fill="#fff5f5", stroke="#b00020", sw=3, rx=12)
text(kx + 20, ty + 40, "BEFORE FIRST POWER-ON", 26, "bold", fill="#b00020")
for i, s in enumerate([
    "[ ] XL4015 output = 5.1 V, Pi NOT connected",
    "[ ] No short 5V-GND or 3V3-GND (multimeter)",
    "[ ] ECHO divider gives ~3.0 V at GPIO24 side",
    "[ ] Fuse fitted, switch OFF while connecting",
    "[ ] ToF boards labelled #1 LEFT / #2 RIGHT",
    "[ ] Heatsink on, fan blows across it, vents in box",
] + ([
    "AFTER MOUNTING: measure every angle with an",
    "inclinometer; do NOT reflash the SD card.",
] if REPORT else [
    "SEND BACK: wiring photos, side photo + measured",
    "angles, any changes. Do NOT reflash the SD card.",
])):
    text(kx + 24, ty + 90 + 38 * i, s, 21, "bold" if i >= 6 else "normal", fill="#b00020" if i >= 6 else "#222")

text(W / 2, H - 30, "SightWise FYP-2  |  FAST-NUCES Islamabad" + ("" if REPORT else "  |  If anything here cannot be done, call before changing it  -  especially angles and the two XSHUT wires."), 21, anchor="middle", fill="#555")
out.append("</svg>")

p = (Path(__file__).resolve().parents[2] / "report" / "figs" / "wiring_v3.svg") if REPORT \
    else Path(__file__).with_name("sightwise_wiring_v3.svg")
p.write_text("\n".join(out))
print(p)
