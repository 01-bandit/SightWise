r"""SightWise v3 frame (D39): a slim sensor bar that clamps onto the user's OWN glasses.

    front view                        side view (wearer's right)
    .----------------------------.         ___ cover
   (   HC-SR04  ( o )( o )  [cam] )       |   |  bar (HC-SR04 + camera in tilting holders)
    '------------------------------'      |___|  bar sits ON the top rim, clamp underneath
       \_clamp_/          \_clamp_/      [ U ]<- clamp grips the glasses' top rim (screw + foam)
   ToF pod on each temple arm, right behind the hinge, 11° outward, level
   speaker pod on each temple arm, in front of the ear

  * Bar: 96 x 36 mm (+2 mm cover), rounded ends. HC-SR04 and camera keep their tilting holders
    (the glasses' own tilt is unknown, so the angles MUST stay adjustable). Lock screws are under
    the cover; the harness duct is under the cover too, so the top looks plain.
  * Two clamps (separate parts) screw under the bar's end walls and grip the top rim over each
    lens: a 10 mm channel, foam on the back wall, an M3 screw pushing from the front. Any rim
    2-8 mm thick and up to 10 mm tall fits (jaw screw M3x20: up to 11 mm of travel).
  * ToF pods and speaker pods clip onto the temple arms (5 x 10 mm slot + M3 set screw + foam):
    any arm up to 5 mm thick and 9 mm tall.
  * The elastic band hooks through the bar's two end loops and holds the weight on a foam
    brow pad, so the glasses' nose pads don't carry the sensors.

Axes: bar coordinates are those of glasses.py (X right, Y forward, Z up; bar bottom z = 0,
back face y = 14). bar_to_head() moves them onto the head model of anthro.py.
"""
import math
import sys
from dataclasses import dataclass, replace
from pathlib import Path

import cadquery as cq

import glasses as g
import front_pod as fp
from geom import box, cyl_x, cyl_y, cyl_z, export
from parts import CAM3, FIT, HCSR04, M3_CLEAR, M3_TAP, SPEAKER, TOF

# ---- a lower bar than glasses.py: thinner bottom plate, pivots lower, 35 mm tall ----
g.BOT = 2.4
g.Z_P = 20.0
g.Z_HI = 35.8
BOT, Z_P, Z_HI, TOP = g.BOT, g.Z_P, g.Z_HI, g.TOP
Y_BACK, BACKPL, Y_P, Y_FRONT = g.Y_BACK, g.BACKPL, g.Y_P, g.Y_FRONT
X_MID = g.X_MID                    # bar spans -48 … +48
COVER_T = 2.0
DUCT_H = 5.0                       # duct + bosses height under the cover
LOOP = (8.0, 26.5)                 # band loop at each end: depth (x), slot height for a 25 mm band
CLAMP_X = 46.0                     # clamps under the end walls
CLAMP_SCREW = (2.0, 25.5)          # (outward x offset from the clamp centre, y) of the screw into the bar

g.MOUNTS["camera"] = replace(g.MOUNTS["camera"], a_max=25)   # 30° would pinch the FFC under the lower bar


# =====================================================================
# glasses (the user's own; size unknown → three variants are checked)
# =====================================================================
@dataclass(frozen=True)
class Frame:
    name: str
    lens_w: float        # e.g. 52 in "52□18-140"
    bridge: float        # e.g. 18
    temple: float        # e.g. 140
    lens_h: float        # lens height
    rim_w: float         # rim width seen from the front
    rim_t: float         # rim thickness front-back
    arm_t: float         # temple arm thickness
    arm_h: float         # temple arm height
    lens_cz: float = 2.0  # lens centre height relative to the pupils


# FRAMES[0] is the design case: the cheap plastic frame the user will buy only for SightWise (size
# unknown, typical 52-18-140). The user's own thin metal pair (read from his photos, 2026-11-30) stays as a
# size reference; the thick plastic frame is the other extreme the clamp must still grip.
FRAMES = (Frame("bought plastic ~52-18-140", 52, 18, 140, 40, 4.5, 4.5, 3.5, 6.5),
          Frame("user's thin metal ~48-20-140 (size ref)", 48, 20, 140, 36, 1.8, 2.0, 1.6, 3.0, lens_cz=-5.0),
          Frame("thick plastic 55-19-145", 55, 19, 145, 44, 6.5, 7.5, 5.0, 9.0))
