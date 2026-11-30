"""Preview renders for CAD v2: glasses on the head, the print plate, the neck unit, FOV side view.

    python render_v2.py            all sheets into exports/
"""
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import render as r

GREY, BLUE, GREEN, SKIN, ORANGE = (0.80, 0.82, 0.86), (0.35, 0.55, 0.95), (0.30, 0.70, 0.40), (0.93, 0.80, 0.70), (0.95, 0.65, 0.35)
OUT = Path("exports")


def glasses():
    import anthro, glasses as g
    asm = g.assembly()
    col = {"frame": GREY, "saddle": ORANGE}
    parts = [(s, col.get(n, BLUE if n.startswith(("cradle", "temple")) else GREEN)) for n, s in asm.items()]
    r.sheet(parts, [(15, -60, "front-left"), (10, -120, "front-right"), (90, -90, "top"), (0, 0, "side (wearer's right)")],
            OUT / "v2_glasses_views.png", "SightWise v2 glasses: grey frame, blue holders + temples + speaker pods, green sensors, orange saddle M")
    front = [(asm["frame"], GREY)] + [(asm[k], GREEN) for k in asm if k.startswith(("sensor", "tof"))] + \
            [(asm[k], BLUE) for k in asm if k.startswith("cradle")] + [(asm["saddle"], ORANGE)]
    r.sheet(front, [(5, 90, "front"), (35, 70, "front, from above"), (50, -90, "from behind/above (duct, FFC tunnel)")],
            OUT / "v2_frame_closeup.png", "Brow-bar frame: HC-SR04 (left), camera (right of the nose), fixed ToF pockets at the ends")
    head = anthro.head_solid(anthro.MEDIUM)
    r.sheet([(head, SKIN)] + parts, [(15, -50, "front-left"), (0, 0, "side"), (90, -90, "top")],
            OUT / "v2_glasses_on_head.png", "On the medium head model (saddle M, temples splayed 10°)")


def plate():
    import checks_v2 as c
    c.plate()
    parts = [(s, ORANGE if "neck" in n else BLUE) for n, s, _ in c.plate.placed]
    r.sheet(parts, [(90, -90, "top view of the 256 x 256 bed"), (30, -60, "perspective")], OUT / "v2_plate.png",
            "Single print: all 12 parts on one bed (blue = glasses, orange = neck unit)")


def neck():
    import neck_unit as nu
    housing, lid = nu.build_housing(), nu.build_lid()
    env = [(s, GREEN if n == "pi4" else (0.9, 0.3, 0.3) if n == "ffc" else ORANGE) for n, s in nu.envelopes().items()]
    r.sheet([(housing, GREY)] + env, [(20, -60, "outer side"), (20, 120, "neck side"), (90, -90, "top, lid off")],
            OUT / "v2_neck_unit_inside.png", "Neck unit, lid off: every part's envelope (green Pi, red camera FFC)")
    r.sheet([(housing, GREY), (lid, (0.70, 0.74, 0.80))], [(20, -60, "outer side: fan, FFC slot below it"),
            (20, 30, "+X (wearer's left): harness hole, switch, button"), (20, 200, "-X: Pi ports")],
            OUT / "v2_neck_unit_views.png", "Neck unit, closed (hangs on a cord, top edge at the nape hairline)")


