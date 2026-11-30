r"""SightWise v2 glasses (D26, D32): printed brow-bar frame + 2 straight temples + speaker pods.

Seen from the front (wearer's right is on the right of this sketch):

     hinge   ToF L        HC-SR04 (tilting)      camera (tilting)    ToF R   hinge
      fork  [fixed,     [====================]  [==========]       [fixed,   fork
       ||    11° out]   [  o            o    ]  [    ()    ]       11° out]  ||
       ||                         \___ nose saddle (S/M/L insert, screwed underneath)

  * HC-SR04 and camera sit in tilting holders ("cradles", reused from CAD v1). Each cradle
    has a peg on both sides that slides into a front-open slot in the bay walls, and is locked
    at its angle by an M3 screw from the top that presses on the cradle's round "ear".
  * ToF sensors sit in FIXED pockets yawed 11° outward and level (D33: their 25° cone only
    reaches 1.2 m, so ±5° of pitch moves the beam ≤ 10 cm there; foam shims can add a few
    degrees). This saves ~20 mm of frame width compared with two more cradles.
  * Temples are straight (sports-glasses style) and splay on a vertical M3 pivot, locked by a
    second M3 in a curved slot: -4° … +16°, covering head breadths ~140-170 mm. The headlamp
    elastic band hooks through the temple tips and holds the frame on (D32).
  * Camera FFC runs inside the bar behind the cradles, out at the right hinge and along the
    INSIDE face of the right temple. The 16-wire harness runs in the duct on top of the bar
    and along the left temple.

Axes: X = wearer's right, Y = forward, Z = up; origin between the corneas (see anthro.py).

Run:  python cad/glasses.py      -> exports + quick collision check (full checks: checks_v2.py)
"""
import math
import sys
from dataclasses import dataclass
from pathlib import Path

import cadquery as cq

import front_pod as fp
from geom import arc_slot_x, box, cyl_x, cyl_y, cyl_z, export, rotate_x
from parts import CAM3, FIT, HCSR04, HCSR04_CAN_D, M2_TAP, M3_CLEAR, M3_TAP, SPEAKER, TOF, Board

fp.EAR_R = 13.0          # bigger ears than v1: the lock screw must press on a ROUND surface (radial force)

# ---------------- frame layout (mm) ----------------
Y_BACK = 14.0            # back face of the bar: 14 mm in front of the corneas (vertex distance + lashes)
BACKPL = 3.0             # back plate thickness
Y_P = 33.0               # cradle pivots
Y_FRONT = 40.0           # bay walls end here
Z_LO, Z_HI = 0.0, 40.0   # bar bottom / top (z = 0 is eye level)
BOT, TOP = 4.0, 2.4      # bottom plate (holds the saddle screws), top plate
Z_P = 21.0               # cradle pivot height
WALL_IN = 4.8            # walls with a peg slot from both sides (2.0 + 0.8 + 2.0)
X_MID = 48.0             # middle section spans -48 … +48
GAP = fp.GAP

HC_HALF = HCSR04.w / 2 + FIT + fp.CHEEK - fp.GROOVE + GAP       # 25.4: half the HC bay
CAM_HALF = CAM3.w / 2 + 0.6 + fp.CHEEK + GAP                     # 16.6
X_HC0 = -X_MID + 3.6
X_HC = X_HC0 + HC_HALF                                          # HC-SR04 centre
X_W0 = X_HC0 + 2 * HC_HALF                                      # shared wall
X_CAM = X_W0 + WALL_IN + CAM_HALF                               # camera centre
X_CAM1 = X_CAM + CAM_HALF

# ToF pockets: board stands on its short edge (12.5 wide, 25 tall); the cone is round, so the
# 90° turn changes nothing optically
TOF_V = Board("VL53L0X on edge", TOF.h, TOF.w, TOF.t, TOF.top, src=TOF.src, sure=TOF.sure)
TOF_YAW = 11.0           # degrees outward
TOF_X, TOF_Y = 57.0, 36.0  # pocket origin (centre of the sensor face) for the right ToF; left mirrored
TOF_HALF = TOF_V.w / 2 + FIT          # 6.65
TOF_DEPTH = 4.6                       # board + parts behind the front wall
TOF_WALL = 2.4

