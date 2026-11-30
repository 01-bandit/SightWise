"""Digital validation of the current SightWise design (frame part + pods + neck unit), BEFORE the one print.

    python checks.py               every check on the real design
    python checks.py <name> ...    only some checks (boards fit fov wiring printability plate tolerances mass)
    python checks.py --prove       every check on a deliberately BROKEN design: each must report it

  boards        every board fits its pocket/housing (HC-SR04 clones with 25/26/27 mm pitch, tilted ±4°
                on the shims; camera tilted ±4°; both ToF boards; covers don't hit boards)
  fit           part sat on 3 frame sizes and 3 heads: rim fits the channel, nothing hits the head or
                the glasses, forehead gap, speaker pods clear the head and sit near the ear canal
  fov           rays across every sensor's field of view hit nothing; HC-SR04 near-field (false echoes)
  wiring        camera ribbon + harness lengths along the real route; slack for head turning
  printability  watertight, one body, on the bed, overhangs/bridges, wall thickness, bed contact
  plate         every printed part on one 256 x 256 mm bed
  tolerances    clearance parameters vs FDM minimums + measured board-to-wall gaps
  mass          what the glasses carry
"""
import math
import sys
from pathlib import Path

import cadquery as cq
import numpy as np
import trimesh

import anthro
import checklib as cl
import frame as f
import neck_unit as nu
from parts import CAM3_FOV, FIT, HCSR04_CAN_PITCH, M2_TAP, M3_CLEAR, M3_TAP

OUT = Path("exports")
vol, to_mesh = cl.vol, cl.to_mesh
FFC_LEN, STOCK_FFC, FFC_SLACK_MIN = 500.0, 150.0, 60.0
NECK_TOP = -78.0          # neck unit top edge at the nape hairline (mm below eye level)
FOAM_MAX = 7.0            # rim channel slack that foam strips can take up (up to 3 layers of 2-3 mm EVA)
ARM_AIR = 2.5             # glasses arms hang ~2-5 mm off the skin in front of the ear (assumption)


# ======================================================================= 1
def boards(pitches=(25.0, HCSR04_CAN_PITCH, 27.0), tilt_range=4.0, cam_shift=0.0):
    probs = []
    hc, cam = f.hc_housing_local(), f.cam_housing_local()
    ix, iz, pcb_front, back_in = f.hc_dims()
    # a shim strip under the TOP pads pushes the top back (board turns about the bottom pads) and vice versa
    top_line, bot_line = (pcb_front, iz - 1.0), (pcb_front, -iz + 1.0)
    for p in pitches:
        for a, (y0, z0), sign in ((0.0, bot_line, 1), (tilt_range, bot_line, 1), (tilt_range, top_line, -1)):
            b = f.hc_board_local(p).rotate((0, y0, z0), (1, y0, z0), sign * a)
            v = vol(hc, b)
            if v > 0.3:
                probs.append(f"HC-SR04 (pitch {p:.0f} mm, shim {sign * a:+.0f}°) hits its housing ({v:.1f} mm³)")
    # camera: washers on the standoffs push the board back by 1.0 (thinnest) + up to 0.9 on one row
    from parts import CAM3, CAM3_LENS_XY
    lz = CAM3_LENS_XY[1]
    z_hi, z_lo = CAM3.holes[0][1] - lz, CAM3.holes[2][1] - lz
    cpf = -f.WALL - 3.0
    for a, z0, sign in ((0.0, z_hi, 1), (tilt_range, z_hi, -1), (tilt_range, z_lo, 1)):
        b = f.cam_board_local().translate((cam_shift, -1.1, 0)).rotate((0, cpf - 1.1, z0), (1, cpf - 1.1, z0), sign * a)
        v = vol(cam, b)
        if v > 0.3:
            probs.append(f"camera (washers {sign * a:+.0f}°) hits its housing ({v:.1f} mm³)")
    if vol(f.hc_cover(), f.hc_board_local()) > 0.3 or vol(f.cam_cover(), f.cam_board_local()) > 0.3:
        probs.append("a back cover presses on its board")
    if vol(f.hc_cover(), hc) > 0.5 or vol(f.cam_cover(), cam) > 0.5:
        probs.append("a back cover does not fit its housing")
    part = f.build_part()
    rt = f.rim_top(f.FRAMES[0])
    for s, n in ((-1, "L"), (1, "R")):
        v = vol(part, f.tof_place(f.tof_board_local(), s, rt))
        if v > 0.3:
            probs.append(f"ToF {n} board hits its pocket ({v:.1f} mm³)")
    print(f"  HC-SR04 at pitch {', '.join(f'{p:.0f}' for p in pitches)} mm x shims -{tilt_range:.0f}/0/+{tilt_range:.0f}°, camera x washers, 2 ToF pockets, 2 covers")
    return probs


