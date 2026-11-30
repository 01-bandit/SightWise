"""Preview renders of the current design (frame part on the glasses, print plate, neck unit)."""
from pathlib import Path

import render as r

OUT = Path("exports")
DARK, MID, GREEN, BROWN, SKIN = (0.18, 0.19, 0.21), (0.45, 0.47, 0.52), (0.30, 0.70, 0.40), (0.35, 0.25, 0.20), (0.93, 0.80, 0.70)


def frame_views():
    import anthro, frame as f
    fr = f.FRAMES[0]
    a = f.assembly(fr)
    col = lambda n: DARK if n == "part" else MID if n.endswith(("cover",)) or n.startswith("spkpod") else GREEN
    parts = [(s, col(n)) for n, s in a.items()]
    gl = (f.glasses_solid(fr), BROWN)
    r.sheet(parts + [gl], [(5, 90, "front"), (15, 60, "front-right"), (25, 130, "front-left, above"), (0, 0, "side")],
            OUT / "frame_views.png", f"SightWise frame part on a bought plastic frame ({fr.name}, brown); green = boards")
    r.sheet([(a["part"], DARK)], [(5, 90, "front"), (30, 60, "front-right, above"), (-35, 110, "from below/behind"), (40, -90, "from behind")],
            OUT / "frame_part.png", "The one printed frame part (boards, covers and glasses hidden)")
    head = anthro.head_solid(anthro.MEDIUM)
    r.sheet([(head, SKIN), gl] + parts, [(10, 60, "front-right"), (0, 0, "side"), (90, -90, "top")],
            OUT / "frame_on_head.png", "On the medium head model")


if __name__ == "__main__":
    frame_views()


def neck_views():
    import neck_unit as nu
    housing, lid = nu.build_housing(), nu.build_lid()
    env = [(s, GREEN if n == "pi4" else (0.9, 0.3, 0.3) if n in ("ffc", "hdmi_adapter") else (0.95, 0.65, 0.35))
           for n, s in nu.envelopes().items()]
    r.sheet([(housing, DARK), (lid, (0.24, 0.25, 0.28))], [(25, -50, "outer side"), (25, 40, "+X side (wearer's left)"),
            (60, -60, "top: rocker + button")], OUT / "neck_views.png", "Neck unit, restyled (chamfered, controls on top)")
    r.sheet([(housing, (0.55, 0.57, 0.62))] + env, [(20, -60, "outer side"), (20, 120, "neck side"), (90, -90, "top, cap off")],
            OUT / "neck_inside.png", "Neck unit inside: every part's envelope (green Pi, red camera ribbon / HDMI option)")


def plate_view():
    import checks as c
    c.plate()
    parts = [(s, (0.95, 0.65, 0.35) if "neck" in n else DARK) for n, s, _ in c.plate.placed]
    r.sheet(parts, [(90, -90, "top view, 256 x 256 mm bed"), (35, -60, "perspective")], OUT / "plate.png",
            "One print: frame part, covers, shims, washers, speaker pods, neck unit housing + cap")


if __name__ == "__main__":
    neck_views()
    plate_view()