# temple hinge
HINGE = (74.0, 22.0)     # vertical pivot axis (x, y) on the right; left mirrored
Z_T = 22.0               # temple centre height
T_H, T_T = 24.0, 4.0     # temple height and thickness
T_OFF = -1.5             # temple body centre relative to the pivot axis (inner face flush with the 7 mm tab)
T_IN, T_OUT = T_OFF - T_T / 2, T_OFF + T_T / 2   # inner / outer face x in the temple frame (-3.5 / +0.5)
T_LEN = 118.0            # pivot to tip
T_TAB = 13.0             # tab in front of the pivot (carries the lock hole)
LOCK_R = 9.0             # lock hole distance in front of the pivot
SPLAY = (-4.0, 16.0)     # temple splay range, degrees (+ = tip outward)
PLATE_T = 3.0            # fork plate thickness
DUCT_Y1, DUCT_H, DUCT_X = 29.0, 6.0, 64.0   # harness duct on top: front face, height, half length
DUCT = (Y_BACK + 6.0, DUCT_Y1 - 2.0, DUCT_H)  # channel: back face, front-top edge, height

# nose saddle: three sizes
@dataclass(frozen=True)
class Saddle:
    name: str
    back: float          # how far the V apex reaches behind the bar's back face
    half_angle: float    # V half-angle (matches the nose sides)
    depth: float         # apex depth below the bar bottom


def _saddle_for(name, head, depth, foam=1.0):
    """Saddle whose V apex sits `foam` mm in front of this head's nose ridge, `depth` below the bar."""
    crest_y = head.nose_crest_y + head.nose_slope * depth
    return Saddle(name, Y_BACK - (crest_y + foam), head.nose_half_angle, depth)


import anthro as _a
SADDLES = (_saddle_for("S", _a.SMALL, 6.0), _saddle_for("M", _a.MEDIUM, 9.0), _saddle_for("L", _a.LARGE, 12.0))
SADDLE_SCREWS = ((-9.0, 23.0), (9.0, 23.0))


@dataclass
class Mount:
    name: str
    x: float
    a_min: float
    a_max: float
    a_start: float        # D33: 1.7 m user → camera 13° down, HC-SR04 7° down
    fov_v: float
    fov_h: float
    face_y: float         # sensing face in front of the pivot


MOUNTS = {
    "hcsr04": Mount("hcsr04", X_HC, -10, 25, 7, 30.0, 30.0, 12.8),
    "camera": Mount("camera", X_CAM, 0, 30, 13, 41.0, 66.0, 12.0),
}


# =====================================================================
# cradles + sensor bodies
# =====================================================================
def build_cradles():
    both_pegs = 2       # front_pod uses "screw side" ±1/0; 2 matches neither side → pegs on both
    hc_window = (HCSR04.w / 2 - 0.5, -(HCSR04.h / 2 + FIT), 100)   # wider than v1: cans of a 27 mm pitch clone fit
    return {"hcsr04": fp.slide_cradle(HCSR04, hc_window, both_pegs),
            "camera": fp.camera_cradle(both_pegs)}