# ======================================================================= 2
def _arm_splay(fr, head):
    skull = anthro.cranium(head)
    for sp in np.arange(0.0, 16.1, 1.0):
        gl = f.glasses_solid(fr, sp)
        if vol(gl, skull) < 0.05 and gl.val().distance(skull.val()) >= ARM_AIR:
            return float(sp)
    return None


def fit(cases=None, push=0.0):
    cases = cases or [(anthro.MEDIUM, fr) for fr in f.FRAMES] + [(anthro.SMALL, f.FRAMES[0]), (anthro.LARGE, f.FRAMES[0])]
    probs = []
    for h, fr in cases:
        tag = f"{h.name} head + {fr.name}"
        head, cran = anthro.head_solid(h), anthro.cranium(h)
        room = (f.CH[1] - f.CH[0]) - fr.rim_t
        if room < 0 or room > FOAM_MAX or fr.rim_w > 30:
            probs.append(f"{tag}: rim {fr.rim_t} mm thick in a {f.CH[1] - f.CH[0]:.0f} mm channel (foam can take up 0-{FOAM_MAX:.0f} mm)")
            continue
        sp = _arm_splay(fr, h)
        if sp is None:
            probs.append(f"{tag}: the glasses model itself can't clear this head")
            continue
        a = f.assembly(fr, splay=sp)
        part = a["part"].translate((0, -push, 0))
        gl = f.glasses_solid(fr, sp)
        for n, s in (("frame part", part), ("HC cover", a["hc_cover"]), ("camera cover", a["cam_cover"])):
            if vol(s, head) > 0.05:
                probs.append(f"{tag}: {n} hits the head")
            if vol(s, gl) > 0.5:
                probs.append(f"{tag}: {n} hits the glasses frame")
        gap = part.val().distance(cran.val())
        x_side = anthro.head_half_width(h, h.tragion_y)
        canal = np.array([x_side, h.tragion_y, h.ear_root_z - 28.0])
        _, (x_cup, (cy, cz)) = f.speaker_pod_local()
        best = None
        for u in np.arange(40.0, 110.0, 1.0):
            (x, y, z), ang = f.arm_pose(fr, 1, u, sp)
            r = math.radians(ang)
            p = np.array([x + (x_cup + 2) * math.cos(r) - cy * math.sin(r), y + (x_cup + 2) * math.sin(r) + cy * math.cos(r), z + cz])
            err = abs(p[1] - (h.tragion_y + 22.0))
            if best is None or err < best[0]:
                best = (err, u, p)
        _, u, p = best
        spk = f.assembly(fr, splay=sp, spk_u=u)
        for n in ("spkpod_L", "spkpod_R"):
            if vol(spk[n], head) > 0.05:
                probs.append(f"{tag}: {n} hits the head")
        d = float(np.linalg.norm(p - canal))
        print(f"  {tag:38s} arms {sp:+.0f}°, rim channel slack {room:3.1f} mm, forehead gap {gap:4.1f} mm,"
              f" speaker {u:.0f} mm behind the hinge → {d:4.1f} mm from the canal")
        if not 1.0 <= gap <= 12.0:
            probs.append(f"{tag}: forehead gap {gap:.1f} mm outside 1-12 mm")
        if not 8.0 <= d <= 30.0:
            probs.append(f"{tag}: speaker {d:.1f} mm from the ear canal (want 8-30)")
    return probs