RIM_Y = (12.0, None)              # rim back face 12 mm in front of the corneas (vertex distance)


def rim_top(fr: Frame):
    return fr.lens_cz + fr.lens_h / 2 + fr.rim_w


def hinge_x(fr: Frame):
    return fr.bridge / 2 + fr.lens_w + fr.rim_w + 2.0


def glasses_solid(fr: Frame, splay=4.0):
    """Front (two rims + bridge) and two temple arms, in head coordinates."""
    y0, y1 = RIM_Y[0], RIM_Y[0] + fr.rim_t
    out = None
    for s in (-1, 1):
        cx = s * (fr.bridge / 2 + fr.lens_w / 2)
        zc = fr.lens_cz
        outer = box(cx - fr.lens_w / 2 - fr.rim_w, cx + fr.lens_w / 2 + fr.rim_w, y0, y1,
                    zc - fr.lens_h / 2 - fr.rim_w, rim_top(fr))
        inner = box(cx - fr.lens_w / 2, cx + fr.lens_w / 2, y0 - 1, y1 + 1, zc - fr.lens_h / 2, zc + fr.lens_h / 2)
        ring = outer.cut(inner)
        out = ring if out is None else out.union(ring)
        # end piece + temple arm (straight, splayed outwards, ear bend ignored)
        hx = s * hinge_x(fr)
        z_arm = rim_top(fr) - fr.rim_w - 4.0
        arm = box(-fr.arm_t / 2, fr.arm_t / 2, -fr.temple, 0, z_arm - fr.arm_h / 2, z_arm + fr.arm_h / 2)
        arm = arm.rotate((0, 0, 0), (0, 0, 1), s * splay).translate((hx, y0 + fr.rim_t / 2, 0))
        out = out.union(arm).union(box(min(hx, s * (hinge_x(fr) - 4)), max(hx, s * (hinge_x(fr) - 4)),
                                       y0, y1, z_arm - fr.arm_h / 2, z_arm + fr.arm_h / 2))
    out = out.union(box(-fr.bridge / 2 - 1, fr.bridge / 2 + 1, y0, y1, fr.lens_cz + 6.0, fr.lens_cz + 9.0))
    return out


def arm_pose(fr: Frame, side, u, splay=4.0):
    """Point on a temple arm u mm behind the hinge: (x, y, z) of the arm centre + arm direction angle."""
    a = math.radians(side * splay)
    hx = side * hinge_x(fr)
    z_arm = rim_top(fr) - fr.rim_w - 4.0
    return (hx + u * math.sin(a), RIM_Y[0] + fr.rim_t / 2 - u * math.cos(a), z_arm), side * splay


def bar_to_head(shape, fr: Frame):
    """The bar rests on the clamps, the clamps' channel ceiling rests on the rim top."""
    return shape.translate((0, 0, rim_top(fr) + CLAMP_PLATE))


# =====================================================================
# the bar
# =====================================================================
def _rounded_box(x0, x1, y0, y1, z0, z1, r_vert=6.0, r_top=2.5):
    """Box with its FRONT vertical edges and top-front edge rounded. The back stays square: it is
    the print's first layer, and a rounded edge there would hang over the bed."""
    b = cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))
    b = b.edges("|Z").edges(">Y").fillet(r_vert)
    return b.edges(">Z").edges(">Y").fillet(r_top)


def ffc_solids(margin=0.0):
    """Camera ribbon inside the bar: under the camera, then on edge behind the cradles, out the right end."""
    m = margin
    under = box(g.X_CAM - 9 - m, g.X_CAM + 9 + m, 17.4, Y_P - 3.5, BOT, BOT + 0.6 + m)
    run = box(g.X_CAM - 9 - m, X_MID + LOOP[0] + 2, 17.0 - m, 18.6 + m, BOT - m, BOT + 17 + m)
    return under.union(run)