def sensor_bodies(can_pitch=27.0):
    """Board + parts of each tilting sensor, in cradle coordinates (worst-case clone sizes)."""
    hb = box(-HCSR04.w / 2, HCSR04.w / 2, -0.8, 0.8, -HCSR04.h / 2, HCSR04.h / 2)
    # the 4 header pins stand straight up from the top edge (user's photos): cut them to 3 mm and
    # solder the wires bent back, which leaves ~5 mm above the board edge, 10 mm wide
    hb = hb.union(box(-5.0, 5.0, -1.5, 1.5, HCSR04.h / 2, HCSR04.h / 2 + 5.0))
    for s in (-1, 1):
        hb = hb.union(cyl_y(HCSR04_CAN_D, 0.8, 0.8 + HCSR04.top, s * can_pitch / 2, 0))
    lx, lz = fp.CAM3_LENS_XY
    cam = box(-lx, CAM3.w - lx, -2.5, 1.5, -lz, CAM3.h - lz)           # PCB + FFC connector behind
    cam = cam.union(box(-fp.CAM3_LENS_BLOCK / 2, fp.CAM3_LENS_BLOCK / 2, 1.5, 1.5 + CAM3.top,
                        -fp.CAM3_LENS_BLOCK / 2, fp.CAM3_LENS_BLOCK / 2))
    return {"hcsr04": hb, "camera": cam}


def placed(shape, m: Mount, angle):
    """Cradle coordinates → frame: tilt about the pivot (angle + = looking down), then move."""
    return rotate_x(shape, -angle, 0, 0).translate((m.x, Y_P, Z_P))


# =====================================================================
# ToF pockets (local: origin = sensor face centre, +Y = looking direction)
# =====================================================================
def tof_place(shape, side):
    yaw = -side * TOF_YAW            # right (+1): turn the look direction towards +X
    return shape.rotate((0, 0, 0), (0, 0, 1), yaw).translate((side * TOF_X, TOF_Y, 0))


def tof_block_local():
    return box(-TOF_HALF - TOF_WALL, TOF_HALF + TOF_WALL, -26, 1.5, Z_LO, Z_HI)


def tof_cut_local():
    pocket = box(-TOF_HALF, TOF_HALF, -TOF_DEPTH, 0.0, Z_P - TOF_V.h / 2 - FIT, Z_HI + 1)   # open on top
    window = box(-5.0, 5.0, -0.1, 1.6, Z_P - 7.0, Z_P + 7.0)
    return pocket.union(window)


def tof_board_local():
    return box(-TOF_V.w / 2, TOF_V.w / 2, -TOF_DEPTH + 0.2, -0.2, Z_P - TOF_V.h / 2, Z_P + TOF_V.h / 2)


# =====================================================================
# Frame
# =====================================================================
def _view_wedge(m: Mount, x0, x1):
    up = -m.a_min + m.fov_v / 2 + 3
    dn = -m.a_max - m.fov_v / 2 - 3
    y0, z0 = Y_P + m.face_y - 4.0, Z_P
    pts = [(y0, z0)] + [(y0 + 200 * math.cos(math.radians(a)), z0 + 200 * math.sin(math.radians(a)))
                        for a in (dn, (dn + up) / 2, up)]
    return cq.Workplane("YZ").polyline(pts).close().extrude(x1 - x0).translate((x0, 0, 0))


def ffc_path_solids(margin=0.0):
    """The camera ribbon's space inside the frame (16 mm FFC + 1 mm, drawn 1.6 mm thick)."""
    m = margin
    under = box(X_CAM - 9 - m, X_CAM + 9 + m, 17.4, Y_P - 3.5, BOT, BOT + 0.6 + m)        # under the camera, back from its connector
    run = box(X_CAM - 9 - m, HINGE[0] - 3.0, 17.0 - m, 18.6 + m, BOT - m, BOT + 17 + m)  # behind the cradles
    turn = box(HINGE[0] - 4.6 - m, HINGE[0] - 2.4 + m, Y_BACK - 1, 18.6 + m, BOT - m, BOT + 17 + m)
    return under.union(run).union(turn)


