"""Ray test: does anything in the printed frame block a sensor's view?

From the centre of each sensor's face, rays are cast across its field of view (vertical x
horizontal), tilted by the holder angle. Points every 1.5 mm along each ray, out to 60 mm,
are tested against the housing and the other holders. A point inside a solid = blocked.
"""
import math
import cadquery as cq
import front_pod as f

HFOV = {"camera": 66.0, "tof1": 25.0, "tof2": 25.0, "hcsr04": 30.0}


def blocked_rays(name, angle, solids):
    m = f.MOUNTS[name]
    hits, total = 0, 0
    for vi in range(5):
        for hi in range(5):
            dv = -angle + (vi / 4 - 0.5) * m.fov_v          # degrees above horizontal
            dh = (hi / 4 - 0.5) * HFOV[name]
            d = (math.sin(math.radians(dh)), math.cos(math.radians(dv)) * math.cos(math.radians(dh)),
                 math.sin(math.radians(dv)))
            oy, oz = m.face_y * math.cos(math.radians(-angle)), m.face_y * math.sin(math.radians(-angle))
            o = (m.x, f.Y_PIVOT + oy, m.z + oz)
            total += 1
            for k in range(2, 41):
                p = cq.Vector(o[0] + d[0] * 1.5 * k, o[1] + d[1] * 1.5 * k, o[2] + d[2] * 1.5 * k)
                if any(s.isInside(p, 0.01) for s in solids):
                    hits += 1
                    break
    return hits, total


housing, cradles = f.build_housing(), f.build_cradles()
for name, m in f.MOUNTS.items():
    others = [housing.val()] + [f.placed(cradles[o], f.MOUNTS[o], f.MOUNTS[o].a_start).val()
                                for o in f.MOUNTS if o != name]
    res = []
    for a in sorted({m.a_min, m.a_start, m.a_max}):
        h, t = blocked_rays(name, a, others)
        res.append(f"{a:>3.0f}°: {h}/{t} blocked")
    print(f"{name:7s} " + " | ".join(res))
