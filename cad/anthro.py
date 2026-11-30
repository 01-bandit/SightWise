"""Head sizes the glasses frame is designed around (millimetres), and a simple head model.

The user has no measuring tools, so nothing here is measured on him. Instead the frame is
built for an average adult and made ADJUSTABLE over the 5th-95th percentile range, and the
CAD checks are run on three heads (small / medium / large) to prove the adjustments cover them.

Sources (typical adult values; ranges rounded outward):
  - Head breadth 146-165 mm, head length 180-200 mm, bizygomatic (face) breadth 130-150 mm:
    ANSUR II (US Army 2012, 6068 adults; Gordon et al. 2014, DTIC ADA611869) and the NIST
    AnthroKids/ANSUR head tables https://math.nist.gov/~SRessler/anthrokids/77mHFN.htm
  - Interpupillary distance 58-70 mm (mean ~63): Dodgson 2004, "Variation and extrema of human
    interpupillary distance", Proc. SPIE 5291.
  - Eyewear sizes (bridge 14-24 mm, temple 120-150 mm, most adults 140-145): Warby Parker frame
    size guide https://www.warbyparker.com/learn/eyeglass-frame-sizes-explained
  - Eye height standing ≈ 0.932 x stature (Pheasant & Haslegrave, "Bodyspace", 3rd ed., table 2.5:
    British adults, eye height / stature ≈ 0.93 for men and women).
  - Vertex distance (cornea to the back of a frame) 12-14 mm: standard optometry value.
  - Ear canal (tragion) ≈ 85-95 mm behind the cornea and 15-20 mm below it; the temple rests on
    the ear root ~25 mm above the tragion (Frankfurt plane geometry; spectacle-fitting texts).

Axes (same as the rest of cad/): X = wearer's right, Y = forward, Z = up.
Origin = midpoint between the two corneas (front of the eyes), head upright (Frankfurt plane level).
"""
from dataclasses import dataclass, replace

import cadquery as cq

# ---------------- the user ----------------
STATURE = 1700.0                       # the user's height (stated, 2026-11-30)
EYE_HEIGHT = 0.932 * STATURE           # ≈ 1584 mm
BROW_ABOVE_EYE = 20.0                  # sensor row centre is ~20 mm above the pupils on this frame
SENSOR_HEIGHT = EYE_HEIGHT + BROW_ABOVE_EYE   # ≈ 1604 mm above the ground


@dataclass(frozen=True)
class Head:
    name: str
    breadth: float          # maximum head breadth above the ears
    length: float           # glabella (between the eyebrows) to the back of the head
    glabella_y: float       # how far the glabella sits in front of the corneas
    nose_crest_y: float     # nose crest in front of the corneas, at eye level
    nose_slope: float       # crest comes forward this many mm per mm going down
    nose_half_angle: float  # angle of each side of the nose from the vertical mid-plane (deg)
    tragion_y: float        # ear canal, behind the corneas (negative)
    ear_root_z: float       # top of the ear root where a temple rests
    ear_out: float          # how far the ear sticks out past the side of the head


MEDIUM = Head("medium", breadth=152.0, length=188.0, glabella_y=7.0, nose_crest_y=10.0,
              nose_slope=0.40, nose_half_angle=37.0, tragion_y=-88.0, ear_root_z=10.0, ear_out=18.0)
SMALL = replace(MEDIUM, name="small", breadth=142.0, length=178.0, glabella_y=5.0, nose_crest_y=7.0,
                nose_half_angle=42.0, tragion_y=-82.0, ear_root_z=8.0, ear_out=15.0)
LARGE = replace(MEDIUM, name="large", breadth=166.0, length=200.0, glabella_y=9.0, nose_crest_y=14.0,
                nose_half_angle=32.0, tragion_y=-96.0, ear_root_z=13.0, ear_out=22.0)
HEADS = (SMALL, MEDIUM, LARGE)

SUPER_N = 2.5   # superellipse exponent: a head seen from above is squarer than an ellipse


