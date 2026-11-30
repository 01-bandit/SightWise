"""SightWise front pod (forehead): camera, HC-SR04 and two VL53L0X ToF sensors.

Layout, seen from the front (wearer's left is on the left of this picture's mirror image):

    +-----------------------------------+
    |        HC-SR04 (top bay)          |   open on top: its pins point up
    +-----------------+-----------------+
    |                 |  ToF #1  (15°)  |
    |  camera (20°)   +-----------------+
    |                 |  ToF #2  (65°)  |
    +-----------------+-----------------+
        wearer's left      wearer's right

Every sensor sits in its own holder (a "cradle") that tilts about a left-right axis.
Each cradle touches one OUTER wall: an M3 pivot screw and an M3 lock screw go in
from outside. The lock screw runs in a curved slot, so the angle is set by loosening it,
tilting, and tightening again. Dots next to the slot mark 0/15/30/45/60/70°.
On the inner (middle-wall) side the cradle has a peg that slides into an open slot,
because no screwdriver can reach that side.

Run:  python cad/front_pod.py           -> exports + collision check
"""
import sys
from dataclasses import dataclass
from pathlib import Path

import cadquery as cq

from geom import arc_slot_x, box, cyl_x, cyl_y, export, head_cut, polar_yz, rotate_x
from parts import (CAM3, CAM3_LENS_BLOCK, CAM3_LENS_XY, FIT, HCSR04, HCSR04_CAN_D, M2_TAP, M3_CLEAR,
                   M3_TAP, STRAP_W, TOF)

# ---------------- design constants (mm) ----------------
WALL = 2.4          # outer walls, middle rib and shelves
BACK = 3.0          # back plate (head side)
CHEEK = 3.0         # cradle side plates: thick enough for an M3 screw to bite
GROOVE = 1.0        # how far a board edge sits inside the cheek groove
GAP = 0.5           # air between a cradle and the wall it turns next to
EAR_R = 11.5        # round part of each cheek around the pivot
LOCK_R = 8.0        # lock screw distance from the pivot
LOCK_AT = 180.0     # lock hole position on the cheek: directly behind the pivot
PEG_D = 4.0         # peg on the inner side
Y_PIVOT = 20.0      # all pivots sit 20 mm in front of the back plate's head face
DEPTH = 25.0        # walls end here; sensors stick out in front of them
DOTS = (0, 15, 30, 45, 60, 70)

# ---------------- layout (computed from the boards) ----------------
TOF_HALF = TOF.w / 2 + FIT + CHEEK - GROOVE          # ToF cradle half-width
CAM_HALF = CAM3.w / 2 + 0.6 + CHEEK                  # camera cradle half-width
HC_HALF = HCSR04.w / 2 + FIT + CHEEK - GROOVE        # HC-SR04 cradle half-width
BAY_CAM = 2 * (CAM_HALF + GAP)
BAY_TOF = 2 * (TOF_HALF + GAP)
W = 2 * WALL + BAY_CAM + WALL + BAY_TOF              # outer width
X_IN_L, X_IN_R = -W / 2 + WALL, W / 2 - WALL         # inner faces of the outer walls
X_RIB0 = X_IN_L + BAY_CAM                            # middle rib, left face
X_RIB1 = X_RIB0 + WALL                               # middle rib, right face
X_CAM = X_IN_L + BAY_CAM / 2
X_TOF = X_RIB1 + BAY_TOF / 2

FLOOR = WALL
TOF_BAY_H = 24.0
Z_SHELF_R = FLOOR + TOF_BAY_H                        # shelf between the two ToF bays
Z_LOW_TOP = Z_SHELF_R + WALL + TOF_BAY_H             # top of the lower section
Z_TOP_SHELF = Z_LOW_TOP
HC_BAY_H = 28.0
H = Z_TOP_SHELF + WALL + HC_BAY_H                    # outer height
Z_STRAP = 22.0                                       # band centre height (just above the eyebrows)


@dataclass
class Mount:
    name: str
    x: float              # cradle centre (left-right)
    z: float              # pivot height
    a_min: float          # tilt range, degrees, + = looking down
    a_max: float
    a_start: float        # starting angle from decision 11
    fov_v: float          # vertical field of view of the sensor
    face_y: float         # sensing face, measured forward from the pivot
    screw_side: int       # -1 = screws in the left outer wall, +1 = right outer wall, 0 = both


