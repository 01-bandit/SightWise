r"""SightWise sensor frame (D42): ONE printed part that sits on a bought plastic glasses frame.

   front view (wearer's right on the right)
   ┌──────────────────────── brow enclosure ─────────────────────────┐
   [ToF L]  wires + Y-splits inside, one cable out of the left end  [ToF R]
   └───────┬──────────────────────┬──────────────┬──────────┬────────┘
           │   ( o )  HC  ( o )   │              │ [ cam ]  │
           └──────────────────────┘ (nose bridge)  └──────────┘ (top outer corner of the right lens)

  * Brow enclosure: sits on the frame's top rim (10 mm channel underneath + foam strips + 3 zip
    ties), holds both VL53L0X boards in pockets at its ends (level, 11° outward, slide in from the
    top), and carries every wire in an inner tunnel to ONE cable exit at the left end.
  * HC-SR04 housing over the nose bridge, built in at 7° down; camera housing at the top outer
    corner of the right lens, built in at 13° down. Both openings are tight: Ø18 holes for the
    Ø16 transducers, a 12 x 13.5 mm window for the 10.8 mm lens block. Angles change ±4° with the
    printed wedge shims behind the boards; boards go in from the back, a cover snaps in.
  * Speaker pods clamp onto the frame's arms (separate parts).

Head coordinates (anthro.py): X right, Y forward, Z up, origin between the corneas.
Rule: never undersize. Pockets use the larger of the researched sizes in parts.py + FIT.
"""
import math
import sys
from dataclasses import dataclass
from pathlib import Path

import cadquery as cq

from geom import box, cyl_x, cyl_y, cyl_z, export
from parts import (CAM3, CAM3_FOV, CAM3_LENS_BLOCK, CAM3_LENS_XY, FIT, HCSR04, HCSR04_BACK, HCSR04_CAN_D,
                   HCSR04_CAN_PITCH, HCSR04_CRYSTAL, M2_TAP, M3_CLEAR, M3_TAP, SPEAKER, TOF)

WALL = 1.6


# =====================================================================
# the glasses frame the part sits on (bought; size unknown until Dec 1)
# =====================================================================
@dataclass(frozen=True)
class Frame:
    name: str
    lens_w: float
    bridge: float
    temple: float
    lens_h: float
    rim_w: float          # rim width seen from the front
    rim_t: float          # rim thickness front-back
    arm_t: float
    arm_h: float
    lens_cz: float = 2.0  # lens centre height relative to the pupils


FRAMES = (Frame("bought plastic ~52-18-140", 52, 18, 140, 40, 4.5, 4.5, 3.5, 6.5),
          Frame("thin plastic 50-18-140", 50, 18, 140, 38, 3.5, 3.0, 2.5, 5.0),
          Frame("chunky plastic 55-19-145", 55, 19, 145, 44, 6.0, 7.5, 5.0, 9.0))
RIM_Y0 = 12.0             # rim back face 12 mm in front of the corneas (vertex distance)


def rim_top(fr):
    return fr.lens_cz + fr.lens_h / 2 + fr.rim_w


def hinge_x(fr):
    return fr.bridge / 2 + fr.lens_w + fr.rim_w + 2.0


def glasses_solid(fr, splay=4.0):
    y0, y1 = RIM_Y0, RIM_Y0 + fr.rim_t
    out = None
    for s in (-1, 1):
        cx, zc = s * (fr.bridge / 2 + fr.lens_w / 2), fr.lens_cz
        ring = box(cx - fr.lens_w / 2 - fr.rim_w, cx + fr.lens_w / 2 + fr.rim_w, y0, y1, zc - fr.lens_h / 2 - fr.rim_w,
                   rim_top(fr)).cut(box(cx - fr.lens_w / 2, cx + fr.lens_w / 2, y0 - 1, y1 + 1, zc - fr.lens_h / 2, zc + fr.lens_h / 2))
        out = ring if out is None else out.union(ring)
        hx, z_arm = s * hinge_x(fr), rim_top(fr) - fr.rim_w - 4.0
        arm = box(-fr.arm_t / 2, fr.arm_t / 2, -fr.temple, 0, z_arm - fr.arm_h / 2, z_arm + fr.arm_h / 2)
        out = out.union(arm.rotate((0, 0, 0), (0, 0, 1), s * splay).translate((hx, y0 + fr.rim_t / 2, 0)))
        out = out.union(box(min(hx, s * (hinge_x(fr) - 4)), max(hx, s * (hinge_x(fr) - 4)), y0, y1,
                            z_arm - fr.arm_h / 2, z_arm + fr.arm_h / 2))
    return out.union(box(-fr.bridge / 2 - 1, fr.bridge / 2 + 1, y0, y1, fr.lens_cz + 6.0, fr.lens_cz + 9.0))