def build_bar():
    f = _rounded_box(-X_MID, X_MID, Y_BACK, Y_FRONT, 0, Z_HI, r_vert=5.0, r_top=2.0)
    # band loops behind the end walls (rounded, slot for a 25 mm elastic band)
    for s in (-1, 1):
        x0, x1 = sorted((s * (X_MID - 4.0), s * (X_MID + LOOP[0])))
        loop = _rounded_box(x0, x1, Y_BACK, Y_BACK + 11.0, 3.0, Z_HI - 3.0, r_vert=3.0, r_top=1.5)
        xs0, xs1 = sorted((s * (X_MID + 1.0), s * (X_MID + 4.5)))
        loop = loop.cut(box(xs0, xs1, Y_BACK - 1, Y_BACK + 12, (Z_HI - LOOP[1]) / 2, (Z_HI + LOOP[1]) / 2))
        f = f.union(loop)
    # duct (under the cover): sloped front face, nothing faces backwards in the print
    zb = Z_HI - 0.5
    dy1 = 29.0
    profile = [(Y_BACK, zb), (dy1, zb), (dy1, Z_HI + DUCT_H), (dy1 - 2.0, Z_HI + DUCT_H),
               (dy1 - 2.0 - DUCT_H, Z_HI), (Y_BACK + 6.0, Z_HI), (Y_BACK + 6.0, Z_HI + DUCT_H), (Y_BACK, Z_HI + DUCT_H)]
    f = f.union(cq.Workplane("YZ").polyline(profile).close().extrude(2 * (X_MID - 3)).translate((-(X_MID - 3), 0, 0)))
    bosses = []
    for m, dx in ((g.MOUNTS["hcsr04"], HCSR04.w / 2 + FIT - fp.GROOVE + fp.CHEEK / 2),
                  (g.MOUNTS["camera"], CAM3.w / 2 + 0.6 + fp.CHEEK / 2)):
        bosses.append((m.x + dx, Y_P))
        f = f.union(box(m.x + dx - 3.5, m.x + dx + 3.5, dy1 - 1.0, Y_P + 3.5, Z_HI - 0.1, Z_HI + DUCT_H))
    f = f.cut(box(-200, 200, -100, Y_BACK, -100, 100))

    # bays
    f = f.cut(box(g.X_HC0, g.X_W0, Y_BACK + BACKPL, Y_FRONT + 1, BOT, Z_HI - TOP))
    f = f.cut(box(g.X_W0 + g.WALL_IN, g.X_CAM1, Y_BACK + BACKPL, Y_FRONT + 1, BOT, Z_HI - TOP))
    for m, half in ((g.MOUNTS["hcsr04"], g.HC_HALF), (g.MOUNTS["camera"], g.CAM_HALF)):
        for s in (-1, 1):
            xw = m.x + s * half
            if g.X_W0 - 0.1 < xw < g.X_W0 + g.WALL_IN + 0.1:
                x0, x1 = g.X_W0 - 0.1, g.X_W0 + g.WALL_IN + 0.1
            else:
                x0, x1 = sorted((xw - s * 0.1, xw + s * 2.25))
            f = f.cut(box(x0, x1, Y_P, Y_FRONT + 1, Z_P - 2.2, Z_P + 2.2))
            f = f.cut(cyl_x(4.4, x0, x1, Y_P, Z_P))
        f = f.cut(g._view_wedge(m, m.x - half + 0.01, m.x + half - 0.01))
    for bx, by in bosses:
        f = f.cut(cyl_z(M3_TAP, Z_HI - TOP - 1, Z_HI + DUCT_H + 0.1, bx, by))
    f = f.cut(box(g.X_HC - 6, g.X_HC + 6, Y_P - 5, Y_FRONT + 1, Z_HI - TOP - 0.1, Z_HI + 0.1))   # HC wires up
    f = f.cut(ffc_solids())
    # wire holes: left end (harness out + ToF L in), right end (ToF R in) into the duct
    for s in (-1, 1):
        x0, x1 = sorted((s * (X_MID - 5.5), s * (X_MID + 0.1)))
        f = f.cut(box(x0, x1, Y_BACK + 6.0, 26.0, Z_HI + 0.8, Z_HI + DUCT_H + 0.1))
    # clamp screws: tapped 6 mm up into the end walls
    for s in (-1, 1):
        f = f.cut(cyl_z(M3_TAP, -0.1, 6.0, s * (CLAMP_X + CLAMP_SCREW[0]), CLAMP_SCREW[1]))
    # cover locating holes (4 x Ø2.8, 3 mm deep) in the duct's solid back strip
    for x in (-38.0, 38.0):
        for y in (Y_BACK + 3.0,):
            f = f.cut(cyl_z(2.8, Z_HI + DUCT_H - 3.0, Z_HI + DUCT_H + 0.1, x, y))
    return f