MOUNTS = {
    "camera": Mount("camera", X_CAM, 26.0, 0, 45, 20, 41.0, 11.0, -1),
    "tof1": Mount("tof1", X_TOF, Z_SHELF_R + WALL + TOF_BAY_H / 2, 0, 35, 15, 25.0, 3.0, +1),
    "tof2": Mount("tof2", X_TOF, FLOOR + TOF_BAY_H / 2 - 1.0, 40, 75, 65, 25.0, 3.0, +1),
    "hcsr04": Mount("hcsr04", 0.0, Z_TOP_SHELF + WALL + HC_BAY_H / 2, -10, 30, 0, 30.0, 12.0, 0),
}


# =====================================================================
# Cradles (built at the origin: pivot = (0, 0, 0), sensing face towards +Y)
# =====================================================================
def _cheek(x0, x1, y_back, y_front, z0, z1):
    """One side plate: a rectangle near the board plus a round 'ear' around the pivot."""
    rect = box(x0, x1, y_back, y_front, z0, z1)
    ear = cyl_x(2 * EAR_R, x0, x1, 0, 0).intersect(box(x0, x1, -50, y_front, -50, 50))
    return rect.union(ear)


def _side_features(cradle, side, half_out, reach, peg):
    """Pivot hole, lock hole, optional reach-bosses (screw side) or a peg (inner side)."""
    x_face = side * half_out
    if peg:
        x0, x1 = sorted((x_face, x_face + side * (GAP + WALL - 0.4)))
        return cradle.union(cyl_x(PEG_D, x0, x1, 0, 0))
    ly, lz = polar_yz(LOCK_R, LOCK_AT)
    if reach > half_out:   # bosses that bridge the gap to a far-away wall (HC-SR04 only)
        x0, x1 = sorted((x_face, side * reach))
        cradle = cradle.union(cyl_x(8.0, x0, x1, 0, 0)).union(cyl_x(7.0, x0, x1, ly, lz))
    x_out = side * max(reach, half_out)
    x0, x1 = sorted((x_out, x_out - side * 12))
    cradle = cradle.cut(cyl_x(M3_TAP, x0, x1, 0, 0))       # pivot screw cuts its thread here
    return cradle.cut(cyl_x(M3_TAP, x0, x1, ly, lz))       # lock screw cuts its thread here


def slide_cradle(board, window, screw_side, reach=0.0):
    """Holder for a board that slides down into two side grooves (ToF, HC-SR04).

    window = (x_half, z_bottom, z_top) of the opening in the front lip, relative to the pivot.
    """
    half_in = board.w / 2 + FIT - GROOVE        # cheek inner face (board edge is 1 mm deeper)
    half_gr = board.w / 2 + FIT                 # groove bottom
    half_out = half_gr + CHEEK - GROOVE         # cheek outer face
    bh = board.h / 2 + FIT                      # half the pocket height
    z_bot, z_top = -bh - 1.5, bh + 1.5
    y_back, y_lip0, y_lip1 = -4.0, 1.0, 3.0     # lip in front, groove from y=-1 to y=+1

    c = _cheek(half_in, half_out, y_back, y_lip1, z_bot, z_top)
    c = c.union(_cheek(-half_out, -half_in, y_back, y_lip1, z_bot, z_top))
    c = c.union(box(-half_out, half_out, y_lip0, y_lip1, z_bot, z_top))          # front lip
    c = c.union(box(-half_out, half_out, y_back, y_lip0, z_bot, z_bot + 1.5))    # bottom bar
    wx, wz0, wz1 = window
    c = c.cut(box(-wx, wx, y_lip0 - 0.1, y_lip1 + 0.1, wz0, wz1))                # sensing window
    for s in (-1, 1):   # grooves, open at the top so the board slides in from above
        x0, x1 = sorted((s * (half_in - 0.01), s * half_gr))
        c = c.cut(box(x0, x1, -1.0, y_lip0, -bh, 100))
    for s in (-1, 1):
        is_screw = screw_side == 0 or s == screw_side
        c = _side_features(c, s, half_out, reach, peg=not is_screw)
    return c