def arm_pose(fr, side, u, splay=4.0):
    a = math.radians(side * splay)
    hx, z_arm = side * hinge_x(fr), rim_top(fr) - fr.rim_w - 4.0
    return (hx + u * math.sin(a), RIM_Y0 + fr.rim_t / 2 - u * math.cos(a), z_arm), side * splay


# =====================================================================
# layout (relative to the rim top RT, so the part follows whatever frame is bought)
# =====================================================================
X_END = 66.0              # brow enclosure spans -66 … +66
Y_BACK, Y_FRONT = 9.5, 26.0   # back face = the rim's back plane minus 2.5 mm: no rear lip (it hit the forehead)
CH = (9.5, 19.5)          # rim sits under the bar against a front lip (10 mm: rims 3-8 mm + foam tape)
LIP = 5.0                 # channel depth below the rim top
TOP = 15.0                # enclosure height above the rim top (ToF pockets fit above the camera housing)
TUN = (11.5, 17.5, 2.0, 8.0)   # wire tunnel: y0, y1, z0, z1 (z above RT)
TIES = (-32.0, 28.0)      # zip ties: down a slot in front of the rim, under it, up behind it, over the bar

TOF_X, TOF_Y, TOF_YAW = 52.0, 34.0, 11.0   # pockets stand fully in front of the bar's face
TOF_P = (TOF.w / 2 + FIT, TOF.h / 2 + FIT, 4.6)   # pocket half-width, half-height, depth behind the front wall
TOF_ZC = TOP - (TOF_P[1] + WALL)                  # pocket centre height above RT (block top flush with the bar)
TOF_WIN = (10.0, 12.0)
TOF_CHIP_Y = -WALL - 0.2 + 1.0                    # chip front (1 mm tall) in the pocket frame

HC_TILT, CAM_TILT = 7.0, 13.0
HC_ORIGIN = (0.0, 36.5)          # (x, y) of the HC housing's front-face centre
CAM_ORIGIN = (47.0, 33.5)        # (x, y) of the camera housing's front-face centre (window centre)
HC_HOLE = HCSR04_CAN_D + 2.0     # Ø18: Ø16 can + 1 mm all round (tilt ±4° + clone pitch 25-27)
CAM_WIN = (12.0, 13.5)           # lens window w x h (10.8 block + ~0.6 each side; covers the lens-centre spread)
SHIM_ROOM_HC, SHIM_ROOM_CAM = 3.0, 2.2   # strips/washers push one edge of the board back by up to ~2 mm + foam
HC_PADS = (16.0, 2.0)            # front pads at the 4 corners: from |x| = 16 to the wall, 2 mm tall


# =====================================================================
# sensor housings (local: origin = front-face centre, +Y = looking direction, board in XZ)
# =====================================================================
def hc_dims():
    ix, iz = HCSR04.w / 2 + FIT, HCSR04.h / 2 + FIT
    pcb_front = -(2.0 + HCSR04_CRYSTAL)           # 2 mm front plate + room for the crystal can
    back_in = pcb_front - HCSR04.t - HCSR04_BACK - SHIM_ROOM_HC
    return ix, iz, pcb_front, back_in