def fov_side():
    import anthro, glasses as g
    h = anthro.SENSOR_HEIGHT / 1000
    fig, ax = plt.subplots(figsize=(11, 4.2), dpi=120)
    ax.axhline(0, color="k", lw=1)
    ax.plot([0, 0], [0, anthro.STATURE / 1000], color="0.6", lw=6, solid_capstyle="round")
    specs = [("camera", g.MOUNTS["camera"].a_start, 41.0, 4.0, "tab:green"),
             ("HC-SR04", g.MOUNTS["hcsr04"].a_start, 30.0, 4.0, "tab:blue"),
             ("ToF (side, level)", 0.0, 25.0, 1.2, "tab:orange")]
    for name, tilt, fov, rng, col in specs:
        lo, hi = -(tilt + fov / 2), -(tilt - fov / 2)
        xs, ys = [0], [h]
        for a in (lo, hi):
            t = math.radians(a)
            d = rng if a >= 0 or h / -math.tan(t) > rng else h / -math.tan(t)
            xs.append(d if a >= 0 or h / -math.tan(t) > rng else d)
            ys.append(h + d * math.tan(t) if not (a < 0 and h / -math.tan(t) <= rng) else 0.0)
        ax.fill([0, xs[1], rng, xs[2]], [h, ys[1], h + rng * math.tan(math.radians((lo + hi) / 2)), ys[2]], color=col, alpha=0.18)
        for a in (lo, hi):
            t = math.radians(a)
            ground = h / -math.tan(t) if a < 0 else float("inf")
            d = min(rng, ground)
            ax.plot([0, d], [h, h + d * math.tan(t)], color=col, lw=1.5)
        g_d = h / math.tan(math.radians(tilt + fov / 2)) if tilt + fov / 2 > 0 else float("inf")
        ax.text(rng + 0.05, h + rng * math.tan(math.radians(-tilt)) , f"{name}: {tilt:.0f}° down, {fov:.0f}° FOV"
                + (f"\nground visible from {g_d:.2f} m" if g_d < 6 else ""), color=col, fontsize=8, va="center")
    ax.set_xlim(-0.3, 6.0); ax.set_ylim(0, 2.0); ax.set_aspect("equal")
    ax.set_xlabel("distance ahead (m)"); ax.set_ylabel("height (m)")
    ax.set_title(f"Side view, user 1.70 m: sensor row at {h:.2f} m (eye height 0.932 x stature + 20 mm)")
    fig.tight_layout(); fig.savefig(OUT / "v2_fov_side.png"); plt.close(fig)


if __name__ == "__main__":
    for f in (glasses, plate, neck, fov_side):
        f()


def clipbar(fr_index=1):
    import anthro, clipbar as cb
    fr = cb.FRAMES[fr_index]
    asm = cb.assembly(fr)
    col = {"bar": (0.20, 0.22, 0.25), "cover": (0.28, 0.30, 0.34)}
    parts = [(s, col.get(n, (0.45, 0.47, 0.52) if n.startswith(("clamp", "tofpod", "spkpod", "cradle")) else GREEN))
             for n, s in asm.items()]
    glasses = (cb.glasses_solid(fr), (0.55, 0.35, 0.25))
    r.sheet(parts + [glasses], [(10, 115, "front-left"), (5, 90, "front"), (20, 40, "front-right"), (0, 0, "side")],
            OUT / "v3_clipbar_views.png", f"Clip-on sensor bar on your glasses ({fr.name}, brown); HDMI-adapter pod on the right arm is optional")
    head = anthro.head_solid(anthro.MEDIUM)
    r.sheet([(head, SKIN), glasses] + parts, [(10, 120, "front-left"), (0, 0, "side"), (90, -90, "top")],
            OUT / "v3_clipbar_on_head.png", "On the medium head model")


def clipbar_closeup():
    import clipbar as cb, glasses as g
    fr = cb.FRAMES[0]
    asm = cb.assembly(fr)
    dark, grey = (0.20, 0.22, 0.25), (0.45, 0.47, 0.52)
    bar = [(asm["bar"], dark), (asm["cover"], (0.28, 0.30, 0.34)), (asm["clamp_L"], grey), (asm["clamp_R"], grey)]
    bar += [(asm[k], GREEN) for k in ("sensor_hcsr04", "sensor_camera")] + [(asm[k], grey) for k in ("cradle_hcsr04", "cradle_camera")]
    r.sheet(bar, [(8, 90, "front"), (28, 115, "front-left, from above"), (-30, 100, "from below: the two rim clamps")],
            OUT / "v3_bar_closeup.png", "Sensor bar 112 x 38 mm incl. band loops (dark = bar + cover, grey = holders/clamps)")
    pods = cb.tof_pod_local()[0].translate((-25, 0, 0)), cb.speaker_pod_local()[0].translate((25, 0, 0))
    r.sheet([(pods[0], grey), (pods[1], grey)], [(20, 60, "ToF pod (left) and speaker pod (right)"), (20, -120, "from the head side")],
            OUT / "v3_pods.png", "Temple-arm pods: slot for the arm + M3 set screw + foam")
