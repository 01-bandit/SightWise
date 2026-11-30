"""Simple stand-ins for the boards, only for preview pictures (never printed)."""
from geom import box, cyl_y
from parts import CAM3, CAM3_LENS_XY, HCSR04, HCSR04_CAN_D, HCSR04_CAN_PITCH, TOF

GREEN = (0.30, 0.70, 0.40)
METAL = (0.75, 0.75, 0.70)


def front_dummies():
    import front_pod as f
    out = []
    lx, lz = CAM3_LENS_XY
    cam = box(-CAM3.w / 2, CAM3.w / 2, 0.5, 1.5, -lz, CAM3.h - lz).union(
        box(-4.25, 4.25, 1.5, 9.5, -4.25, 4.25))
    tof = box(-TOF.w / 2, TOF.w / 2, -0.6, 1.0, -TOF.h / 2, TOF.h / 2)
    hb = HCSR04.h / 2
    hc = box(-HCSR04.w / 2, HCSR04.w / 2, -0.6, 1.0, -hb, hb)
    for s in (-1, 1):
        hc = hc.union(cyl_y(HCSR04_CAN_D, 1.0, 13.0, s * HCSR04_CAN_PITCH / 2, 0))
    for name, d, col in (("camera", cam, GREEN), ("tof1", tof, GREEN), ("tof2", tof, GREEN), ("hcsr04", hc, METAL)):
        m = f.MOUNTS[name]
        out.append((f.placed(d, m, m.a_start), col))
    return out