def hc_housing_local():
    ix, iz, pcb_front, back_in = hc_dims()
    h = box(-ix - WALL, ix + WALL, back_in, 0.0, -iz - WALL, iz + WALL)
    h = h.cut(box(-ix, ix, back_in - 1, -2.0, -iz, iz))                       # interior, open at the back
    for s in (-1, 1):
        h = h.cut(cyl_y(HC_HOLE, -2.1, 0.1, s * HCSR04_CAN_PITCH / 2, 0.0))
    h = h.cut(box(-6.5, 6.5, back_in + 0.5, pcb_front + 2.0, iz - 0.1, iz + WALL + 0.1))   # wires up (pins on the top edge)
    for sx in (-1, 1):           # 4 corner pads hold the PCB 4 mm behind the front plate (clear of cans + crystal);
        for sz in (-1, 1):       # a shim strip on the top or bottom pads tilts the board ±2/4°
            x0, x1 = sorted((sx * HC_PADS[0], sx * ix))
            z0, z1 = sorted((sz * iz, sz * (iz - HC_PADS[1])))
            h = h.union(box(x0, x1, pcb_front, -2.0 + 0.01, z0, z1))
    return h


def hc_board_local(pitch=HCSR04_CAN_PITCH):
    _, _, pcb_front, _ = hc_dims()
    b = box(-HCSR04.w / 2, HCSR04.w / 2, pcb_front - HCSR04.t, pcb_front, -HCSR04.h / 2, HCSR04.h / 2)
    b = b.union(box(-HCSR04.w / 2 + 3, HCSR04.w / 2 - 3, pcb_front - HCSR04.t - HCSR04_BACK, pcb_front - HCSR04.t,
                    -HCSR04.h / 2 + 2, HCSR04.h / 2 - 2))                       # chips on the back
    b = b.union(box(-4.0, 4.0, pcb_front, pcb_front + HCSR04_CRYSTAL, -HCSR04.h / 2 + 1, -HCSR04.h / 2 + 6))   # crystal
    for s in (-1, 1):
        b = b.union(cyl_y(HCSR04_CAN_D, pcb_front, pcb_front + HCSR04.top, s * pitch / 2, 0.0))
    b = b.union(box(-5.0, 5.0, pcb_front - HCSR04.t, pcb_front, HCSR04.h / 2, HCSR04.h / 2 + 5.0))  # pins cut to 3 mm + solder
    return b


def cam_dims():
    lx, lz = CAM3_LENS_XY
    x0, x1 = -lx - 0.5, CAM3.w - lx + 0.5
    z0, z1 = -lz - 0.5, CAM3.h - lz + 0.5
    pcb_front = -(WALL + 3.0)
    back_in = pcb_front - CAM3.t - 2.5 - SHIM_ROOM_CAM - 0.6       # FFC connector on the back + shims
    return x0, x1, z0, z1, pcb_front, back_in


def cam_housing_local():
    x0, x1, z0, z1, pcb_front, back_in = cam_dims()
    lx, lz = CAM3_LENS_XY
    h = box(x0 - WALL, x1 + WALL, back_in, 0.0, z0 - WALL, z1 + WALL)
    h = h.cut(box(x0, x1, back_in - 1, -WALL, z0, z1))
    w, hh = CAM_WIN
    h = h.cut(box(-w / 2, w / 2, -WALL - 0.1, 0.1, -hh / 2 + 0.25, hh / 2 + 0.25))
    for hx, hz in CAM3.holes:                                      # 4 standoffs, M2 from the back
        x, z = hx - lx, hz - lz
        h = h.union(cyl_y(4.5, pcb_front, -WALL + 0.01, x, z))
        h = h.cut(cyl_y(M2_TAP, pcb_front - 0.1, -WALL - 0.5, x, z))
    h = h.cut(box(-9.0, 9.0, back_in - 0.1, pcb_front - CAM3.t + 0.5, z0 - WALL - 0.1, z0 + 0.1))   # FFC out the bottom
    return h


def cam_board_local():
    lx, lz = CAM3_LENS_XY
    _, _, _, _, pcb_front, _ = cam_dims()
    b = box(-lx, CAM3.w - lx, pcb_front - CAM3.t, pcb_front, -lz, CAM3.h - lz)
    b = b.union(box(-CAM3_LENS_BLOCK / 2, CAM3_LENS_BLOCK / 2, pcb_front, pcb_front + CAM3.top,
                    -CAM3_LENS_BLOCK / 2, CAM3_LENS_BLOCK / 2))
    b = b.union(box(-9.0, 9.0, pcb_front - CAM3.t - 2.5, pcb_front - CAM3.t, -lz, -lz + 5.5))      # FFC connector
    return b


