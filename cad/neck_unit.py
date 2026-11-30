"""SightWise neck unit, restyled 2026-11-30 after the user's Gemini reference (D43).

Look: a plain box with 3 mm 45° chamfers on every vertical edge and a chamfered 4 mm top cap.
Rocker switch and shutdown button on TOP (reachable by feel), USB-C charge port on the outer face
near the bottom, fan vents on the outer face, harness and camera ribbon on the sides/outer face.
The GPS now sits INSIDE under the top (PLA does not block GPS signal; antenna faces up).
Inside layout unchanged otherwise (Pi level / power level / battery level).

History:

Changes from rear_module.py (v1 headband):
  - no head saddle wings, band slots or top-strap loop: the head-side wall is flat and gets
    3 mm EVA foam; the unit hangs on a cord (shoelace/paracord) through 4 holes at the top
    corners, worn around the front of the neck, high at the nape;
  - the 16-wire harness from the glasses enters the +X (wearer's left) wall through the Ø9 hole
    and plugs into the 16-pin connector on a short pigtail; two zip-tie slots beside the hole
    take the pull (strain relief);
  - the camera FFC enters through the -X (wearer's right) port window and runs to the Pi's CSI
    connector; two zip-tie slots on the window edge clamp it;
  - the v1 speaker holes and the +X FFC slot are gone (speaker wires are in the harness now).

Original v1 description:
SightWise rear module (back of the head): Pi 4, battery, power boards, amp, mic, GPS.

Rear-module axes:  Y = away from the head (outward),  Z = up,  X = wearer's LEFT
(so the frame stays right-handed when Y points backwards). Printed upright, floor on the bed.

Three levels inside, heavy parts low so the module doesn't pull the band up:
    Pi level      (top)    Pi 4 on standoffs, components facing out; fan in the outer wall
    power level   (middle) XL4015 on the head-side wall; INA219, PAM8403, perfboard on the outer wall
    battery level (bottom) 2S pack held by a velcro strap; charger standing in a slot, USB-C through the floor
Lid on top carries the GPS (antenna to the sky) and the top-strap loop.

Run:  python cad/rear_module.py      -> exports + fit check
"""
import sys
from pathlib import Path

import cadquery as cq

from geom import box, cyl_x, cyl_y, cyl_z, export
from parts import (BUTTON_CUT, BUTTON_DEPTH, CHARGER, FAN, FAN_HOLES, FIT, GPS, INA219, KCD1_CUT,
                   KCD1_DEPTH, M25_TAP, M3_CLEAR, M3_TAP, MIC, PACK, PAM8403, PI4, PI4_PORT_OVERHANG,
                   STRAP_W, XL4015)

WALL = 2.4
BACK = 4.0                      # head-side wall: thick enough for the lid pegs
W_IN, D_IN = 94.0, 40.5         # inside width (X) and depth (Y)
FLOOR = WALL
BAT_H, PWR_H, PI_H = 25.0, 26.0, 78.0   # +18 at the top for the GPS + switch/button under the cap
Z_PWR = FLOOR + BAT_H           # bottom of the power level
Z_PI = Z_PWR + PWR_H            # bottom of the Pi level
H = Z_PI + PI_H                 # top edge of the walls (lid sits here)
LID = 4.0                       # chamfered cap; 2.4 mm panel under the switch/button (snap-in limit)
LID_PANEL = 2.4
CHAMFER = 3.0
W = W_IN + 2 * WALL
Y_IN0, Y_IN1 = BACK, BACK + D_IN            # inner faces of head-side and outer walls
D = Y_IN1 + WALL
X_IN = W_IN / 2
Z_STRAP = 35.0                  # band centre height on the back of the head
STANDOFF = 5.0

# Pi seen from outside: its left edge is at X = +44 (X points to the viewer's left)
PI_X_LEFT = 44.0
PI_Z0 = Z_PI + 1.6
SOC_UV = (29.0, 32.0)           # SoC centre on the Pi, from the lower-left corner (approx.)


def pi_to_xz(u, v):
    """Pi board coordinate (u right, v up, seen from the component side) -> module (X, Z)."""
    return PI_X_LEFT - u, PI_Z0 + v