def build_cover():
    """Plain top cover over the duct and lock screws: 2 pegs locate it, holes give screwdriver access."""
    z0 = Z_HI + DUCT_H
    c = _rounded_box(-X_MID + 1.0, X_MID - 1.0, Y_BACK, Y_P + 4.5, z0, z0 + COVER_T, r_vert=4.0, r_top=1.0)
    for x in (-38.0, 38.0):
        c = c.union(cyl_z(2.4, z0 - 2.5, z0 + 0.1, x, Y_BACK + 3.0))
    for m, dx in ((g.MOUNTS["hcsr04"], HCSR04.w / 2 + FIT - fp.GROOVE + fp.CHEEK / 2),
                  (g.MOUNTS["camera"], CAM3.w / 2 + 0.6 + fp.CHEEK / 2)):
        c = c.cut(cyl_z(6.0, z0 - 1, z0 + COVER_T + 1, m.x + dx, Y_P))    # screwdriver + head access
    return c


# =====================================================================
# clamp (bar coordinates, below z = 0)
# =====================================================================
CLAMP_PLATE = 2.0           # channel ceiling thickness: bar bottom sits this far above the rim top
CH = (6.0, 20.0)            # channel y range: 14 mm wide, rim back face at y 12
CH_DEPTH = 10.0


def build_clamp(side):
    """U clamp: the rim sits in a 14 mm channel; foam on the back jaw, an M3x20 in the front jaw
    pushes the rim back. One M3x10 from below (head in a pocket) holds the clamp to the bar."""
    cx = side * CLAMP_X
    blk = box(cx - 6.5, cx + 6.5, 3.5, 31.0, -CLAMP_PLATE - CH_DEPTH, 0.0)   # back jaw 2.5 (near the brow), front jaw 11
    blk = blk.cut(box(cx - 8.0, cx + 8.0, CH[0], CH[1], -CLAMP_PLATE - CH_DEPTH - 1, -CLAMP_PLATE))
    sx = cx + side * CLAMP_SCREW[0]
    blk = blk.cut(cyl_z(M3_CLEAR, -20, 1, sx, CLAMP_SCREW[1]))
    blk = blk.cut(box(sx - 3.0, sx + 3.0, CLAMP_SCREW[1] - 3.0, CLAMP_SCREW[1] + 3.0,
                      -CLAMP_PLATE - CH_DEPTH - 1, -4.0))                      # head pocket: 4 mm of plastic under the bar
    blk = blk.cut(cyl_y(M3_TAP, CH[1] - 0.1, 31.1, cx - side * 3.5, -CLAMP_PLATE - CH_DEPTH / 2 - 1.0))   # jaw screw
    return blk


# =====================================================================
# temple-arm pods: ToF and speaker (local: arm centre at the origin, arm along -Y)
# =====================================================================
SLOT_W, SLOT_H = 5.6, 9.6     # arm up to 5 mm thick and 9 mm tall + foam
POD_WALL = 2.4
POD_INNER = 1.2               # wall between the arm and the head: as thin as printable


def _arm_clamp(y0, y1):
    """Box around the arm with a slot through it along Y; set screw from the outer side (+X)."""
    xo = SLOT_W / 2 + POD_WALL + 1.6        # outer wall thicker: the set screw taps into it
    c = box(-SLOT_W / 2 - POD_INNER, xo, y0, y1, -SLOT_H / 2 - POD_WALL, SLOT_H / 2 + POD_WALL)
    c = c.cut(box(-SLOT_W / 2, SLOT_W / 2, y0 - 1, y1 + 1, -SLOT_H / 2, SLOT_H / 2))
    c = c.cut(cyl_x(M3_TAP, SLOT_W / 2 - 0.1, xo + 0.1, (y0 + y1) / 2, 0))
    return c, xo


