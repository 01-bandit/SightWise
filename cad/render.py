"""Preview renders (PNG) of the CAD parts, so the design can be checked without FreeCAD.

Each part is turned into triangles (tessellated), shaded by how much each triangle faces
a fixed light, and drawn with matplotlib from a few camera angles.
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

LIGHT = np.array([0.4, -0.6, 0.7]) / np.linalg.norm([0.4, -0.6, 0.7])


def mesh(shape, tol=0.3):
    """CadQuery shape -> (vertices N x 3, triangles M x 3)."""
    verts, tris = shape.val().tessellate(tol, 0.3)
    return np.array([(v.x, v.y, v.z) for v in verts]), np.array(tris)


def draw(ax, parts, elev, azim, title):
    lo, hi = np.full(3, 1e9), np.full(3, -1e9)
    for shape, rgb in parts:
        v, t = mesh(shape)
        tri = v[t]
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
        shade = 0.35 + 0.65 * np.clip(np.abs(n @ LIGHT), 0, 1)
        colors = np.clip(np.outer(shade, rgb), 0, 1)
        ax.add_collection3d(Poly3DCollection(tri, facecolors=colors, edgecolors="none"))
        lo, hi = np.minimum(lo, v.min(0)), np.maximum(hi, v.max(0))
    c, r = (lo + hi) / 2, (hi - lo).max() / 2
    ax.set_xlim(c[0] - r, c[0] + r); ax.set_ylim(c[1] - r, c[1] + r); ax.set_zlim(c[2] - r, c[2] + r)
    ax.set_box_aspect((1, 1, 1))
    ax.view_init(elev=elev, azim=azim)
    ax.set_axis_off()
    ax.set_title(title, fontsize=10)


def sheet(parts, views, path, suptitle):
    fig = plt.figure(figsize=(5 * len(views), 5.4), dpi=110)
    for i, (elev, azim, title) in enumerate(views):
        draw(fig.add_subplot(1, len(views), i + 1, projection="3d"), parts, elev, azim, title)
    fig.suptitle(suptitle, fontsize=12)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "front"
    out = Path("exports"); out.mkdir(exist_ok=True)
    if which == "front":
        import front_pod as f
        from preview_dummies import front_dummies
        housing, cradles = f.build_housing(), f.build_cradles()
        grey, blue = (0.80, 0.82, 0.86), (0.35, 0.55, 0.95)
        parts = [(housing, grey)]
        for name, m in f.MOUNTS.items():
            parts.append((f.placed(cradles[name], m, m.a_start), blue))
        parts += front_dummies()
        views = [(15, -60, "front-left"), (15, -120, "front-right"), (20, 60, "back (head side)"), (0, 0, "side, from wearer's right")]
        sheet(parts, views, out / "front_pod_views.png", "Front pod at the starting angles (grey = housing, blue = holders, green = boards)")
        hb = [(housing, grey)]
        sheet(hb, [(25, -55, "housing only, front"), (25, 125, "housing only, back"), (90, -90, "top view")],
              out / "front_pod_housing.png", "Front pod housing (printed upright, bottom on the bed)")


def rear():
    import rear_module as r
    housing, lid = r.build_housing(), r.build_lid()
    grey, orange, green = (0.80, 0.82, 0.86), (0.95, 0.65, 0.35), (0.30, 0.70, 0.40)
    colours = {"pi4": green, "fan": (0.3, 0.3, 0.35), "pack+bms": (0.35, 0.55, 0.95)}
    env = [(s, colours.get(n, orange)) for n, s in r.envelopes().items()]
    out = Path("exports")
    sheet([(housing, grey)] + env, [(20, -60, "outer side"), (20, 120, "head side"), (90, -90, "top, lid off")],
          out / "rear_module_inside.png", "Rear module with every part's envelope (lid off)")
    sheet([(housing, grey), (lid, (0.70, 0.74, 0.80))], [(20, -60, "outer side"), (20, 120, "head side (saddle wings)"),
          (25, 30, "+X side: switch, button, harness")], out / "rear_module_views.png", "Rear module, closed")


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "rear":
    rear()
