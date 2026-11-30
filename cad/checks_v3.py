"""CAD v3 (clip-on sensor bar, D39) digital validation. Same idea as checks_v2.py:

    python checks_v3.py            every check on the real design
    python checks_v3.py --prove    every check on a deliberately broken design (must be caught)

Checks: collisions, fit (3 glasses x medium head + small/large head), fov, wiring, printability,
plate, tolerances, mass. The printability/plate engines and the neck-unit placement are shared
with checks_v2.py.
"""
import math
import sys
from dataclasses import replace
from pathlib import Path

import cadquery as cq
import numpy as np
import trimesh

import clipbar as cb          # must come first: it sets the lower bar's constants in glasses.py
import anthro
import checks_v2 as c2
import glasses as g
import neck_unit as nu
from parts import FIT, M3_CLEAR, M3_TAP

OUT = Path("exports")
vol, to_mesh = c2.vol, c2.to_mesh
FOAM = 1.5
STOCK_FFC = 150.0      # the ribbon that came with the camera (user, 2026-11-30)
FFC_LEN, FFC_SLACK_MIN, NECK_TOP = c2.FFC_LEN, c2.FFC_SLACK_MIN, c2.NECK_TOP


# ======================================================================= 1
def collisions(mounts=None, shift=0.0):
    mounts = mounts or g.MOUNTS
    bar, cr, sb, ffc = cb.build_bar(), g.build_cradles(), g.sensor_bodies(), cb.ffc_solids()
    cover = cb.build_cover()
    probs = []
    for k, m in mounts.items():
        v = vol(cr[k], sb[k])
        if v > 0.5:
            probs.append(f"{k}: sensor body overlaps its own cradle by {v:.1f} mm³")
        a = m.a_min
        while a <= m.a_max + 1e-6:
            body = g.placed(cr[k].union(sb[k]), m, a).translate((shift, 0, 0))
            for name, solid, lim in (("the bar", bar, 1.0), ("the cover", cover, 0.5), ("the camera ribbon", ffc, 0.5)):
                v = vol(solid, body)
                if v > lim:
                    probs.append(f"{k} at {a:.0f}°: overlaps {name} by {v:.1f} mm³")
            a += 5
    for s, n in ((-1, "L"), (1, "R")):
        v = vol(bar, cb.build_clamp(s))
        if v > 0.5:
            probs.append(f"clamp {n} overlaps the bar by {v:.1f} mm³")
        pod, _ = cb.tof_pod_local()
        v = vol(pod, cb.tof_pod_board_local())
        if v > 0.3:
            probs.append(f"ToF board does not fit its pod ({v:.1f} mm³)")
    hp, hb = cb.hdmi_pod_local()
    v = vol(hp, hb)
    if v > 0.3:
        probs.append(f"HDMI adapter board does not fit its pod ({v:.1f} mm³)")
    v = vol(bar, cover)
    if v > 0.5:
        probs.append(f"cover overlaps the bar by {v:.1f} mm³")
    print(f"  tested {sum(int((m.a_max - m.a_min) / 5) + 1 for m in mounts.values())} cradle angles, 2 clamps, ToF pocket, cover")
    return probs


# ======================================================================= 2
ARM_AIR = 2.5   # assumption: glasses arms rest ON the ear and hang ~2-5 mm off the skin in front of it


def _arm_splay(fr, head, clear=ARM_AIR):
    """The user's glasses fit him: find the arm splay at which the arms clear the head by ARM_AIR."""
    skull = anthro.cranium(head)
    for sp in np.arange(0.0, 16.1, 1.0):
        gl = cb.glasses_solid(fr, sp)
        if vol(gl, skull) < 0.05 and gl.val().distance(skull.val()) >= clear:
            return float(sp)
    return None