# ======================================================================= 3
def fov(extra_blocker=None, fr=f.FRAMES[0], max_dist=300.0):
    sp = _arm_splay(fr, anthro.MEDIUM) or 4.0
    a = f.assembly(fr, splay=sp)
    rt = f.rim_top(fr)
    static = [a[k] for k in ("part", "hc_cover", "cam_cover", "spkpod_L", "spkpod_R", "hc_board", "cam_board")]
    static += [f.glasses_solid(fr, sp), anthro.head_solid(anthro.MEDIUM)]
    if extra_blocker is not None:
        static.append(extra_blocker)
    mesh = trimesh.util.concatenate([to_mesh(s) for s in static])
    probs = []

    def hits(o, dirs, near=None):
        locs, idx, _ = mesh.ray.intersects_location(np.repeat([o], len(dirs), 0), dirs, multiple_hits=False)
        lim = near or max_dist
        return sum(1 for q, k in zip(locs, idx) if np.linalg.norm(q - o) < lim)

    def world(local, tilt, origin_xy, z0):
        p = cl._rotx(np.array(local, float), -tilt)
        return p + np.array([origin_xy[0], origin_xy[1], z0])

    _, _, _, cz1, cpf, _ = f.cam_dims()
    cam_z0 = rt - f.LIP - cz1 - f.WALL + 2.0
    for t in (f.CAM_TILT - 4, f.CAM_TILT, f.CAM_TILT + 4):
        o = world((0, cpf + 10.5 + 0.3, 0), f.CAM_TILT, f.CAM_ORIGIN, cam_z0)
        n = hits(o, cl._dirs(CAM3_FOV[1], CAM3_FOV[0], t))
        print(f"  camera  at {t:4.0f}°: {n}/49 rays blocked")
        if n:
            probs.append(f"camera at {t:.0f}°: {n} rays blocked")
    ix, iz, pcb_front, _ = f.hc_dims()
    hc_z0 = rt - f.LIP - iz - f.WALL + 2.0
    for t in (f.HC_TILT - 4, f.HC_TILT, f.HC_TILT + 4):
        n = 0
        for x in (-HCSR04_CAN_PITCH / 2, HCSR04_CAN_PITCH / 2):
            o = world((x, pcb_front + 12.0 + 0.3, 0), f.HC_TILT, f.HC_ORIGIN, hc_z0)
            n += hits(o, cl._dirs(30.0, 30.0, t))
        print(f"  HC-SR04 at {t:4.0f}°: {n}/98 rays blocked")
        if n:
            probs.append(f"HC-SR04 at {t:.0f}°: {n} rays blocked")
    for x in (-HCSR04_CAN_PITCH / 2, HCSR04_CAN_PITCH / 2):
        o = world((x, pcb_front + 12.0 + 0.3, 0), f.HC_TILT, f.HC_ORIGIN, hc_z0)
        near = hits(o, cl._dirs(30.0, 30.0, f.HC_TILT, n=9), near=40.0)
        if near:
            probs.append(f"HC-SR04 can x={x:+.0f}: {near} beam rays hit a surface within 40 mm (false echoes)")
    for s, n_ in ((-1, "L"), (1, "R")):
        yaw = s * f.TOF_YAW
        # rays start AT the chip, behind the window, so the window itself is tested
        fwd = np.array([math.sin(math.radians(yaw)), math.cos(math.radians(yaw)), 0])
        o = np.array([s * f.TOF_X, f.TOF_Y, rt + f.TOF_ZC]) + (f.TOF_CHIP_Y + 0.05) * fwd
        n = hits(o, cl._dirs(25.0, 25.0, 0.0, yaw=yaw))
        print(f"  ToF {n_}   yaw {yaw:+.0f}°: {n}/49 rays blocked")
        if n:
            probs.append(f"ToF {n_}: {n} rays blocked")
    return probs