def tilt(shape, deg):
    """Look down by deg (front edge goes down): rotate about X through the local origin."""
    return shape.rotate((0, 0, 0), (1, 0, 0), -deg)


# =====================================================================
# ToF pocket (local: origin = window front centre, +Y = looking direction, board in XZ)
# =====================================================================
def tof_block_local():
    px, pz, pd = TOF_P
    blk = box(-px - WALL, px + WALL, -11.0, 0.0, -pz - WALL, pz + WALL)
    blk = blk.cut(box(-px, px, -WALL - pd, -WALL, -pz, pz + WALL + 0.1))              # pocket, open on top
    # straight 10 x 12 window: the chip sits ~2.4 mm behind the outer face, so a 25° cone needs ~1 mm more
    # than the chip; 10 x 12 also covers chip positions ±2 mm on clone boards (a flare left knife edges)
    return blk.cut(box(-TOF_WIN[0] / 2, TOF_WIN[0] / 2, -WALL - 0.1, 0.1, -TOF_WIN[1] / 2, TOF_WIN[1] / 2))


def tof_board_local():
    px, pz, pd = TOF_P
    return box(-TOF.w / 2, TOF.w / 2, -WALL - pd + 0.2, -WALL - 0.2, -TOF.h / 2, TOF.h / 2)


def tof_place(shape, side, rt):
    return (shape.rotate((0, 0, 0), (0, 0, 1), -side * TOF_YAW)
            .translate((side * TOF_X, TOF_Y, rt + TOF_ZC)))


# =====================================================================
# the one-piece frame part
# =====================================================================
def hc_place(shape, rt):
    _, iz, _, _ = hc_dims()
    return tilt(shape, HC_TILT).translate((HC_ORIGIN[0], HC_ORIGIN[1], rt - LIP - iz - WALL + 2.0))


def cam_place(shape, rt):
    _, _, _, z1, _, _ = cam_dims()
    return tilt(shape, CAM_TILT).translate((CAM_ORIGIN[0], CAM_ORIGIN[1], rt - LIP - z1 - WALL + 2.0))


def hc_top():
    ix, iz, _, _ = hc_dims()
    return ix + WALL, iz + WALL


def cam_top():
    x0, x1, _, z1, _, _ = cam_dims()
    return (x1 - x0) / 2 + WALL, z1 + WALL, (x0 + x1) / 2


def _top_wedge(place, half_w, z_top, rt, x_mid=0.0):
    """45° wedge on top of a housing, from the bar's front face to the housing's front edge.

    The part prints upside down: without it, the housing's top (sticking out in front of the bar)
    would be a flat shelf hanging in the air. Built in the housing's local frame, then placed with it.
    """
    depth = 16.0                                    # long enough to reach back into the bar
    prof = (cq.Workplane("YZ").polyline([(0.0, z_top - 0.5), (-depth, z_top - 0.5), (-depth, z_top + depth)])
            .close().extrude(2 * half_w).translate((x_mid - half_w, 0, 0)))
    w = place(prof, rt)
    return w.intersect(box(-200, 200, Y_BACK, 200, -200, rt + TOP))