# ---------------- part envelopes (also used by the fit check) ----------------
def envelopes():
    """Boxes where each part will sit. Only used to check fit and for preview pictures."""
    e = {}
    pcb_y0 = Y_IN0 + STANDOFF
    x0, _ = pi_to_xz(PI4.w + PI4_PORT_OVERHANG, 0)
    e["pi4"] = box(x0, PI_X_LEFT, pcb_y0, pcb_y0 + PI4.t + PI4.top, PI_Z0, PI_Z0 + PI4.h)
    fx, fz = pi_to_xz(*SOC_UV)
    e["fan"] = box(fx - FAN[0] / 2, fx + FAN[0] / 2, Y_IN1 - FAN[2], Y_IN1, fz - FAN[1] / 2, fz + FAN[1] / 2)
    e["pack+bms"] = box(-X_IN + 0.5, -X_IN + 0.5 + PACK[0], Y_IN0 + 0.4, Y_IN0 + 0.4 + PACK[1],
                        FLOOR, FLOOR + PACK[2] + 3.4)
    e["charger"] = box(CHG_X0, CHG_X0 + CHARGER.h, Y_IN1 - CHARGER.w, Y_IN1, FLOOR, FLOOR + CHARGER.t + CHARGER.top)
    e["usbc_plug_chg"] = box(CHG_X0 + CHARGER.h / 2 - 6.5, CHG_X0 + CHARGER.h / 2 + 6.5, D, D + 20.0,
                             FLOOR + 3.0 - 3.5, FLOOR + 3.0 + 3.5)              # charging plug from outside
    for name, b, x0 in (("xl4015", XL4015, XL_X0), ("pam8403", PAM8403, PAM_X0)):      # on the outer wall
        e[name] = box(x0, x0 + b.w, Y_IN1 - b.t - b.top, Y_IN1, Z_PWR + 1.5, Z_PWR + 1.5 + b.h)
    for name, b, x0 in (("ina219", INA219, INA_X0), ("perfboard", PERF, PERF_X0)):     # on the head-side wall
        e[name] = box(x0, x0 + b.w, Y_IN0, Y_IN0 + b.t + b.top, Z_PWR + 1.5, Z_PWR + 1.5 + b.h)
    kx, ky = KCD1_XY                     # on top: long side along X
    e["kcd1"] = box(kx - 10.5, kx + 10.5, ky - 7.5, ky + 7.5, H - KCD1_DEPTH, H)
    bx, by = BTN_XY
    e["button"] = box(bx - 7, bx + 7, by - 7, by + 7, H - BUTTON_DEPTH, H)
    gx, gy = GPS_XY                      # under the top, antenna up
    e["gps"] = box(gx - GPS.w / 2, gx + GPS.w / 2, gy - GPS.h / 2, gy + GPS.h / 2, H - 14.0, H)
    e["mic"] = box(MIC_XZ[0] - MIC.w / 2, MIC_XZ[0] + MIC.w / 2, Y_IN1 - 3.0, Y_IN1, MIC_XZ[1] - MIC.h / 2,
                   MIC_XZ[1] + MIC.h / 2)
    # Dupont jumpers on the 40-pin header (header 8.5 mm + housing 14 mm, along the top edge)
    gx0, gz0 = pi_to_xz(58.0, 50.0)
    gx1, gz1 = pi_to_xz(7.0, 56.0)
    e["gpio_dupont"] = box(gx0, gx1, pcb_y0 + PI4.t, pcb_y0 + PI4.t + 22.5, gz0, gz1)
    # plugs that hang below the Pi: right-angle USB-C (power) and 3.5 mm audio
    for name, u in (("usbc_plug", 11.2), ("audio_plug", 53.5)):
        x, _ = pi_to_xz(u, 0)
        e[name] = box(x - 5, x + 5, pcb_y0 + 1.4, pcb_y0 + 11, PI_Z0 - 14, PI_Z0)
    # camera ribbon inside: straight out of the CSI connector to the outer-wall slot
    cx, _ = pi_to_xz(*CSI_UV)
    e["ffc"] = box(cx - 8.5, cx + 8.5, Y_IN0 + STANDOFF + PI4.t + 4.0, Y_IN1, FFC_Z - 0.6, FFC_Z + 0.6)
    # optional CSI-to-HDMI adapter (fallback route): flat on its own shelf-free spot in front of the
    # Pi's jacks, receptacle through the outer wall's HDMI window
    e["hdmi_adapter"] = box(HDMI_X - 12.5, HDMI_X + 12.5, Y_IN1 - 17.5, Y_IN1, HDMI_Z - 4.0, HDMI_Z + 4.0).union(
        box(HDMI_X - 7.5, HDMI_X + 7.5, Y_IN1 - 1.0, D, HDMI_Z - 3.0, HDMI_Z + 3.0))     # board + receptacle in the window
    return e


class _Perf:   # hand-cut perfboard for the I2C splice, ground bus, ECHO divider, fan driver
    name, w, h, t, top = "perfboard 30 x 22", 30.0, 22.0, 1.6, 8.0