def fit(cases=None, push=0.0):
    cases = cases or [(anthro.MEDIUM, fr) for fr in cb.FRAMES] + [(anthro.SMALL, cb.FRAMES[0]), (anthro.LARGE, cb.FRAMES[1])]
    probs = []
    for h, fr in cases:
        tag = f"{h.name} head + {fr.name}"
        head, cran = anthro.head_solid(h), anthro.cranium(h)
        # 1 clamp grips the rim: rim inside the channel, foam + screw take up the rest
        rim_y0, rim_y1 = cb.RIM_Y[0], cb.RIM_Y[0] + fr.rim_t
        room = (cb.CH[1] - cb.CH[0]) - fr.rim_t - FOAM
        if rim_y0 < cb.CH[0] + FOAM - 0.01 or rim_y1 > cb.CH[1] or fr.rim_w > cb.CH_DEPTH:
            probs.append(f"{tag}: rim ({fr.rim_t} x {fr.rim_w} mm at y {rim_y0}-{rim_y1}) does not fit the clamp channel")
            continue
        if room > 11.0:
            probs.append(f"{tag}: jaw screw would need {room:.1f} mm of travel (max 11 with an M3x20)")
        sp = _arm_splay(fr, h)
        if sp is None:
            probs.append(f"{tag}: the glasses model itself can't clear this head")
            continue
        asm = cb.assembly(fr, splay=sp)
        if push:                      # prove mode: shove the bar (and its clamps) backwards
            for n in ("bar", "cover", "clamp_L", "clamp_R", "cradle_hcsr04", "cradle_camera", "sensor_hcsr04", "sensor_camera"):
                asm[n] = asm[n].translate((0, -push, 0))
        gl = cb.glasses_solid(fr, sp)
        bar_parts = ["bar", "cover", "clamp_L", "clamp_R", "cradle_hcsr04", "cradle_camera", "sensor_hcsr04", "sensor_camera"]
        for n in bar_parts:
            if vol(asm[n], head) > 0.05:
                probs.append(f"{tag}: {n} hits the head")
        for n in ("clamp_L", "clamp_R"):
            if vol(asm[n], gl) > 0.5:
                probs.append(f"{tag}: {n} hits the glasses outside its channel")
        gap = asm["bar"].val().distance(cran.val())
        # pods on the arms: must clear the head; speaker slid to sit 22 mm in front of the ear canal
        for n in ("tofpod_L", "tofpod_R", "hdmipod_R"):
            if vol(asm[n], head) > 0.05:
                probs.append(f"{tag}: {n} hits the head")
        x_side = anthro.head_half_width(h, h.tragion_y)
        canal = np.array([x_side, h.tragion_y, h.ear_root_z - 28.0])
        _, (x_cup, (cy, cz)) = cb.speaker_pod_local()
        best = None
        for u in np.arange(40.0, 110.0, 1.0):
            (x, y, z), ang = cb.arm_pose(fr, 1, u, sp)
            a = math.radians(ang)
            p = np.array([x + (x_cup + 2) * math.cos(a) - cy * math.sin(a), y + (x_cup + 2) * math.sin(a) + cy * math.cos(a), z + cz])
            err = abs(p[1] - (h.tragion_y + 22.0))   # cup Ø23: 22 mm ahead keeps it off the tragus
            if best is None or err < best[0]:
                best = (err, u, p)
        _, u, p = best
        spk = cb.assembly(fr, splay=sp, spk_u=u)
        for n in ("spkpod_L", "spkpod_R"):
            if vol(spk[n], head) > 0.05:
                probs.append(f"{tag}: {n} hits the head at u = {u:.0f} mm")
        d = float(np.linalg.norm(p - canal))
        bar_z = cb.rim_top(fr) + cb.CLAMP_PLATE
        tof_yaw = cb.TOF_POD_YAW - sp
        if not 3.0 <= tof_yaw <= 20.0:
            probs.append(f"{tag}: ToF points {tof_yaw:.0f}° outward on the head (want 3-20°; 25° cone)")
        print(f"  {tag:34s} arms splay {sp:+.0f}°, bar bottom {bar_z:4.1f} mm above the eyes, forehead gap {gap:4.1f} mm,"
              f" jaw travel {room:3.1f} mm, ToF {tof_yaw:+.0f}° out, speaker {u:.0f} mm behind the hinge → {d:4.1f} mm from the canal")
        if not 1.0 <= gap <= 12.0:
            probs.append(f"{tag}: forehead gap {gap:.1f} mm outside 1-12 mm (brow foam range)")
        if not 8.0 <= d <= 30.0:
            probs.append(f"{tag}: speaker {d:.1f} mm from the ear canal (want 8-30)")
    return probs