def build_part(fr=FRAMES[0]):
    rt = rim_top(fr)
    bar = box(-X_END, X_END, Y_BACK, Y_FRONT, rt - LIP, rt + TOP)
    bar = bar.edges("|Z").edges(">Y").fillet(4.0)
    for s in (-1, 1):
        bar = bar.union(tof_place(tof_block_local(), s, rt))
    bar = bar.union(hc_place(hc_housing_local(), rt)).union(cam_place(cam_housing_local(), rt))
    hw, hz = hc_top()
    cw, cz, cxm = cam_top()
    bar = bar.union(_top_wedge(hc_place, hw, hz, rt)).union(_top_wedge(cam_place, cw, cz, rt, cxm))
    # rim channel underneath
    bar = bar.cut(box(-X_END - 1, X_END + 1, CH[0] - 5.0, CH[1], rt - LIP - 1, rt))
    # wire tunnel along the bar, stem down to the HC housing, branches to both ToF pockets
    y0, y1, z0, z1 = TUN
    bar = bar.cut(box(-X_END + 3.0, X_END - 6.0, y0, y1, rt + z0, rt + z1))
    bar = bar.cut(box(-6.0, 6.0, y0, 24.5, rt + z0, rt + z1))
    bar = bar.cut(box(-6.0, 6.0, CH[1] + 1.5, 24.5, rt - LIP - 3.0, rt + z0 + 0.1))
    for s in (-1, 1):
        x0, x1 = sorted((s * (TOF_X - 14.0), s * (TOF_X - 2.0)))
        bar = bar.cut(box(x0, x1, y0, 25.0, rt + z0, rt + z1))
    bar = bar.cut(cyl_x(6.5, -X_END - 1, -X_END + 3.5, (y0 + y1) / 2, rt + (z0 + z1) / 2))   # the one cable exit
    # re-cut the sensor pockets/interiors that the bar may have filled
    for s in (-1, 1):
        px, pz, pd = TOF_P
        bar = bar.cut(tof_place(box(-px, px, -WALL - pd, -WALL, -pz, pz + 30.0), s, rt))
        bar = bar.cut(tof_place(box(-TOF_WIN[0] / 2, TOF_WIN[0] / 2, -WALL - 0.1, 3.0, -TOF_WIN[1] / 2, TOF_WIN[1] / 2), s, rt))
    ix, iz, _, back_in = hc_dims()
    bar = bar.cut(hc_place(box(-ix, ix, back_in - 1, -2.0, -iz, iz), rt))
    cx0, cx1, cz0, cz1, cpf, cbi = cam_dims()
    bar = bar.cut(cam_place(box(cx0, cx1, cbi - 1, cpf - 0.01, cz0, cz1), rt))
    # zip-tie slots in front of the rim, top to bottom (the tie comes back up behind the rim)
    for x in TIES:
        bar = bar.cut(box(x - 1.6, x + 1.6, CH[1] + 1.5, CH[1] + 3.3, rt - LIP - 1, rt + TOP + 1))
    return bar


# =====================================================================
# small separate parts: back covers, shims, speaker pods
# =====================================================================
def hc_cover():
    ix, iz, _, back_in = hc_dims()
    c = box(-ix - WALL, ix + WALL, back_in - WALL, back_in, -iz - WALL, iz + WALL)
    c = c.union(box(-ix + 0.2, ix - 0.2, back_in, back_in + 2.0, -iz + 0.2, iz - 0.2).cut(
        box(-ix + 1.4, ix - 1.4, back_in - 1, back_in + 3, -iz + 1.4, iz - 1.4)))      # snap-in lip
    return c


def cam_cover():
    x0, x1, z0, z1, _, back_in = cam_dims()
    c = box(x0 - WALL, x1 + WALL, back_in - WALL, back_in, z0 - WALL, z1 + WALL)
    c = c.union(box(x0 + 0.2, x1 - 0.2, back_in, back_in + 1.5, z0 + 0.2, z1 - 0.2).cut(
        box(x0 + 1.4, x1 - 1.4, back_in - 1, back_in + 3, z0 + 1.4, z1 - 1.4)))
    c = c.cut(box(-9.0, 9.0, back_in - WALL - 0.1, back_in + 2, z0 - WALL - 0.1, z0 + 2.0))     # FFC notch
    return c


def hc_shim(t):
    """Strip laid on the top or bottom pads (45 x 2 mm): t = 1.1 / 1.76 / 2.43 mm. Same strip on both
    pads = 0°; 1.1 on one + 1.76 on the other = 2°; 1.1 + 2.43 = 4° (19 mm between the pad rows)."""
    return box(0, HCSR04.w - 1.0, 0, HC_PADS[1], 0, t)


def cam_washer(t):
    """Washer on a camera standoff (Ø5 / Ø2.6): t = 1.1 / 1.55 / 2.0 mm. Thicker pair on one row =
    ±2° / ±4° (12.5 mm between the rows). Tiny: print these with a brim."""
    return cyl_z(5.0, 0, t, 2.5, 2.5).cut(cyl_z(2.6, -1, t + 1, 2.5, 2.5))