def head_half_width(h: Head, y: float) -> float:
    """Half the head's width at a given Y (seen from above), from a superellipse outline."""
    a, b = h.length / 2, h.breadth / 2
    yc = h.glabella_y - a
    t = abs(y - yc) / a
    if t >= 1:
        return 0.0
    return b * (1 - t ** SUPER_N) ** (1 / SUPER_N)


def cranium(h: Head) -> cq.Workplane:
    """Head as a superellipsoid-ish solid: the outline above, extruded from chin to crown.

    Only the parts of the head that a frame can touch matter (forehead, temples, sides at
    the ears), so the shape is built as a stack of superellipse slices that shrink towards the
    crown (z > 40) and are cut flat below the chin.
    """
    a, b = h.length / 2, h.breadth / 2
    yc = h.glabella_y - a
    pts = []
    for i in range(73):
        import math
        t = 2 * math.pi * i / 72
        c, s = math.cos(t), math.sin(t)
        x = b * (abs(c) ** (2 / SUPER_N)) * (1 if c >= 0 else -1)
        y = yc + a * (abs(s) ** (2 / SUPER_N)) * (1 if s >= 0 else -1)
        pts.append((x, y))
    body = cq.Workplane("XY").workplane(offset=-120).polyline(pts[:-1]).close().extrude(220)
    # forehead slopes back above the brow: remove a wedge in front of a plane through the
    # glabella tilted 15° back from vertical
    import math
    k = math.tan(math.radians(15))
    wedge = (cq.Workplane("YZ").polyline([(h.glabella_y, 22), (h.glabella_y - 100 * k, 122),
                                          (h.glabella_y + 200, 122), (h.glabella_y + 200, 22)])
             .close().extrude(400).translate((-200, 0, 0)))
    return body.cut(wedge)


def nose(h: Head) -> cq.Workplane:
    """Nose: a wedge whose ridge (crest) runs from the eyes down and forward."""
    import math
    t = math.tan(math.radians(h.nose_half_angle))
    z0, z1 = 8.0, -40.0
    y0 = h.nose_crest_y - h.nose_slope * z0
    y1 = h.nose_crest_y - h.nose_slope * z1
    depth = 30.0                                   # wedge reaches this far back into the face
    sec = [(0, 0), (-depth * t, -depth), (depth * t, -depth)]

    def slab(y_crest, z):
        return [(x, y_crest + dy, z) for x, dy in sec]
    p0, p1 = slab(y0, z0), slab(y1, z1)
    verts = [cq.Vector(*p) for p in p0 + p1]
    faces = [(0, 1, 2), (3, 5, 4), (0, 3, 4, 1), (1, 4, 5, 2), (2, 5, 3, 0)]
    shell = cq.Shell.makeShell([cq.Face.makeFromWires(cq.Wire.makePolygon([verts[i] for i in f], close=True))
                                for f in faces])
    return cq.Workplane("XY").add(cq.Solid.makeSolid(shell))


def ears(h: Head) -> cq.Workplane:
    """Each ear as a block on the side of the head, root top at ear_root_z."""
    out = None
    for s in (-1, 1):
        x_side = head_half_width(h, h.tragion_y)
        x0, x1 = sorted((s * (x_side - 10), s * (x_side + h.ear_out)))
        e = (cq.Workplane("XY").box(x1 - x0, 32, 62, centered=False)
             .translate((x0, h.tragion_y - 24, h.ear_root_z - 58)))
        out = e if out is None else out.union(e)
    return out


def head_solid(h: Head) -> cq.Workplane:
    return cranium(h).union(nose(h)).union(ears(h))


if __name__ == "__main__":
    print(f"eye height {EYE_HEIGHT:.0f} mm, sensor row {SENSOR_HEIGHT:.0f} mm above the ground")
    for h in HEADS:
        print(f"{h.name:6s} half width at y=0: {head_half_width(h, 0):5.1f}, at y=-30: {head_half_width(h, -30):5.1f},"
              f" at the ear: {head_half_width(h, h.tragion_y):5.1f}")
