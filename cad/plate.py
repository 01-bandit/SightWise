"""All SightWise frame parts on ONE build plate (256 x 256 mm), in their print orientation.

Housings print upright (floor on the bed), the lid prints flat (top up), and the four
sensor holders print face-down. The script places each part at a fixed spot, then checks
that the footprints don't overlap and that everything stays inside the bed.
"""
import sys

import cadquery as cq

import front_pod as fp
import rear_module as rm

BED, MARGIN, GAP = 256.0, 3.0, 6.0


def on_bed(shape, x, y):
    """Drop a part onto the bed with its footprint's lower-left corner at (x, y)."""
    bb = shape.val().BoundingBox()
    return shape.translate((x - bb.xmin, y - bb.ymin, -bb.zmin))


def face_down(cradle):
    return cradle.rotate((0, 0, 0), (1, 0, 0), -90)


def layout():
    cr = fp.build_cradles()
    items = [
        ("rear housing", rm.build_housing(), MARGIN, MARGIN),
        ("rear lid", rm.build_lid(), MARGIN, 80.0),
        ("front housing", fp.build_housing(), 112.0, MARGIN),
        ("holder hcsr04", face_down(cr["hcsr04"]), 112.0, 48.0),
        ("holder camera", face_down(cr["camera"]), 112.0, 80.0),
        ("holder tof1", face_down(cr["tof1"]), 153.0, 80.0),
        ("holder tof2", face_down(cr["tof2"]), 112.0, 116.0),
    ]
    return [(n, on_bed(s, x, y)) for n, s, x, y in items]


def check(parts):
    problems, boxes = [], []
    for n, s in parts:
        bb = s.val().BoundingBox()
        if bb.xmin < 0 or bb.ymin < 0 or bb.xmax > BED or bb.ymax > BED or bb.zmax > BED:
            problems.append(f"{n} is off the bed: x {bb.xmin:.0f}-{bb.xmax:.0f}, y {bb.ymin:.0f}-{bb.ymax:.0f}, z {bb.zmax:.0f}")
        for m, (x0, y0, x1, y1) in boxes:
            if bb.xmin < x1 + 1 and x0 < bb.xmax + 1 and bb.ymin < y1 + 1 and y0 < bb.ymax + 1:
                problems.append(f"{n} footprint touches {m}")
        boxes.append((n, (bb.xmin, bb.ymin, bb.xmax, bb.ymax)))
        print(f"  {n:14s} x {bb.xmin:5.1f}-{bb.xmax:5.1f}  y {bb.ymin:5.1f}-{bb.ymax:5.1f}  h {bb.zmax:5.1f} mm")
    return problems


if __name__ == "__main__":
    parts = layout()
    problems = check(parts)
    print("plate check:", "OK, all 7 parts on one 256 mm bed, no footprints touching" if not problems else "")
    for p in problems:
        print("  ", p)
    plate = parts[0][1]
    for _, s in parts[1:]:
        plate = plate.add(s.vals())
    cq.exporters.export(plate, "exports/sightwise_plate_all_parts.stl")
    sys.exit(1 if problems else 0)