# ======================================================================= 3
def fov(extra_blocker=None, fr=cb.FRAMES[0], max_dist=300.0):
    sp = _arm_splay(fr, anthro.MEDIUM) or 4.0
    asm = cb.assembly(fr, splay=sp)
    head = anthro.head_solid(anthro.MEDIUM)
    static = [asm[k] for k in ("bar", "cover", "clamp_L", "clamp_R", "tofpod_L", "tofpod_R", "spkpod_L", "spkpod_R", "hdmipod_R")]
    static += [cb.glasses_solid(fr, sp), head]
    if extra_blocker is not None:
        static.append(extra_blocker)
    smesh = trimesh.util.concatenate([to_mesh(s) for s in static])
    cr, sb = g.build_cradles(), g.sensor_bodies()
    dz = cb.rim_top(fr) + cb.CLAMP_PLATE
    probs = []

    def blocked(o, dirs, others, near=None):
        mesh = trimesh.util.concatenate([smesh] + [to_mesh(q) for q in others])
        locs, idx, _ = mesh.ray.intersects_location(np.repeat([o], len(dirs), 0), dirs, multiple_hits=False)
        lim = near or max_dist
        return sum(1 for p, k in zip(locs, idx) if np.linalg.norm(p - o) < lim)

    for k, m in g.MOUNTS.items():
        for a in sorted({m.a_min, m.a_start, m.a_max}):
            others = [cb.bar_to_head(g.placed(cr[k], m, a), fr)] + [
                cb.bar_to_head(g.placed(cr[o].union(sb[o]), g.MOUNTS[o], g.MOUNTS[o].a_start), fr) for o in g.MOUNTS if o != k]
            ols = [(0, m.face_y + 0.3, 0)] if k == "camera" else [(-13.5, m.face_y + 0.3, 0), (13.5, m.face_y + 0.3, 0)]
            dirs = c2._dirs(m.fov_v, m.fov_h, a)
            hits = sum(blocked(c2._rotx(np.array(ol, float), -a) + np.array([m.x, g.Y_P, g.Z_P + dz]), dirs, others) for ol in ols)
            print(f"  {k:7s} at {a:5.1f}°: {hits}/{len(dirs) * len(ols)} rays blocked")
            if hits:
                probs.append(f"{k} at {a:.0f}°: {hits} rays blocked")
    others = [cb.bar_to_head(g.placed(cr[o].union(sb[o]), g.MOUNTS[o], g.MOUNTS[o].a_start), fr) for o in g.MOUNTS]
    _, face = cb.tof_pod_local()
    for s, n in ((-1, "L"), (1, "R")):
        (x, y, z), ang = cb.arm_pose(fr, s, cb.TOF_U, sp)
        fx = s * face[0]
        a = math.radians(ang)
        o = np.array([x + fx * math.cos(a) - face[1] * math.sin(a), y + fx * math.sin(a) + face[1] * math.cos(a), z + face[2]])
        yaw = s * cb.TOF_POD_YAW - ang
        o = o + 0.3 * np.array([math.sin(math.radians(yaw)), math.cos(math.radians(yaw)), 0])
        hits = blocked(o, c2._dirs(25.0, 25.0, 0.0, yaw=yaw), others)
        print(f"  ToF {n}   yaw {yaw:+.0f}°: {hits}/49 rays blocked")
        if hits:
            probs.append(f"ToF {n}: {hits} rays blocked")
    m = g.MOUNTS["hcsr04"]
    for x in (-13.5, 13.5):
        o = c2._rotx(np.array([x, m.face_y + 0.3, 0.0]), -m.a_start) + np.array([m.x, g.Y_P, g.Z_P + dz])
        near = blocked(o, c2._dirs(30.0, 30.0, m.a_start, n=9), [], near=40.0)
        if near:
            probs.append(f"HC-SR04 can at x={x:+.1f}: {near} beam rays hit a surface within 40 mm (false echoes)")
    return probs