def camera_cradle(screw_side):
    """Camera Module 3 holder: 4 standoffs, M2 screws from behind, lens through a window."""
    lx, lz = CAM3_LENS_XY
    half_in, half_out = CAM3.w / 2 + 0.6, CAM_HALF
    z_bot = -lz - 1.5                         # board bottom edge is lz below the lens centre
    z_top = (CAM3.h - lz) + 1.5               # board top edge is h - lz above it
    y_p0, y_p1 = 3.0, 5.0                     # front plate; PCB sits 1.5 mm behind it

    c = box(-half_out, half_out, y_p0, y_p1, z_bot, z_top)
    win = CAM3_LENS_BLOCK / 2 + 1.75
    c = c.cut(box(-win, win, y_p0 - 0.1, y_p1 + 0.1, -win, win))
    for s in (-1, 1):
        x0, x1 = sorted((s * half_in, s * half_out))
        c = c.union(_cheek(x0, x1, -4.0, y_p1, z_bot, z_top))
    for hx, hy in CAM3.holes:                 # standoffs at the official hole pattern
        x, z = hx - lx, hy - lz
        c = c.union(cyl_y(4.5, y_p0 - 1.5, y_p0, x, z))
        c = c.cut(cyl_y(M2_TAP, y_p0 - 1.6, y_p1 + 0.1, x, z))
    for s in (-1, 1):
        c = _side_features(c, s, half_out, 0.0, peg=(s != screw_side))
    return c


def build_cradles():
    t, h = TOF, HCSR04
    tof_window = (7.0, -4.8, 3.2)             # 14 x 8 mm: covers both board variants
    hc_window = (h.w / 2 - 1.5, -(h.h / 2 + FIT), 100)   # whole front open above the bottom bar
    return {
        "camera": camera_cradle(MOUNTS["camera"].screw_side),
        "tof1": slide_cradle(t, tof_window, +1),
        "tof2": slide_cradle(t, tof_window, +1),
        "hcsr04": slide_cradle(h, hc_window, 0, reach=X_IN_R - GAP),
    }


def placed(cradle, m: Mount, angle):
    """Move a cradle from the origin to its bay and tilt it (angle + = looking down)."""
    return rotate_x(cradle, -angle, 0, 0).translate((m.x, Y_PIVOT, m.z))


# =====================================================================
# Housing
# =====================================================================
def _wall_holes(body, m: Mount, x_wall0, x_wall1, lock=True):
    """Pivot hole, curved lock slot and angle dots in one outer wall."""
    body = body.cut(cyl_x(M3_CLEAR, x_wall0 - 1, x_wall1 + 1, Y_PIVOT, m.z))
    if not lock:
        return body
    a0, a1 = LOCK_AT - m.a_max - 4, LOCK_AT - m.a_min + 4
    body = body.cut(arc_slot_x(M3_CLEAR, LOCK_R, a0, a1, x_wall0 - 1, x_wall1 + 1, Y_PIVOT, m.z))
    outside = x_wall0 if x_wall0 < 0 else x_wall1         # dots go on the outer face
    for a in DOTS:
        if m.a_min <= a <= m.a_max:
            y, z = polar_yz(LOCK_R + 3.6, LOCK_AT - a, Y_PIVOT, m.z)
            body = body.cut(cyl_x(1.2, outside - 0.8, outside + 0.8, y, z))
    return body


def _view_wedge(m: Mount, x0, x1):
    """Space the sensor looks through over its whole tilt range (cut from floor/shelves)."""
    import math
    up = -(m.a_min) + m.fov_v / 2 + 3        # upper ray, degrees above horizontal
    dn = -(m.a_max) - m.fov_v / 2 - 3        # lower ray
    y0, z0 = Y_PIVOT + m.face_y - 2.0, m.z
    pts = [(y0, z0)]
    for a in (dn, (dn + up) / 2, up):
        pts.append((y0 + 200 * math.cos(math.radians(a)), z0 + 200 * math.sin(math.radians(a))))
    wedge = cq.Workplane("YZ").polyline(pts).close().extrude(x1 - x0).translate((x0, 0, 0))
    return wedge