SLOT_W, SLOT_H, POD_WALL, POD_INNER = 5.6, 9.6, 2.4, 1.2


def _arm_clamp(y0, y1):
    xo = SLOT_W / 2 + POD_WALL + 1.6
    c = box(-SLOT_W / 2 - POD_INNER, xo, y0, y1, -SLOT_H / 2 - POD_WALL, SLOT_H / 2 + POD_WALL)
    c = c.cut(box(-SLOT_W / 2, SLOT_W / 2, y0 - 1, y1 + 1, -SLOT_H / 2, SLOT_H / 2))
    return c.cut(cyl_x(M3_TAP, SLOT_W / 2 - 0.1, xo + 0.1, (y0 + y1) / 2, 0)), xo


def speaker_pod_local():
    """Arm clamp + drop arm on the outer side + a cup looking at the head (open-ear)."""
    clamp, xo = _arm_clamp(-12.0, 0.0)
    d, th = SPEAKER
    cup_c = (-6.0, -28.0)
    arm = box(xo - 3.0, xo, -9.0, -3.0, cup_c[1], -SLOT_H / 2)
    x0 = xo - 3.0
    cup = cyl_x(d + 3.2, x0, x0 + th + 2.0, *cup_c).cut(cyl_x(d + 0.6, x0 - 0.1, x0 + th + 0.4, *cup_c))
    cup = cup.cut(box(x0 + th + 0.3, x0 + th + 2.1, -7.0, -5.0, cup_c[1] + 8, cup_c[1] + 12))
    return clamp.union(arm).union(cup), (x0, cup_c)


def pod_on_arm(shape, fr, side, u, splay=4.0):
    (x, y, z), ang = arm_pose(fr, side, u, splay)
    s = shape if side > 0 else shape.mirror("YZ")
    return s.rotate((0, 0, 0), (0, 0, 1), ang).translate((x, y, z))


SPK_U = 76.0


# =====================================================================
# assembly + print parts
# =====================================================================
def assembly(fr=FRAMES[0], splay=4.0, spk_u=SPK_U, pitch=HCSR04_CAN_PITCH):
    rt = rim_top(fr)
    a = {"part": build_part(fr),
         "hc_board": hc_place(hc_board_local(pitch), rt), "cam_board": cam_place(cam_board_local(), rt),
         "hc_cover": hc_place(hc_cover(), rt), "cam_cover": cam_place(cam_cover(), rt)}
    for s, n in ((-1, "L"), (1, "R")):
        a[f"tof_{n}"] = tof_place(tof_board_local(), s, rt)
        a[f"spkpod_{n}"] = pod_on_arm(speaker_pod_local()[0], fr, s, spk_u, splay)
    return a


def print_parts(fr=FRAMES[0]):
    def drop(s):
        bb = s.val().BoundingBox()
        return s.translate((-bb.xmin, -bb.ymin, -bb.zmin))
    out = {"frame_part": drop(build_part(fr).rotate((0, 0, 0), (1, 0, 0), 180)),    # upside down: flat top on the bed
           "hc_cover": drop(hc_cover().rotate((0, 0, 0), (1, 0, 0), 90)),           # outer face on the bed
           "cam_cover": drop(cam_cover().rotate((0, 0, 0), (1, 0, 0), 90))}
    for t in (1.1, 1.76, 2.43):
        out[f"hc_shim_{t:.2f}"] = drop(hc_shim(t))
    for t in (1.1, 1.55, 2.0):
        for k in range(4):
            out[f"cam_washer_{t:.2f}_{k}"] = drop(cam_washer(t))
    for s, n in ((-1, "L"), (1, "R")):
        q = speaker_pod_local()[0]
        q = q if s > 0 else q.mirror("YZ")
        out[f"spkpod_{n}"] = drop(q.rotate((0, 0, 0), (0, 1, 0), 90 * s))
    return out


def main(out_dir="exports"):
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    for name, s in print_parts().items():
        export(s, str(out / name))
    bb = build_part().val().BoundingBox()
    print(f"frame part: {bb.xlen:.1f} wide x {bb.zlen:.1f} tall x {bb.ylen:.1f} deep")
    return 0


if __name__ == "__main__":
    sys.exit(main())