PERF = _Perf()
CHG_X0 = 24.5                              # charger flat on the floor beside the pack, USB-C out the outer face
# Outer wall: XL4015 + PAM8403.  Head-side wall: INA219 + perfboard, in the gaps between the
# two plugs that hang below the Pi (USB-C power at X≈33, audio at X≈-10).
XL_X0, PAM_X0 = -X_IN + 1.0, 14.0
INA_X0, PERF_X0 = -2.0, -45.0
KCD1_XY = (-10.0, Y_IN0 + 31.5)            # rocker on top, long side along X, outside the Pi's footprint in Y
BTN_XY = (-32.0, Y_IN0 + 31.0)             # shutdown button on top, left of the rocker
GPS_XY = (19.5, Y_IN0 + 16.5)              # GPS under the top, above the GPIO jumpers
MIC_XZ = (20.0, H - 9.0)                   # mic on the outer wall, high (away from the fan and lid bosses)
HARNESS_YZ = (Y_IN0 + 30.0, H - 12.0)       # harness hole on the +X wall
CSI_UV = (45.0, 11.5)                       # Pi 4 CSI connector on the board (approx., from the drawing)
FFC_Z = PI_Z0 + 13.0                        # ribbon height: level with the top of the CSI connector
HDMI_X, HDMI_Z = -24.0, PI_Z0 + 36.0        # optional CSI-HDMI adapter: receptacle window in the outer wall