def hinge_fork(side):
    hx, hy = side * HINGE[0], HINGE[1]
    z_t0, z_t1 = Z_T - T_H / 2 - 0.5, Z_T + T_H / 2 + 0.5
    x0, x1 = sorted((side * 58.0, side * (HINGE[0] + 7)))
    fork = box(x0, x1, Y_BACK, 36.0, z_t0 - PLATE_T, z_t0)                      # bottom plate
    fork = fork.union(box(x0, x1, Y_BACK, 36.0, z_t1, z_t1 + PLATE_T))          # top plate
    px0, px1 = sorted((side * 58.0, side * 64.5))
    fork = fork.union(box(px0, px1, Y_BACK, 36.0, z_t0 - PLATE_T, z_t1 + PLATE_T))   # pillar
    # pivot holes (screw from the top and one from the bottom) and the lock slot (top plate)
    fork = fork.cut(cyl_z(M3_CLEAR, z_t0 - PLATE_T - 1, z_t1 + PLATE_T + 1, hx, hy))
    steps = 21
    for i in range(steps + 1):
        a = SPLAY[0] - 3 + (SPLAY[1] - SPLAY[0] + 6) * i / steps
        # lock hole sits LOCK_R in front of the pivot; splay a turns it by -a (tip goes out, tab goes in)
        lx = hx - side * LOCK_R * math.sin(math.radians(a))
        ly = hy + LOCK_R * math.cos(math.radians(a))
        fork = fork.cut(cyl_z(M3_CLEAR, z_t1 - 1, z_t1 + PLATE_T + 1, lx, ly))
    return fork


def build_frame(saddle_holes=True):
    f = box(-X_MID, X_MID, Y_BACK, Y_FRONT, Z_LO, Z_HI)
    for s in (-1, 1):
        f = f.union(tof_place(tof_block_local(), s))
        f = f.union(hinge_fork(s))
    # harness duct on top. Printed with the back face on the bed, any face that looks backwards (-Y)
    # would hang in the air, so the duct is a solid bar with a channel whose front face slopes 45°.
    dz = DUCT_H
    zb = Z_HI - 0.5          # sunk 0.5 mm into the bar: faces that only touch leave a non-manifold seam
    profile = [(Y_BACK, zb), (DUCT_Y1, zb), (DUCT_Y1, Z_HI + dz), (DUCT_Y1 - 2.0, Z_HI + dz),
               (DUCT_Y1 - 2.0 - dz, Z_HI), (Y_BACK + 6.0, Z_HI), (Y_BACK + 6.0, Z_HI + dz), (Y_BACK, Z_HI + dz)]
    duct = cq.Workplane("YZ").polyline(profile).close().extrude(2 * DUCT_X).translate((-DUCT_X, 0, 0))
    f = f.union(duct)
    # set-screw bosses: blocks fused to the duct's front wall (no backward-facing face in the print)
    for m, dx in ((MOUNTS["hcsr04"], HCSR04.w / 2 + FIT - fp.GROOVE + fp.CHEEK / 2),
                  (MOUNTS["camera"], CAM3.w / 2 + 0.6 + fp.CHEEK / 2)):
        f = f.union(box(m.x + dx - 3.5, m.x + dx + 3.5, DUCT_Y1 - 1.0, Y_P + 3.5, Z_HI - 0.1, Z_HI + dz))
    f = f.cut(box(-200, 200, -100, Y_BACK, -100, 100))         # flat back: it is the print's first layer

    # bays (open at the front)
    f = f.cut(box(X_HC0, X_W0, Y_BACK + BACKPL, Y_FRONT + 1, BOT, Z_HI - TOP))
    f = f.cut(box(X_W0 + WALL_IN, X_CAM1, Y_BACK + BACKPL, Y_FRONT + 1, BOT, Z_HI - TOP))
    # peg slots, open to the front, in every wall a cradle touches
    for m, half in ((MOUNTS["hcsr04"], HC_HALF), (MOUNTS["camera"], CAM_HALF)):
        for s in (-1, 1):
            xw = m.x + s * half
            shared = X_W0 - 0.1 < xw < X_W0 + WALL_IN + 0.1
            depth = WALL_IN + 0.2 if shared else 2.25   # shared wall: one slot right through (pegs from both
            if shared:                                   # sides; two 2.25 slots would leave a 0.3 mm web)
                x0, x1 = X_W0 - 0.1, X_W0 + WALL_IN + 0.1
            else:
                x0, x1 = sorted((xw - s * 0.1, xw + s * depth))
            f = f.cut(box(x0, x1, Y_P, Y_FRONT + 1, Z_P - 2.2, Z_P + 2.2))
            f = f.cut(cyl_x(4.4, x0, x1, Y_P, Z_P))
    # lock screws: tapped hole through boss + top plate, straight down onto the ear
    for m, dx in ((MOUNTS["hcsr04"], HCSR04.w / 2 + FIT - fp.GROOVE + fp.CHEEK / 2),
                  (MOUNTS["camera"], CAM3.w / 2 + 0.6 + fp.CHEEK / 2)):
        f = f.cut(cyl_z(M3_TAP, Z_HI - TOP - 1, Z_HI + 6.1, m.x + dx, Y_P))
    # view wedges through the plates
    for m, half in ((MOUNTS["hcsr04"], HC_HALF), (MOUNTS["camera"], CAM_HALF)):
        f = f.cut(_view_wedge(m, m.x - half + 0.01, m.x + half - 0.01))
    # HC-SR04 wires come out of its top edge: slot in the top plate, open to the front
    f = f.cut(box(X_HC - 6, X_HC + 6, Y_P - 5, Y_FRONT + 1, Z_HI - TOP - 0.1, Z_HI + 0.1))
    # ToF pockets
    for s in (-1, 1):
        f = f.cut(tof_place(tof_cut_local(), s))
    # FFC tunnel
    f = f.cut(ffc_path_solids())
    # wires from the left ToF and the HC-SR04 reach the duct; hole for the harness at the left end
    f = f.cut(box(-DUCT_X - 0.1, -DUCT_X + 2.0, Y_BACK + 6.0, DUCT_Y1 - 2.0, Z_HI + 0.8, Z_HI + DUCT_H + 0.1))
    # nose-saddle screws: bosses on the bay floor, tapped blind 5.5 mm from below
    for x, y in SADDLE_SCREWS:
        f = f.union(cyl_z(6.5, BOT - 0.1, BOT + 3.0, x, y))
    if saddle_holes:
        for x, y in SADDLE_SCREWS:
            f = f.cut(cyl_z(M3_TAP, Z_LO - 0.1, Z_LO + 5.5, x, y))   # 1.5 mm skin left above
    return f