def build_housing():
    hb = box(-W / 2, W / 2, 0, BACK, 0, H)                                   # back plate
    hb = hb.union(box(-W / 2, W / 2, 0, DEPTH, 0, FLOOR))                    # floor
    hb = hb.union(box(-W / 2, X_IN_L, 0, DEPTH, 0, H))                       # left wall
    hb = hb.union(box(X_IN_R, W / 2, 0, DEPTH, 0, H))                        # right wall
    hb = hb.union(box(X_RIB0, X_RIB1, 0, DEPTH, 0, Z_LOW_TOP))               # middle rib
    hb = hb.union(box(X_RIB1, X_IN_R, 0, DEPTH, Z_SHELF_R, Z_SHELF_R + WALL))   # shelf between ToFs
    hb = hb.union(box(X_IN_L, X_IN_R, 0, DEPTH, Z_TOP_SHELF, Z_TOP_SHELF + WALL))  # top shelf

    # saddle wings behind the side walls, carved to the head's curve
    for x0, x1 in ((-W / 2, -W / 2 + 7), (W / 2 - 7, W / 2)):
        hb = hb.union(box(x0, x1, -16, 0, 0, H))
    hb = hb.cut(head_cut(W, H))

    # band slots: the band runs through both wings and behind the back plate
    s0, s1 = Z_STRAP - (STRAP_W + 1) / 2, Z_STRAP + (STRAP_W + 1) / 2
    hb = hb.cut(box(-W / 2 - 1, W / 2 + 1, -3.0, 0.01, s0, s1))

    # top-strap tab above the back plate
    hb = hb.union(box(-16, 16, 0, BACK, H, H + 12))
    hb = hb.cut(box(-14.5, 14.5, -1, BACK + 1, H + 4, H + 8.5))

    # pivots, lock slots, dots
    cam, t1, t2, hc = (MOUNTS[k] for k in ("camera", "tof1", "tof2", "hcsr04"))
    hb = _wall_holes(hb, cam, -W / 2, X_IN_L)
    hb = _wall_holes(hb, t1, X_IN_R, W / 2)
    hb = _wall_holes(hb, t2, X_IN_R, W / 2)
    hb = _wall_holes(hb, hc, X_IN_R, W / 2)
    hb = _wall_holes(hb, hc, -W / 2, X_IN_L, lock=False)

    # open slots in the middle rib for the inner pegs (slide in from the front)
    for m in (cam, t1, t2):
        hb = hb.cut(box(X_RIB0 - 0.1, X_RIB1 + 0.1, Y_PIVOT, DEPTH + 1, m.z - (PEG_D + 0.4) / 2,
                        m.z + (PEG_D + 0.4) / 2))
        hb = hb.cut(cyl_x(PEG_D + 0.4, X_RIB0 - 0.1, X_RIB1 + 0.1, Y_PIVOT, m.z))

    # keep the sensors' view clear of the floor and shelves
    hb = hb.cut(_view_wedge(t2, X_RIB1 + 0.01, X_IN_R - 0.01))
    hb = hb.cut(_view_wedge(cam, X_IN_L + 0.01, X_RIB0 - 0.01))

    # wire paths: ToF wires through the rib, HC-SR04 wires through the top shelf, all out the left wall
    for m in (t1, t2):
        hb = hb.cut(box(X_RIB0 - 0.1, X_RIB1 + 0.1, BACK, BACK + 6, m.z + 3, m.z + 9))
    hb = hb.cut(box(X_IN_L, X_IN_L + 10, BACK, BACK + 6, Z_TOP_SHELF - 0.1, Z_TOP_SHELF + WALL + 0.1))
    hb = hb.cut(box(-W / 2 - 1, X_IN_L + 0.1, BACK + 0.5, BACK + 6.5, 40, 50))     # wire bundle exit
    hb = hb.cut(box(-W / 2 - 1, X_IN_L + 0.1, BACK + 0.5, BACK + 3.5, 5, 23))      # camera ribbon exit
    return hb


# =====================================================================
# Checks and export
# =====================================================================
def collision_report(housing, cradles):
    """Tilt every cradle through its range in 5° steps and look for overlap with the housing."""
    problems = []
    for name, m in MOUNTS.items():
        a = m.a_min
        while a <= m.a_max + 0.01:
            vol = housing.intersect(placed(cradles[name], m, a)).val().Volume()
            if vol > 1.0:
                problems.append(f"{name} at {a:.0f}°: {vol:.1f} mm³ overlap")
            a += 5
    return problems


def main(out_dir="exports"):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    housing = build_housing()
    cradles = build_cradles()
    print(f"front pod: {W:.1f} wide x {H:.1f} tall x {DEPTH + 9:.0f} deep (incl. wings), top tab +12")
    problems = collision_report(housing, cradles)
    print("collision check:", "OK, no overlap at any angle" if not problems else "")
    for p in problems:
        print("  ", p)
    export(housing, str(out / "front_pod_housing"))
    for name, c in cradles.items():
        export(c.rotate((0, 0, 0), (1, 0, 0), -90), str(out / f"front_cradle_{name}"))
    asm = housing
    for name, m in MOUNTS.items():
        asm = asm.union(placed(cradles[name], m, m.a_start))
    export(asm, str(out / "front_pod_assembled"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