# ======================================================================= 4
def wiring(neck_drop=0.0, fr=cb.FRAMES[0], verbose=True):
    h = anthro.MEDIUM
    sp = _arm_splay(fr, h) or 4.0
    dz = cb.rim_top(fr) + cb.CLAMP_PLATE
    top_z = NECK_TOP - neck_drop
    poly = lambda *pts: sum(float(np.linalg.norm(np.array(b) - np.array(a))) for a, b in zip(pts, pts[1:]))
    side_x = lambda s, y, extra: s * (anthro.head_half_width(h, y) + extra)
    behind_ear = lambda s: np.array([side_x(s, h.tragion_y - 30, 4), h.tragion_y - 30, h.ear_root_z - 45])
    above_ear = lambda s: np.array([side_x(s, h.tragion_y, 6), h.tragion_y, h.ear_root_z + 8])
    rows, probs = [], []
    cam = g.MOUNTS["camera"]
    in_bar = ((g.Z_P - 14.5) - g.BOT) + (g.Y_P - 18.0) + 16.0 + (cb.X_MID + cb.LOOP[0] - cam.x)
    exit_r = np.array([cb.X_MID + cb.LOOP[0] + 2, 17.8, g.BOT + 8.5 + dz])
    cx, _ = nu.pi_to_xz(*nu.CSI_UV)
    slot = c2.neck_place((cx, nu.D, nu.FFC_Z), top_z)
    over_top = c2.neck_place((cx - 25.0, nu.D + 2.0, nu.H + nu.LID), top_z)
    side_r = np.array([side_x(1, 0.0, 8), 0.0, exit_r[2]])
    free = poly(exit_r, side_r, above_ear(1), behind_ear(1), over_top, slot)
    inside = nu.D - (nu.Y_IN0 + nu.STANDOFF + nu.PI4.t + 4.0)
    total = in_bar + free + inside
    slack = FFC_LEN - total
    rows.append(("Camera FFC", f"in bar {in_bar:.0f} + bar end → beside the head → above/behind the ear → nape {free:.0f} + in neck unit {inside:.0f}",
                 total, f"slack {slack:+.0f} mm (need ≥ {FFC_SLACK_MIN:.0f})"))
    if slack < FFC_SLACK_MIN:
        probs.append(f"camera FFC needs {total:.0f} of {FFC_LEN:.0f} mm: slack {slack:.0f} < {FFC_SLACK_MIN:.0f}")
    # backup route: the stock 15 cm ribbon only has to reach the CSI-HDMI adapter pod on the right arm
    (ax, ay, az), _ = cb.arm_pose(fr, 1, cb.HDMI_U + 2.0, sp)
    to_pod = in_bar + 1.25 * poly(exit_r, np.array([ax + 8.0, ay, az])) + 8.0   # x1.25: the twist + drop
    rows.append(("Stock FFC → HDMI pod", "backup route: in bar + bar end → adapter pod on the right arm",
                 to_pod, f"15 cm ribbon, slack {STOCK_FFC - to_pod:+.0f} mm (need ≥ 15)"))
    if STOCK_FFC - to_pod < 15.0:
        probs.append(f"stock 15 cm FFC can't reach the HDMI adapter pod: needs {to_pod:.0f} mm")
    hole = c2.neck_place((nu.X_IN + nu.WALL, nu.HARNESS_YZ[0], nu.HARNESS_YZ[1]), top_z)
    exit_l = np.array([-(cb.X_MID - 2), 22.0, cb.Z_HI + 2.5 + dz])
    to_neck = poly(exit_l, np.array([side_x(-1, 0.0, 8), 0.0, exit_l[2]]), above_ear(-1), behind_ear(-1), hole)
    duct_l = np.array([-(cb.X_MID - 2), 22.0, cb.Z_HI + 2.5 + dz])
    for name, p in (("HC-SR04", np.array([g.X_HC, g.Y_P, cb.Z_HI + dz])),):
        rows.append((f"{name} wires", "sensor → duct → left end → beside the head → nape", poly(p, duct_l) + to_neck, ""))
    for s, n in ((1, "R"), (-1, "L")):
        (x, y, z), _ = cb.arm_pose(fr, s, cb.TOF_U, sp)
        pod = np.array([x + s * 8, y, z + 18])
        end = np.array([s * (cb.X_MID + 2), 22.0, cb.Z_HI + 2.5 + dz])
        L = poly(pod, end) + (poly(end, duct_l) if s > 0 else 0.0) + to_neck
        rows.append((f"ToF {n} wires", "pod → bar end → duct → left end → nape", L, ""))
    for s, n in ((1, "R"), (-1, "L")):
        (x, y, z), _ = cb.arm_pose(fr, s, cb.SPK_U, sp)
        p = np.array([x, y, z])
        if s < 0:
            L = poly(p, above_ear(-1), behind_ear(-1), hole)
            how = "pod → along the arm → behind the ear → harness at the neck"
        else:
            L = poly(p, above_ear(1), behind_ear(1), over_top, slot) + 90.0
            how = "pod → behind the ear with the FFC → round the neck unit to the +X hole"
        rows.append((f"{n} speaker pair", how, L, ""))
    if verbose:
        print(f"  bar bottom {dz:.1f} mm above the eyes; neck unit top {top_z:.0f} mm below eye level")
        for name, how, L, note in rows:
            cut = (STOCK_FFC if "Stock" in name else FFC_LEN) if "FFC" in name else math.ceil(L * 1.15 / 50.0) * 50
            print(f"  {name:18s} {L:5.0f} mm  (cut {cut:.0f})  {how}  {note}")
    wiring.rows = rows
    return probs