# =====================================================================
# Temples, saddles, speaker pods
# =====================================================================
SPK_SLOT = (78.0, 104.0)     # speaker pod slot along the temple (distance behind the pivot)


def temple_local(side):
    """Temple in its own frame: pivot at the origin, temple running towards -Y, centred on x=0."""
    t = box(T_IN, T_OUT, -T_LEN, T_TAB, Z_T - T_H / 2, Z_T + T_H / 2)
    # front tab 7 mm thick, centred on the pivot and lock holes (a 2.8 mm hole in 4 mm left 0.6 mm
    # walls). The body is offset so the INNER faces line up: the temple prints flat on that face.
    t = t.union(box(T_IN, T_IN + 7.0, -12.0, T_TAB, Z_T - T_H / 2, Z_T + T_H / 2))
    # tip: taller loop for the elastic band (31 mm slot)
    tip0 = -T_LEN + 2
    t = t.union(box(T_IN, T_OUT, -T_LEN - 6, -T_LEN + 14, Z_T - 19, Z_T + 19))
    t = t.cut(box(-T_T, T_T, tip0 - 5.5, tip0 + 0.5, Z_T - 15.5, Z_T + 15.5))
    # pivot hole (tapped from top and bottom, 12 mm each) and lock hole (tapped from the top)
    t = t.cut(cyl_z(M3_TAP, Z_T - T_H / 2 - 1, Z_T + T_H / 2 + 1, 0, 0))
    t = t.cut(cyl_z(M3_TAP, Z_T + T_H / 2 - 12, Z_T + T_H / 2 + 1, 0, LOCK_R))
    # speaker-pod slot near the top edge (the FFC band below it stays clear)
    zs = Z_T + T_H / 2 - 3.5
    for k in range(int(SPK_SLOT[1] - SPK_SLOT[0]) + 1):
        t = t.cut(cyl_x(M3_CLEAR, -T_T, T_T, -(SPK_SLOT[0] + k), zs))
    return t