def tof_pod_local():
    """ToF board on edge in a pocket beside the arm clamp, turned 11° outwards (side +1 = right)."""
    clamp, xo = _arm_clamp(-16.0, 0.0)
    half = g.TOF_HALF
    blk = box(-half - 2.0, half + 2.0, -6.5, 1.5, -15.5, 15.5)
    blk = blk.cut(box(-half, half, -g.TOF_DEPTH, 0.0, -TOF.w / 2 - FIT, 16.0))        # open on top
    blk = blk.cut(box(-5.0, 5.0, -0.1, 1.6, -7.0, 7.0))
    blk = blk.rotate((0, 0, 0), (0, 0, 1), -TOF_POD_YAW).translate((xo + half + 1.5, 2.0, 4.0))
    pod = clamp.union(blk).union(box(xo - 0.5, xo + 1.0, -8.0, -1.0, -SLOT_H / 2 - POD_WALL, SLOT_H / 2 + POD_WALL))
    face = ((xo + half + 1.5), 2.0, 4.0)
    return pod, face


def tof_pod_board_local():
    half = g.TOF_HALF
    b = box(-TOF.h / 2, TOF.h / 2, -g.TOF_DEPTH + 0.2, -0.2, -TOF.w / 2, TOF.w / 2)
    _, xo = _arm_clamp(-16.0, 0.0)
    return b.rotate((0, 0, 0), (0, 0, 1), -TOF_POD_YAW).translate((xo + half + 1.5, 2.0, 4.0))


def speaker_pod_local():
    """Arm clamp + a drop arm on the OUTER side + a cup whose open face looks at the head.
    (Between the arm and the head there is no room: the arm sits ~1 mm off the skin.)"""
    clamp, xo = _arm_clamp(-12.0, 0.0)
    d, th = SPEAKER
    cup_c = (-6.0, -28.0)
    arm = box(xo - 3.0, xo, -9.0, -3.0, cup_c[1], -SLOT_H / 2)
    x_cup0 = xo - 3.0                          # cup's open face (towards the head, -X)
    cup = cyl_x(d + 3.2, x_cup0, x_cup0 + th + 2.0, *cup_c)
    cup = cup.cut(cyl_x(d + 0.6, x_cup0 - 0.1, x_cup0 + th + 0.4, *cup_c))
    cup = cup.cut(box(x_cup0 + th + 0.3, x_cup0 + th + 2.1, -7.0, -5.0, cup_c[1] + 8, cup_c[1] + 12))
    return clamp.union(arm).union(cup), (x_cup0, cup_c)


# CSI-to-HDMI extension adapter (fallback if the long camera ribbon is too short): board ~25 x 20 mm,
# HDMI-A receptacle 15 x 6 mm on one short edge. The pod holds it upright along the right arm;
# the camera's own ribbon (stock 20 cm) reaches it from the bar's right end.
HDMI_BOARD = (25.0, 20.0, 1.6, 6.5)      # length (along the arm), height, PCB, tallest part incl. receptacle
HDMI_U = 30.0                            # adapter pod position behind the hinge (mm)


def hdmi_pod_local():
    """Arm clamp + a sleeve on the outer side, open at both ends (FFC in at the front, HDMI out at the back)."""
    clamp, xo = _arm_clamp(-30.0, -4.0)
    L, H, t, top = HDMI_BOARD
    w_in = t + top + 0.8                         # inside width across (x)
    x0 = xo - 0.4
    sleeve = box(x0, x0 + w_in + 3.2, -32.0, -2.0, -H / 2 - 2.0, H / 2 + 2.0)
    sleeve = sleeve.cut(box(x0 + 1.6, x0 + 1.6 + w_in, -33.0, -1.0, -H / 2 - 0.4, H / 2 + 0.4))
    board = box(x0 + 1.6 + 0.4, x0 + 1.6 + 0.4 + t + top, -2.0 - 1.0 - L, -3.0, -H / 2, H / 2)
    return clamp.union(sleeve), board