# ======================================================================= 5-6
def all_parts():
    pp = cb.print_parts()
    pp["neck_housing"] = nu.build_housing()
    lid = nu.build_lid()
    pp["neck_lid"] = lid.translate((0, 0, -lid.val().BoundingBox().zmin))
    return pp


def printability(parts=None, verbose=True):
    return c2.printability(parts if parts is not None else all_parts(), verbose=verbose)


def plate(parts=None, bed=c2.BED):
    probs = c2.plate(parts if parts is not None else all_parts(), bed=bed)
    plate.placed = c2.plate.placed
    return probs


# ======================================================================= 7
def tolerances(fit_=FIT, shift=0.0):
    probs = []
    for name, val, lo, hi in (("board pocket gap (FIT, per side)", fit_, 0.3, 0.8), ("M3 clearance hole", M3_CLEAR, 3.3, 3.6),
                              ("M3 self-tap hole", M3_TAP, 2.6, 2.9), ("peg slot clearance (per side)", 0.2, 0.15, 0.4),
                              ("arm slot vs 5 x 9 mm arm (per side)", (cb.SLOT_W - 5.0) / 2, 0.2, 2.0)):
        ok = lo <= val <= hi
        print(f"  {name:38s} {val:5.2f} mm  (FDM range {lo}-{hi})  {'OK' if ok else 'OUT OF RANGE'}")
        if not ok:
            probs.append(f"{name} = {val} mm, want {lo}-{hi}")
    bar, cr = cb.build_bar(), g.build_cradles()
    for k, m in g.MOUNTS.items():
        c = g.placed(cr[k], m, m.a_start).translate((shift, 0, 0))
        d = bar.val().distance(c.val()) if vol(bar, c) < 0.05 else 0.0
        print(f"  {k:7s} cradle ↔ bar, closest point          {d:5.2f} mm  (want ≥ 0.15)")
        if d < 0.15:
            probs.append(f"{k} cradle only {d:.2f} mm from the bar")
    return probs


# ======================================================================= 8
COMPONENTS = {"HC-SR04": 8.5, "Camera Module 3": 4.0, "2x VL53L0X": 2.0, "2x speaker": 6.0, "screws": 5.0,
              "wires + FFC on the head": 6.0, "foam": 2.0}