def temple_ties():
    """Zip-tie slots: 3 x 1.2 mm holes 2.6 mm inside each edge, every 28 mm."""
    cuts = None
    for u in (-30.0, -58.0, -86.0):
        for z in (Z_T - T_H / 2 + 3.2, Z_T + T_H / 2 - 8.2):
            c = box(-T_T, T_T, u - 1.5, u + 1.5, z - 0.6, z + 0.6)
            cuts = c if cuts is None else cuts.union(c)
    return cuts


def temple(side):
    return temple_local(side).cut(temple_ties())


def temple_place(shape, side, splay):
    """Temple frame → world: rotate about the pivot by the splay, mirror for the left."""
    ang = side * splay            # + splay turns the right temple's tip towards +X
    return shape.rotate((0, 0, 0), (0, 0, 1), ang).translate((side * HINGE[0], HINGE[1], 0))


CREST = math.degrees(math.atan2(1.0, 0.40))   # nose ridge runs 68° below the horizontal (0.4 mm forward per mm down)


def _wedge_local(half_angle, grow=0.0, length=60.0, depth=40.0):
    """Nose-shaped wedge in its own frame: ridge along Y through the origin, body towards -Z.
    grow > 0 moves every side face out by that distance (the apex moves up by grow / sin)."""
    tn = math.tan(math.radians(half_angle))
    lift = grow / math.sin(math.radians(half_angle))
    return (cq.Workplane("XZ").polyline([(0, lift), ((depth + lift) * tn, -depth), (-(depth + lift) * tn, -depth)])
            .close().extrude(-length).translate((0, -length / 2, 0)))


def _to_nose(shape, apex):
    """Wedge frame → head: +Y onto the ridge direction (down-forward), then the ridge onto apex."""
    return shape.rotate((0, 0, 0), (1, 0, 0), -CREST).translate(apex)


def saddle(sd: Saddle, t=2.5, down=6.0, into=12.0):
    """Nose saddle: a t-thick shell that follows the nose sides, plus a mount block in front.

    shell = (nose wedge grown by t) - (nose wedge): the same wall thickness everywhere. It is
    trimmed in the wedge's own frame (along the ridge, and depth into the face), so the cut faces
    meet the walls at 90° / 53° instead of slicing them at a shallow angle (knife edges). Along
    the ridge it runs from `down` mm below the contact point up to the bar.
    The mount block sits in front of the ridge (where there is no nose) and takes the 2 screws.
    """
    apex = (0.0, Y_BACK - sd.back, Z_LO - sd.depth)
    up = (sd.depth + 1.0) / math.sin(math.radians(CREST))          # ridge length from the contact up to the bar
    shell = _wedge_local(sd.half_angle, grow=t).cut(_wedge_local(sd.half_angle))
    shell = shell.intersect(box(-60, 60, -up, down, -into, 10))      # local Y runs DOWN the ridge
    shell = _to_nose(shell, apex)
    mount = box(-14.0, 14.0, apex[1] - 1.0, 28.0, Z_LO - 3.5, Z_LO)
    s = shell.union(mount).intersect(box(-60, 60, -20, 40, -60, Z_LO))
    for x, y in SADDLE_SCREWS:
        s = s.cut(cyl_z(M3_CLEAR, Z_LO - 10, Z_LO + 1, x, y))
    return s