# ======================================================================= 4
def wiring(neck_drop=0.0, fr=f.FRAMES[0], verbose=True):
    h = anthro.MEDIUM
    sp = _arm_splay(fr, h) or 4.0
    rt = f.rim_top(fr)
    top_z = NECK_TOP - neck_drop
    poly = lambda *pts: sum(float(np.linalg.norm(np.array(b) - np.array(a))) for a, b in zip(pts, pts[1:]))
    side = lambda s, y, extra: s * (anthro.head_half_width(h, y) + extra)
    above_ear = lambda s: np.array([side(s, h.tragion_y, 6), h.tragion_y, h.ear_root_z + 8])
    behind_ear = lambda s: np.array([side(s, h.tragion_y - 30, 4), h.tragion_y - 30, h.ear_root_z - 45])
    rows, probs = [], []
    # camera ribbon: out of the housing bottom, round the outer corner to the hinge, along the arm, behind the ear
    _, _, cz0, cz1, _, _ = f.cam_dims()
    cam_bottom = np.array([f.CAM_ORIGIN[0], f.CAM_ORIGIN[1] - 6.0, rt - f.LIP - cz1 - f.WALL + 2.0 + cz0])
    (hx, hy, hz), _ = f.arm_pose(fr, 1, 0.0, sp)
    hinge = np.array([hx + 3.0, hy + 4.0, hz])
    (ax, ay, az), _ = f.arm_pose(fr, 1, 80.0, sp)
    cx, _ = nu.pi_to_xz(*nu.CSI_UV)
    slot = cl.neck_place((cx, nu.D, nu.FFC_Z), top_z)
    over_top = cl.neck_place((cx - 25.0, nu.D + 2.0, nu.H + nu.LID), top_z)
    inside = nu.D - (nu.Y_IN0 + nu.STANDOFF + nu.PI4.t + 4.0)
    head_part = poly(cam_bottom, hinge, np.array([ax + 3, ay, az]))
    total = 16.0 + head_part + poly(np.array([ax + 3, ay, az]), behind_ear(1), over_top, slot) + inside   # 16: one 45° fold
    slack = FFC_LEN - total
    rows.append(("Camera FFC", "camera → right hinge → along the arm → behind the ear → nape", total,
                 f"50 cm ribbon, slack {slack:+.0f} mm (need ≥ {FFC_SLACK_MIN:.0f})"))
    if slack < FFC_SLACK_MIN:
        probs.append(f"camera FFC needs {total:.0f} of {FFC_LEN:.0f} mm: slack {slack:.0f} < {FFC_SLACK_MIN:.0f}")
    reach = 16.0 + head_part
    rows.append(("Stock 15 cm FFC", "backup: camera → hinge → 80 mm along the arm (CSI-HDMI adapter there)", reach,
                 f"slack {STOCK_FFC - reach:+.0f} mm"))
    if STOCK_FFC - reach < 15.0:
        probs.append(f"stock 15 cm FFC can't reach an adapter 80 mm along the arm (needs {reach:.0f} mm)")
    # one harness out of the left end: 11 sensor wires (+4 speaker wires join it on the arms)
    exit_l = np.array([-f.X_END - 2.0, (f.TUN[0] + f.TUN[1]) / 2, rt + (f.TUN[2] + f.TUN[3]) / 2])
    hole = cl.neck_place((nu.X_IN + nu.WALL, nu.HARNESS_YZ[0], nu.HARNESS_YZ[1]), top_z)
    (lx, ly, lz), _ = f.arm_pose(fr, -1, 80.0, sp)
    to_neck = poly(exit_l, np.array([lx - 3, ly, lz]), behind_ear(-1), hole)
    tunnel = {"ToF R": 2 * f.TOF_X + 10, "HC-SR04": f.X_END + 40, "ToF L": f.X_END - f.TOF_X + 15}
    for n, t in tunnel.items():
        rows.append((f"{n} wires", "inside the brow tunnel → left end → left arm → nape", t + to_neck, ""))
    for s, n in ((-1, "L"), (1, "R")):
        (x, y, z), _ = f.arm_pose(fr, s, f.SPK_U, sp)
        L = poly(np.array([x, y, z]), np.array([x, y - 10, z]), behind_ear(s), hole if s < 0 else slot) + (0 if s < 0 else 90.0)
        rows.append((f"{n} speaker pair", "pod → along the arm → behind the ear → neck unit", L, ""))
    if verbose:
        print(f"  neck unit top {top_z:.0f} mm below eye level; glasses cable = 11 sensor wires + 4 speaker wires")
        for name, how, L, note in rows:
            cut = (STOCK_FFC if "Stock" in name else FFC_LEN) if "FFC" in name else math.ceil(L * 1.15 / 50.0) * 50
            print(f"  {name:18s} {L:5.0f} mm  (cut {cut:.0f})  {how}  {note}")
    wiring.rows = rows
    return probs