def mass():
    pp = cb.print_parts()
    printed = sum(s.val().Volume() for s in pp.values()) * c2.PLA * c2.FILL
    comp = sum(COMPONENTS.values())
    total = printed + comp
    on_glasses = printed - sum(pp[k].val().Volume() for k in pp if k.startswith(("tofpod", "spkpod"))) * c2.PLA * c2.FILL
    print(f"  printed {printed:.0f} g + parts {comp:.0f} g = {total:.0f} g added to your glasses "
          f"(v2 full frame: 116 g); the bar alone ≈ {on_glasses + 14.5:.0f} g, carried by the band + brow foam")
    mass.total = total
    return []


CHECKS = {"collisions": collisions, "fit": fit, "fov": fov, "wiring": wiring, "printability": printability,
          "plate": plate, "tolerances": tolerances, "mass": mass}


def prove():
    blocker = cq.Workplane("XY").box(30, 4, 30).translate((g.X_CAM, g.Y_P + 25, g.Z_P + cb.rim_top(cb.FRAMES[0]) + cb.CLAMP_PLATE - 10))
    slab = (cq.Workplane("XY").box(20, 20, 4).translate((10, 10, 2)).union(cq.Workplane("XY").box(4, 4, 30).translate((2, 2, 15)))
            .union(cq.Workplane("XY").box(40, 40, 3).translate((22, 22, 31.5))))
    thin = cq.Workplane("XY").box(40, 0.6, 20).translate((20, 0.3, 10)).union(cq.Workplane("XY").box(40, 10, 2).translate((20, 5, 1)))
    bad = dict(g.MOUNTS); bad["camera"] = replace(g.MOUNTS["camera"], a_max=60)
    chunky = cb.Frame("12 mm thick rim", 52, 18, 140, 40, 5, 12.0, 4, 7)
    cases = [
        ("collisions", lambda: collisions(mounts=bad), "camera tilted to 60°"),
        ("collisions", lambda: collisions(shift=3.0), "cradles moved 3 mm sideways"),
        ("fit", lambda: fit([(anthro.MEDIUM, chunky)]), "glasses with a 12 mm thick rim"),
        ("fit", lambda: fit([(anthro.MEDIUM, cb.FRAMES[0])], push=12.0), "bar pushed 12 mm back into the forehead"),
        ("fov", lambda: fov(extra_blocker=blocker), "a plate 25 mm in front of the camera"),
        ("wiring", lambda: wiring(neck_drop=80.0, verbose=False), "neck unit 8 cm lower"),
        ("printability", lambda: printability({"shelf_on_post": slab}, verbose=False), "40 mm shelf with no support"),
        ("printability", lambda: printability({"thin_wall": thin}, verbose=False), "0.6 mm wall"),
        ("plate", lambda: plate(bed=100.0), "100 mm bed"),
        ("tolerances", lambda: tolerances(fit_=0.1), "0.1 mm board gap"),
        ("tolerances", lambda: tolerances(shift=0.5), "cradle 0.5 mm off centre"),
    ]
    ok = True
    for name, fn, what in cases:
        probs = fn()
        ok &= bool(probs)
        print(f"[{'CAUGHT' if probs else 'MISSED'}] {name:12s} broken by: {what}" + (f"  → {probs[0]}" if probs else ""))
    return 0 if ok else 1


def main(only=None):
    total = []
    for name, fn in CHECKS.items():
        if only and name not in only:
            continue
        print(f"\n== {name} ==")
        probs = fn()
        if name == "plate":
            pl = None
            for _, s, _ in plate.placed:
                pl = s if pl is None else pl.add(s.vals())
            cq.exporters.export(pl, str(OUT / "v3_plate_all_parts.stl"))
        print("  RESULT:", "OK" if not probs else f"{len(probs)} problem(s)")
        for p in probs:
            print("   -", p)
        total += probs
    print("\nneck unit fit:", "OK" if not nu.fit_report(nu.build_housing()) else "PROBLEM")
    print(f"\nTOTAL: {'ALL CHECKS PASS' if not total else f'{len(total)} problem(s)'}")
    return 1 if total else 0


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    sys.exit(prove() if "--prove" in sys.argv else main([a for a in sys.argv[1:] if not a.startswith("-")]))