def speaker_pod():
    """Clamp on the temple's outer face, an arm down, a cup that faces the ear (local temple frame)."""
    d, th = SPEAKER
    x0 = T_OUT                                            # outer face of the temple
    zs = Z_T + T_H / 2 - 3.5
    clamp = box(x0, x0 + 3, -12, 0, zs - 5, zs + 5)
    arm = box(x0, x0 + 3, -9, -3, -14, zs)
    cup_c = (-6.0, -14.0)                                 # (y, z) of the speaker centre in the pod
    cup = cyl_x(d + 3.2, x0, x0 + th + 2.0, *cup_c)
    cup = cup.cut(cyl_x(d + 0.6, x0 - 0.1, x0 + th + 0.4, *cup_c))   # open towards the head side
    pod = clamp.union(arm).union(cup)
    pod = pod.cut(cyl_x(M3_TAP, x0 - 1, x0 + 4, -6.0, zs))
    pod = pod.cut(box(x0 + th + 0.4 - 0.01, x0 + th + 2.1, -7.0, -5.0, -16, -12))   # wire hole in the cup back
    return pod, cup_c


def pod_on_temple(u):
    """Speaker pod with its screw u mm behind the pivot (temple frame)."""
    pod, _ = speaker_pod()
    return pod.translate((0, -u + 6.0, 0))


# =====================================================================
# Assembly + export
# =====================================================================
def assembly(saddle_name="M", splay=6.0, spk_u=86.0, angles=None):
    """Everything placed on the head (dict of name -> shape)."""
    angles = angles or {k: m.a_start for k, m in MOUNTS.items()}
    parts = {"frame": build_frame()}
    cr, sb = build_cradles(), sensor_bodies()
    for k, m in MOUNTS.items():
        parts[f"cradle_{k}"] = placed(cr[k], m, angles[k])
        parts[f"sensor_{k}"] = placed(sb[k], m, angles[k])
    for s, n in ((-1, "L"), (1, "R")):
        parts[f"tof_{n}"] = tof_place(tof_board_local(), s)
        tl = temple(s).union(pod_on_temple(spk_u))
        parts[f"temple_{n}"] = temple_place(tl if s > 0 else tl.mirror("YZ"), s, splay)
    parts["saddle"] = saddle(next(sd for sd in SADDLES if sd.name == saddle_name))
    return parts


def print_parts():
    """Every printed part, in its print orientation (bottom face on z = 0)."""
    def drop(s):
        bb = s.val().BoundingBox()
        return s.translate((-bb.xmin, -bb.ymin, -bb.zmin))
    out = {}
    out["frame"] = drop(build_frame().rotate((0, 0, 0), (1, 0, 0), 90))       # back face (y = 14) on the bed
    cr = build_cradles()
    for k in cr:
        out[f"cradle_{k}"] = drop(cr[k].rotate((0, 0, 0), (1, 0, 0), -90))   # sensing face on the bed
    for s, n in ((1, "R"), (-1, "L")):
        tl = temple(s) if s > 0 else temple(s).mirror("YZ")
        out[f"temple_{n}"] = drop(tl.rotate((0, 0, 0), (0, 1, 0), -90 * s))  # flat, inner face on the bed
    pod, _ = speaker_pod()
    for n in ("L", "R"):
        out[f"speaker_pod_{n}"] = drop(pod.rotate((0, 0, 0), (0, 1, 0), 90))   # clamp face on the bed... cup up
    for sd in SADDLES:
        out[f"saddle_{sd.name}"] = drop(saddle(sd).rotate((0, 0, 0), (1, 0, 0), 180))   # plate on the bed
    return out


def main(out_dir="exports"):
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    pp = print_parts()
    for name, s in pp.items():
        export(s, str(out / f"v2_{name}"))
    asm = assembly()
    whole = None
    for s in asm.values():
        whole = s if whole is None else whole.add(s.vals())
    cq.exporters.export(whole, str(out / "v2_glasses_assembled.step"))
    bb = asm["frame"].val().BoundingBox()
    print(f"frame: {bb.xlen:.1f} wide x {bb.zlen:.1f} tall x {bb.ylen:.1f} deep; camera at x = {X_CAM:+.1f} mm,"
          f" HC-SR04 at x = {X_HC:+.1f} mm")
    return 0


if __name__ == "__main__":
    sys.exit(main())