def build_housing():
    hb = box(-W / 2, W / 2, 0, D, 0, FLOOR)                                  # floor
    hb = hb.union(box(-W / 2, W / 2, 0, Y_IN0, 0, H))                        # head-side wall
    hb = hb.union(box(-W / 2, W / 2, Y_IN1, D, 0, H))                        # outer wall
    hb = hb.union(box(-W / 2, -X_IN, 0, D, 0, H))                            # -X wall
    hb = hb.union(box(X_IN, W / 2, 0, D, 0, H))                              # +X wall

    # neck cord: 4 holes through the side walls near the top corners (Ø4.5, cord up to 4 mm)
    for x0, x1 in ((-W / 2 - 0.1, -X_IN + 0.1), (X_IN - 0.1, W / 2 + 0.1)):
        for y in (Y_IN0 + 4.0, Y_IN1 - 4.0):
            hb = hb.cut(cyl_x(4.5, x0, x1, y, H - 5.0))

    # Pi standoffs on the head-side wall (M2.5 screws cut their own thread)
    for hu, hv in PI4.holes:
        x, z = pi_to_xz(hu, hv)
        hb = hb.union(cyl_y(6.0, Y_IN0 - 0.1, Y_IN0 + STANDOFF, x, z))
        hb = hb.cut(cyl_y(M25_TAP, Y_IN0 - 2.5, Y_IN0 + STANDOFF + 0.1, x, z))

    # fan in the outer wall: round grill + 4 slotted screw holes (SoC position is approximate)
    fx, fz = pi_to_xz(*SOC_UV)
    for r in (3.5, 7.5, 11.5):     # three 2 mm ring slots...
        ring = cyl_y(2 * r + 4, Y_IN1 - 0.1, D + 0.1, fx, fz).cut(cyl_y(2 * r, Y_IN1 - 1, D + 1, fx, fz))
        hb = hb.cut(ring)
    hb = hb.union(box(fx - 14, fx + 14, Y_IN1, D, fz - 0.8, fz + 0.8))   # ...held together by a cross
    hb = hb.union(box(fx - 0.8, fx + 0.8, Y_IN1, D, fz - 14, fz + 14))
    for sx in (-1, 1):
        for sz in (-1, 1):
            cx, cz = fx + sx * FAN_HOLES / 2, fz + sz * FAN_HOLES / 2
            for dx in (-1.5, 0, 1.5):          # slot ±1.5 mm left-right
                hb = hb.cut(cyl_y(M3_TAP, Y_IN1 - 0.1, D + 0.1, cx + dx, cz))

    # side vents for the fan to pull air across the Pi
    for i in range(4):
        z = Z_PI + 8 + i * 5
        hb = hb.cut(box(X_IN - 0.1, W / 2 + 0.1, Y_IN0 + 8, Y_IN0 + 28, z, z + 2.2))

    # Ethernet + USB window on the -X wall (the Pi's port edge), handy for debugging
    hb = hb.cut(box(-W / 2 - 0.1, -X_IN + 0.1, Y_IN0 + STANDOFF + 1.2, Y_IN0 + STANDOFF + 18.5,
                    PI_Z0 + 1.0, PI_Z0 + 54.0))


    # mic: port hole through the outer wall + two side rails that hold the board against it
    mx, mz = MIC_XZ
    hb = hb.cut(cyl_y(2.5, Y_IN1 - 0.1, D + 0.1, mx, mz))
    for s in (-1, 1):
        x = mx + s * (MIC.w / 2 + FIT + 0.8)
        hb = hb.union(box(x - 0.8, x + 0.8, Y_IN1 - 3.5, Y_IN1, mz - MIC.h / 2, mz + MIC.h / 2))

    # charger: flat on the floor (foam tape), USB-C through the outer face near the bottom
    hb = hb.cut(box(CHG_X0 + CHARGER.h / 2 - 6.5, CHG_X0 + CHARGER.h / 2 + 6.5, Y_IN1 - 0.1, D + 0.1,
                    FLOOR + 3.0 - 3.5, FLOOR + 3.0 + 3.5))       # 13 x 7: room for the plug's overmould

    # velcro strap for the pack: two floor slots + a shallow channel underneath
    for y in (Y_IN0 + 3.0, Y_IN0 + PACK[1] - 3.0):
        hb = hb.cut(box(-31, -9, y - 1.5, y + 1.5, -0.1, FLOOR + 0.1))

    # zip-tie slot pairs next to every taped board (foam tape + one tie each)
    def tie_slots_xz(x0, x1, z, y_wall0, y_wall1):
        nonlocal hb
        for x in (x0 - 3, x1 + 3):
            hb = hb.cut(box(x - 1.2, x + 1.2, y_wall0 - 0.1, y_wall1 + 0.1, z - 2.5, z + 2.5))
    for x0, b in ((XL_X0, XL4015), (PAM_X0, PAM8403)):
        tie_slots_xz(x0 + 4, x0 + b.w - 4, Z_PWR + 12, Y_IN1, D)
    for x0, b in ((INA_X0, INA219), (PERF_X0, PERF)):
        tie_slots_xz(x0 + 4, x0 + b.w - 4, Z_PWR + 12, 0, Y_IN0)

    # harness from the glasses (+X = wearer's left): Ø9 hole + 2 zip-tie slots for strain relief
    hb = hb.cut(cyl_x(9.0, X_IN - 0.1, W / 2 + 0.1, HARNESS_YZ[0], HARNESS_YZ[1]))
    for dy in (-9.0, 9.0):
        hb = hb.cut(box(X_IN - 0.1, W / 2 + 0.1, HARNESS_YZ[0] + dy - 1.0, HARNESS_YZ[0] + dy + 1.0,
                        HARNESS_YZ[1] - 2.5, HARNESS_YZ[1] + 2.5))
    # camera FFC: leaves the CSI connector straight outwards (+Y) through a 16.8 x 2 mm slot in the
    # outer wall, just below the fan; two zip-tie holes beside it clamp the ribbon (strain relief)
    cx, _ = pi_to_xz(*CSI_UV)
    hb = hb.cut(box(cx - 8.4, cx + 8.4, Y_IN1 - 0.1, D + 0.1, FFC_Z - 1.0, FFC_Z + 1.0))
    for x in (cx - 11.5, cx + 11.5):
        hb = hb.cut(box(x - 1.2, x + 1.2, Y_IN1 - 0.1, D + 0.1, FFC_Z - 1.2, FFC_Z + 1.2))

    # HDMI window for the optional CSI-to-HDMI extension (tape over it if the direct ribbon is used)
    hb = hb.cut(box(HDMI_X - 8.0, HDMI_X + 8.0, Y_IN1 - 0.1, D + 0.1, HDMI_Z - 3.5, HDMI_Z + 3.5))

    # lid fixing: two screw bosses at the outer corners (45° underside, prints without support)
    for s in (-1, 1):
        cx, cy = s * (X_IN - 3.5), Y_IN1 - 3.5
        boss = box(cx - 3.5, cx + 3.5, cy - 3.5, cy + 3.5, H - 12, H)
        # 45° gusset under the boss, sloping down to the outer wall (v1's cone left a 0.1 mm lip)
        gusset = (cq.Workplane("YZ").polyline([(cy - 3.5, H - 12), (Y_IN1, H - 12), (Y_IN1, H - 12 - 7.0)])
                  .close().extrude(7.0).translate((cx - 3.5, 0, 0)))
        hb = hb.union(boss.union(gusset))
        hb = hb.cut(cyl_z(M3_TAP, H - 11, H + 0.1, cx, cy))
    # two pegs on top of the head-side wall locate the lid there
    for x in (-30.0, 30.0):
        hb = hb.union(cyl_z(2.6, H - 0.1, H + 3.0, x, Y_IN0 / 2))
    return _chamfer_vertical(hb)