def pod_on_arm(shape, fr: Frame, side, u, splay=4.0):
    """Local pod (built for the right arm) → head coordinates on the given arm, u mm behind the hinge."""
    (x, y, z), ang = arm_pose(fr, side, u, splay)
    s = shape if side > 0 else shape.mirror("YZ")
    return s.rotate((0, 0, 0), (0, 0, 1), ang).translate((x, y, z))


# =====================================================================
# assembly + print parts
# =====================================================================
TOF_U, SPK_U = 6.0, 72.0
ARM_SPLAY_TYPICAL = 9.0         # glasses arms splay out ~6-15° (fit check); the pod turns IN by that much,
TOF_POD_YAW = g.TOF_YAW + ARM_SPLAY_TYPICAL   # so the pocket is turned 20° out on the arm → ~11° out on the head        # pod positions behind the hinge (mm); both slide freely along the arm


def assembly(fr=FRAMES[0], angles=None, splay=4.0, spk_u=SPK_U):
    angles = angles or {k: m.a_start for k, m in g.MOUNTS.items()}
    parts = {"bar": bar_to_head(build_bar(), fr), "cover": bar_to_head(build_cover(), fr)}
    cr, sb = g.build_cradles(), g.sensor_bodies()
    for k, m in g.MOUNTS.items():
        parts[f"cradle_{k}"] = bar_to_head(g.placed(cr[k], m, angles[k]), fr)
        parts[f"sensor_{k}"] = bar_to_head(g.placed(sb[k], m, angles[k]), fr)
    for s, n in ((-1, "L"), (1, "R")):
        parts[f"clamp_{n}"] = bar_to_head(build_clamp(s), fr)
        pod, _ = tof_pod_local()
        parts[f"tofpod_{n}"] = pod_on_arm(pod, fr, s, TOF_U, splay)
        parts[f"tof_{n}"] = pod_on_arm(tof_pod_board_local(), fr, s, TOF_U, splay)
        sp, _ = speaker_pod_local()
        parts[f"spkpod_{n}"] = pod_on_arm(sp, fr, s, spk_u, splay)
    hp, hb = hdmi_pod_local()
    parts["hdmipod_R"] = pod_on_arm(hp, fr, 1, HDMI_U, splay)
    parts["hdmi_board"] = pod_on_arm(hb, fr, 1, HDMI_U, splay)
    return parts


def print_parts():
    def drop(s):
        bb = s.val().BoundingBox()
        return s.translate((-bb.xmin, -bb.ymin, -bb.zmin))
    out = {"bar": drop(build_bar().rotate((0, 0, 0), (1, 0, 0), 90)),             # back face on the bed
           "cover": drop(build_cover().rotate((0, 0, 0), (1, 0, 0), 180))}        # top face on the bed
    cr = g.build_cradles()
    for k in cr:
        out[f"cradle_{k}"] = drop(cr[k].rotate((0, 0, 0), (1, 0, 0), -90))      # sensing face on the bed
    for s, n in ((-1, "L"), (1, "R")):
        out[f"clamp_{n}"] = drop(build_clamp(s).rotate((0, 0, 0), (1, 0, 0), 180))   # channel opening up
        pod, _ = tof_pod_local()
        p = pod if s > 0 else pod.mirror("YZ")
        out[f"tofpod_{n}"] = drop(p)                                                # upright: pocket open on top
        sp, _ = speaker_pod_local()
        q = sp if s > 0 else sp.mirror("YZ")
        out[f"spkpod_{n}"] = drop(q.rotate((0, 0, 0), (0, 1, 0), 90 * s))          # cup face down
    hp, _ = hdmi_pod_local()
    out["hdmipod_R"] = drop(hp.rotate((0, 0, 0), (1, 0, 0), -90))               # arm axis vertical: slot + sleeve print as shafts
    return out


def main(out_dir="exports"):
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    for name, s in print_parts().items():
        export(s, str(out / f"v3_{name}"))
    bb = build_bar().val().BoundingBox()
    print(f"bar: {bb.xlen:.1f} wide x {bb.zlen + COVER_T:.1f} tall (with cover) x {bb.ylen:.1f} deep;"
          f" camera at x = {g.X_CAM:+.1f}, HC-SR04 at x = {g.X_HC:+.1f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
