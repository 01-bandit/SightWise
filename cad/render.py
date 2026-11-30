"""Drawing helpers for preview renders (PNG) of CAD parts, used by render_views.py.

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