def _chamfer_vertical(shape, z0=-1.0, z1=None):
    """Cut a 45° chamfer (CHAMFER mm) off the 4 outer vertical edges."""
    z1 = H + LID + 5 if z1 is None else z1
    for sx in (-1, 1):
        for y_edge, sy in ((0.0, 1), (D, -1)):
            x_e = sx * W / 2
            tri = (cq.Workplane("XY").polyline([(x_e, y_edge), (x_e - sx * CHAMFER, y_edge), (x_e, y_edge + sy * CHAMFER)])
                   .close().extrude(z1 - z0).translate((0, 0, z0)))
            shape = shape.cut(tri)
    return shape


def build_lid():
    """Top cap: 4 mm with 45° chamfered top edges; 2.4 mm panel under the switch and button."""
    z0 = H
    lid = (cq.Workplane("XY").box(W, D, LID, centered=False).translate((-W / 2, 0, z0))
           .faces(">Z").edges().chamfer(CHAMFER))
    lid = _chamfer_vertical(lid, z0 - 1, z0 + LID + 1)
    for s in (-1, 1):
        lid = lid.cut(cyl_z(M3_CLEAR, z0 - 0.1, z0 + LID + 0.1, s * (X_IN - 3.5), Y_IN1 - 3.5))
    for x in (-30.0, 30.0):      # U-notches open to the edge (a closed hole left a 0.5 mm wall)
        lid = lid.cut(cyl_z(3.0, z0 - 0.1, z0 + LID + 0.1, x, Y_IN0 / 2))
        lid = lid.cut(box(x - 1.5, x + 1.5, -0.1, Y_IN0 / 2, z0 - 0.1, z0 + LID + 0.1))
    # rocker + button: recess from below to a 2.4 mm panel, then the panel cut-outs
    kx, ky = KCD1_XY
    bx, by = BTN_XY
    lid = lid.cut(box(kx - 15.0, kx + 15.0, ky - 11.0, ky + 9.5, z0 - 0.1, z0 + LID - LID_PANEL))
    lid = lid.cut(cyl_z(BUTTON_CUT + 6.0, z0 - 0.1, z0 + LID - LID_PANEL, bx, by))
    lid = lid.cut(box(kx - KCD1_CUT[0] / 2, kx + KCD1_CUT[0] / 2, ky - KCD1_CUT[1] / 2, ky + KCD1_CUT[1] / 2,
                      z0 - 0.1, z0 + LID + 0.1))
    lid = lid.cut(cyl_z(BUTTON_CUT, z0 - 0.1, z0 + LID + 0.1, bx, by))
    # GPS: holder clips under the cap (two rails), antenna 0.5 mm under the panel
    gx, gy = GPS_XY
    for s in (-1, 1):
        x = gx + s * (GPS.w / 2 + FIT + 0.8)
        lid = lid.union(box(x - 0.8, x + 0.8, gy - GPS.h / 2, gy + GPS.h / 2, z0 - 6.0, z0 + 0.01))
    return lid


def fit_report(housing):
    """Every part envelope must stay clear of the walls and of every other part."""
    env = envelopes()
    problems = []
    names = list(env)
    for n in names:
        v = housing.intersect(env[n]).val().Volume()
        if v > 1.0:
            problems.append(f"{n} overlaps the housing by {v:.1f} mm³")
    allowed = {("pi4", "gpio_dupont"), ("pi4", "ffc")}
    allowed |= {("hdmi_adapter", "ffc")}     # never both: the adapter route replaces the long ribbon
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if (a, b) in allowed or (b, a) in allowed:
                continue
            v = env[a].intersect(env[b]).val().Volume()
            if v > 1.0:
                problems.append(f"{a} overlaps {b} by {v:.1f} mm³")
    return problems


def main(out_dir="exports"):
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    housing, lid = build_housing(), build_lid()
    print(f"neck unit: {W:.1f} wide x {H + LID:.1f} tall x {D:.1f} deep")
    problems = fit_report(housing)
    print("fit check:", "OK, every part clears the walls and each other" if not problems else "")
    for p in problems:
        print("  ", p)
    export(housing, str(out / "neck_housing"))
    export(lid.rotate((0, 0, 0), (1, 0, 0), 180).translate((0, D, H + LID)), str(out / "neck_cap"))   # printed upside down
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