# ======================================================================= 5-6
def all_parts():
    pp = f.print_parts()
    pp["neck_housing"] = nu.build_housing()
    lid = nu.build_lid().rotate((0, 0, 0), (1, 0, 0), 180)           # cap printed upside down: flat top on the bed
    bb = lid.val().BoundingBox()
    pp["neck_cap"] = lid.translate((-bb.xmin, -bb.ymin, -bb.zmin))
    return pp


BRIM = ("cam_washer",)     # tiny washers: printed with a brim, so the bed-contact rule is waived for them


def printability(parts=None, verbose=True):
    probs = cl.printability(parts if parts is not None else all_parts(), verbose=verbose)
    return [p for p in probs if not (p.startswith(BRIM) and "touches the bed" in p)]


def plate(parts=None, bed=cl.BED):
    probs = cl.plate(parts if parts is not None else all_parts(), bed=bed)
    plate.placed = cl.plate.placed
    return probs


# ======================================================================= 7
def tolerances(fit_=FIT):
    probs = []
    ix, iz, _, _ = f.hc_dims()
    from parts import HCSR04, CAM3, TOF
    for name, val, lo, hi in (("board pocket gap (FIT, per side)", fit_, 0.3, 0.8),
                              ("HC hole clearance per side (Ø18 / Ø16 can)", (f.HC_HOLE - 16.0) / 2, 0.8, 2.0),
                              ("camera window vs 10.8 lens block (per side)", (f.CAM_WIN[0] - 10.8) / 2, 0.4, 1.5),
                              ("M2 self-tap (camera standoffs)", M2_TAP, 1.6, 1.9),
                              ("M3 clearance hole", M3_CLEAR, 3.3, 3.6), ("M3 self-tap hole", M3_TAP, 2.6, 2.9),
                              ("arm slot vs 5 mm arm (per side)", (f.SLOT_W - 5.0) / 2, 0.2, 2.0)):
        ok = lo <= val <= hi
        print(f"  {name:44s} {val:5.2f} mm  (range {lo}-{hi})  {'OK' if ok else 'OUT OF RANGE'}")
        if not ok:
            probs.append(f"{name} = {val:.2f} mm, want {lo}-{hi}")
    return probs


# ======================================================================= 8
COMPONENTS = {"HC-SR04": 8.5, "Camera Module 3": 4.0, "2x VL53L0X": 2.0, "2x speaker": 6.0,
              "screws + shims": 3.0, "wires + FFC on the head": 6.0, "foam": 2.0}


def mass():
    pp = f.print_parts()
    printed = sum(s.val().Volume() for s in pp.values()) * cl.PLA * cl.FILL
    comp = sum(COMPONENTS.values())
    print(f"  printed {printed:.0f} g + parts {comp:.0f} g = {printed + comp:.0f} g on the glasses frame "
          f"(+ the frame itself, ~20-30 g); the band helps carry it")
    return []


