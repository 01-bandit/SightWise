"""Small geometry helpers shared by the front pod and the rear module.

Axes everywhere (as worn):  X = to the wearer's right,  Y = forward (away from the head),
Z = up.  Each part is printed in this same orientation, bottom face on the bed.
"""
import math

import cadquery as cq

from parts import FOAM, head_front_radius


def box(x0, x1, y0, y1, z0, z1) -> cq.Workplane:
    """Axis-aligned box from two corners (min/max per axis)."""
    return (cq.Workplane("XY")
            .box(x1 - x0, y1 - y0, z1 - z0, centered=False)
            .translate((x0, y0, z0)))


def cyl_x(d, x0, x1, y, z) -> cq.Workplane:
    """Cylinder of diameter d along X, from x0 to x1, axis through (y, z)."""
    solid = cq.Solid.makeCylinder(d / 2, x1 - x0, cq.Vector(x0, y, z), cq.Vector(1, 0, 0))
    return cq.Workplane("XY").add(solid)


def cyl_y(d, y0, y1, x, z) -> cq.Workplane:
    """Cylinder of diameter d along Y, from y0 to y1, axis through (x, z)."""
    solid = cq.Solid.makeCylinder(d / 2, y1 - y0, cq.Vector(x, y0, z), cq.Vector(0, 1, 0))
    return cq.Workplane("XY").add(solid)


def cyl_z(d, z0, z1, x, y) -> cq.Workplane:
    """Cylinder of diameter d along Z, from z0 to z1, axis through (x, y)."""
    solid = cq.Solid.makeCylinder(d / 2, z1 - z0, cq.Vector(x, y, z0), cq.Vector(0, 0, 1))
    return cq.Workplane("XY").add(solid)


def polar_yz(r, ang_deg, y0=0.0, z0=0.0):
    """Point at radius r and angle ang (0° = +Y forward, 90° = +Z up) around (y0, z0)."""
    a = math.radians(ang_deg)
    return y0 + r * math.cos(a), z0 + r * math.sin(a)


def arc_slot_x(width, r, ang0, ang1, x0, x1, y0, z0) -> cq.Workplane:
    """Curved slot through a wall that lies in the YZ plane.

    It is made as a chain of overlapping round holes every 1°, centred on a circle of
    radius r around (y0, z0), from angle ang0 to ang1. The chain looks like one smooth
    slot: neighbouring holes overlap by far more than the printer's resolution.
    """
    steps = max(2, int(abs(ang1 - ang0)) + 1)
    out = None
    for i in range(steps + 1):
        a = ang0 + (ang1 - ang0) * i / steps
        y, z = polar_yz(r, a, y0, z0)
        c = cyl_x(width, x0, x1, y, z)
        out = c if out is None else out.union(c)
    return out


def head_cut(width, height, z0=-50.0) -> cq.Workplane:
    """Cylinder shaped like the head (plus foam), to carve the saddle at y < 0.

    The head seen from above is a circle of radius R around (0, -FOAM - R): it touches the
    foam that sits on the back plate's centre (y = 0). Everything inside the circle grown by
    FOAM is removed, so the wings at the sides end exactly one foam-thickness off the skin.
    """
    r_head = head_front_radius()
    r_cut = r_head + FOAM
    cy = -FOAM - r_head
    return cyl_z(2 * r_cut, z0, z0 + height + 200, 0.0, cy)


def rotate_x(shape: cq.Workplane, angle_deg, y, z) -> cq.Workplane:
    """Rotate about a line parallel to X through (y, z). Positive = front edge goes UP."""
    return shape.rotate((0, y, z), (1, y, z), angle_deg)


def export(shape: cq.Workplane, path_no_ext: str) -> None:
    """Write STL (for the slicer) and STEP (for FreeCAD edits) next to each other."""
    cq.exporters.export(shape, f"{path_no_ext}.stl", tolerance=0.05, angularTolerance=0.1)
    cq.exporters.export(shape, f"{path_no_ext}.step")