CHECKS = {"boards": boards, "fit": fit, "fov": fov, "wiring": wiring, "printability": printability,
          "plate": plate, "tolerances": tolerances, "mass": mass}


def prove():
    rt = f.rim_top(f.FRAMES[0])
    blocker = cq.Workplane("XY").box(30, 4, 30).translate((f.CAM_ORIGIN[0], f.CAM_ORIGIN[1] + 25, rt - 15))
    shelf = (cq.Workplane("XY").box(20, 20, 4).translate((10, 10, 2)).union(cq.Workplane("XY").box(4, 4, 30).translate((2, 2, 15)))
             .union(cq.Workplane("XY").box(40, 40, 3).translate((22, 22, 31.5))))
    thin = cq.Workplane("XY").box(40, 0.6, 20).translate((20, 0.3, 10)).union(cq.Workplane("XY").box(40, 10, 2).translate((20, 5, 1)))
    chunky = f.Frame("13 mm rim", 52, 18, 140, 40, 5, 13.0, 4, 7)
    cases = [
        ("boards", lambda: boards(pitches=(30.0,)), "HC-SR04 clone with 30 mm transducer pitch"),
        ("boards", lambda: boards(tilt_range=12.0), "shims tilting the boards 12°"),
        ("boards", lambda: boards(cam_shift=2.0), "camera board 2 mm off centre"),
        ("fit", lambda: fit([(anthro.MEDIUM, chunky)]), "a frame with a 13 mm thick rim"),
        ("fit", lambda: fit([(anthro.MEDIUM, f.FRAMES[0])], push=14.0), "part pushed 14 mm back into the forehead"),
        ("fov", lambda: fov(extra_blocker=blocker), "a plate 25 mm in front of the camera"),
        ("wiring", lambda: wiring(neck_drop=80.0, verbose=False), "neck unit worn 8 cm lower"),
        ("printability", lambda: printability({"shelf_on_post": shelf}, verbose=False), "40 mm shelf with no support"),
        ("printability", lambda: printability({"thin_wall": thin}, verbose=False), "0.6 mm wall"),
        ("plate", lambda: plate(bed=120.0), "120 mm bed"),
        ("tolerances", lambda: tolerances(fit_=0.1), "0.1 mm board gap"),
    ]
    ok = True
    for name, fn, what in cases:
        probs = fn()
        ok &= bool(probs)
        print(f"[{'CAUGHT' if probs else 'MISSED'}] {name:12s} broken by: {what}" + (f"  → {probs[0]}" if probs else ""))
    old = nu.GPS_XY
    nu.GPS_XY = (nu.KCD1_XY[0], nu.KCD1_XY[1] - 5.0)
    probs = nu.fit_report(nu.build_housing())
    nu.GPS_XY = old
    print(f"[{'CAUGHT' if probs else 'MISSED'}] neck fit     broken by: GPS moved onto the rocker switch" + (f"  → {probs[0]}" if probs else ""))
    ok &= bool(probs)
    return 0 if ok else 1


def main(only=None):
    total = []
    for name, fn in CHECKS.items():
        if only and name not in only:
            continue
        print(f"\n== {name} ==")
        probs = fn()
        if name == "plate" and plate.placed:
            pl = None
            for _, s, _ in plate.placed:
                pl = s if pl is None else pl.add(s.vals())
            cq.exporters.export(pl, str(OUT / "plate_all_parts.stl"))
        print("  RESULT:", "OK" if not probs else f"{len(probs)} problem(s)")
        for p in probs:
            print("   -", p)
        total += probs
    nf = nu.fit_report(nu.build_housing())
    print("\nneck unit fit:", "OK" if not nf else nf)
    total += nf
    print(f"\nTOTAL: {'ALL CHECKS PASS' if not total else f'{len(total)} problem(s)'}")
    return 1 if total else 0


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    sys.exit(prove() if "--prove" in sys.argv else main([a for a in sys.argv[1:] if not a.startswith("-")]))
