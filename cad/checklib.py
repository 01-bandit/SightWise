"""Shared check engines for the SightWise CAD (used by checks.py).

  vol / to_mesh          overlap volume between two solids; CadQuery solid -> trimesh mesh
  _dirs / _rotx          ray directions across a field of view; rotate a point about X
  neck_place             neck-unit coordinates -> head coordinates (unit hanging at the nape)
  printability(parts)    every STL in its print orientation: watertight, one body, on the bed, bed
                         contact, overhangs > 45° that are not short bridges / small holes, thin walls
  plate(parts)           bottom-left packing of all parts on one 256 x 256 mm bed
"""
import math

import cadquery as cq
import numpy as np
import trimesh

import anthro
import neck_unit as nu

BED = 256.0
BRIDGE_MAX = 20.0      # longest unsupported horizontal span we trust in PLA (with part cooling; clean
                       # PLA bridges of 30-50 mm are routine, so 20 mm keeps a wide margin)
HOLE_MAX = 7.0         # overhanging patches smaller than this (tops of horizontal holes) print fine
MIN_WALL = 1.0         # thinnest wall: 2.5 perimeters of a 0.4 mm nozzle
PLA = 1.24e-3          # g/mm³
FILL = 0.55            # walls + 20 % infill: printed mass ≈ 55 % of solid PLA for these wall thicknesses


def vol(a, b):
    try:
        return a.intersect(b).val().Volume()
    except Exception:
        return 0.0


def to_mesh(shape, tol=0.2):
    v, t = shape.val().tessellate(tol, 0.2)
    return trimesh.Trimesh(np.array([(p.x, p.y, p.z) for p in v]), np.array(t), process=True)


def _dirs(fov_v, fov_h, pitch_down, yaw=0.0, n=7):
    out = []
    for i in range(n):
        for j in range(n):
            el = -pitch_down + (i / (n - 1) - 0.5) * fov_v
            az = yaw + (j / (n - 1) - 0.5) * fov_h
            out.append((math.cos(math.radians(el)) * math.sin(math.radians(az)),
                        math.cos(math.radians(el)) * math.cos(math.radians(az)), math.sin(math.radians(el))))
    return np.array(out)


def _rotx(v, deg):
    a = math.radians(deg)
    y, z = v[1], v[2]
    return np.array([v[0], y * math.cos(a) - z * math.sin(a), y * math.sin(a) + z * math.cos(a)])


def neck_place(p_unit, top_z=-85.0, back_y=None):
    """Neck-unit coordinates → head coordinates. The unit hangs at the nape, head-side wall on
    the neck: unit X = wearer's left (world -X), unit Y = away from the neck (world -Y)."""
    h = anthro.MEDIUM
    back_y = back_y if back_y is not None else h.glabella_y - h.length + 28.0   # back of the neck ≈ 28 mm in front of the occiput
    x, y, z = p_unit
    return np.array([-x, back_y - y, top_z - (nu.H + nu.LID) + z])


def _overhang_groups(mesh, bed_tol=0.3):
    """Downward faces steeper than 45° (not on the bed), grouped into connected patches.

    Flat faces (within 16° of horizontal, e.g. a housing roof tilted 13°) and steeper faces are grouped
    SEPARATELY: a flat patch is judged as a
    bridge (its narrowest width), a sloped patch as an overhang. Mixing them made an internal
    tunnel roof (a 6 mm bridge) look like one big unsupported overhang. Exactly-45° faces (chamfers)
    are allowed: the limit is n_z < -0.71.
    """
    n = mesh.face_normals
    c = mesh.triangles_center
    out = []
    for flat in (True, False):
        if flat:
            sel_idx = np.where((n[:, 2] < -0.96) & (c[:, 2] > bed_tol))[0]
        else:
            sel_idx = np.where((n[:, 2] < -0.71) & (n[:, 2] >= -0.96) & (c[:, 2] > bed_tol))[0]
        if len(sel_idx) == 0:
            continue
        sel = set(sel_idx.tolist())
        edges = [e for e in mesh.face_adjacency if e[0] in sel and e[1] in sel]
        for gi in trimesh.graph.connected_components(edges, nodes=sel_idx, min_len=1):
            gi = np.array(list(gi))
            pts = mesh.triangles[gi].reshape(-1, 3)
            area = float(mesh.area_faces[gi].sum())
            xy = pts[:, :2]
            widths = []
            for ang in np.linspace(0, math.pi, 36, endpoint=False):
                d = np.array([math.cos(ang), math.sin(ang)])
                pr = xy @ d
                widths.append(pr.max() - pr.min())
            out.append((area, flat, min(widths), max(widths), pts.mean(0), float(np.ptp(pts[:, 2]))))
    return out


def _thin_walls(mesh, n_samples=2500, seed=1):
    """Wall thickness at random surface points: fire a ray straight into the part and measure
    where it comes out. Only an exit face that looks the OPPOSITE way (within 45°) counts: that
    is a real sheet of material. Near a sharp convex edge (e.g. a 74° V ridge) the ray leaves
    through the neighbouring face at a steep angle; that is a corner, not a thin wall."""
    pts, fid = trimesh.sample.sample_surface(mesh, n_samples, seed=seed)
    normals = mesh.face_normals[fid]
    origins = pts - normals * 0.02
    locs, idx, tri = mesh.ray.intersects_location(origins, -normals, multiple_hits=False)
    thick = np.full(len(pts), np.inf)
    for p, k, f in zip(locs, idx, tri):
        if float(mesh.face_normals[f] @ normals[k]) < -math.cos(math.radians(45)):
            thick[k] = np.linalg.norm(p - origins[k])
    return pts, thick


def printability(parts, bed=BED, verbose=True):
    probs = []
    for name, shape in parts.items():
        m = shape if isinstance(shape, trimesh.Trimesh) else to_mesh(shape, 0.1)
        bb = m.bounds
        issues = []
        if not m.is_watertight:
            issues.append("mesh not watertight")
        n_solids = len(shape.solids().vals()) if not isinstance(shape, trimesh.Trimesh) else 1
        if n_solids != 1:
            issues.append(f"{n_solids} separate bodies")
        if abs(bb[0, 2]) > 0.01:
            issues.append(f"not on the bed (z min {bb[0, 2]:.2f})")
        ext = bb[1] - bb[0]
        if (ext > bed).any():
            issues.append(f"bigger than the bed: {ext[0]:.0f} x {ext[1]:.0f} x {ext[2]:.0f} mm")
        bed_area = float(m.area_faces[(m.face_normals[:, 2] < -0.99) & (m.triangles_center[:, 2] < 0.05)].sum())
        if bed_area < 60.0:
            issues.append(f"only {bed_area:.0f} mm² touches the bed (adhesion)")
        bad = []
        for area, flat, span, length, c, zr in _overhang_groups(m):
            if length <= HOLE_MAX or area < 3.0 or span <= 3.5:
                continue                       # tops of small holes and narrow slots, tiny facets
            if c[2] < 1.5 and zr <= 1.0:
                continue                       # edge rounding right at the bed: first layers squash it
            if flat and span <= BRIDGE_MAX:
                continue                       # short bridge
            bad.append((area, span, c))
        for area, span, c in sorted(bad, key=lambda b: -b[0])[:3]:
            issues.append(f"overhang needs support: {area:.0f} mm², {span:.0f} mm across, near ({c[0]:.0f}, {c[1]:.0f}, {c[2]:.0f})")
        pts, th = _thin_walls(m)
        thin = th < MIN_WALL
        if thin.sum() >= 3:
            p = pts[thin][0]
            issues.append(f"{int(thin.sum())} samples thinner than {MIN_WALL} mm (min {th.min():.2f}) e.g. near ({p[0]:.0f}, {p[1]:.0f}, {p[2]:.0f})")
        if verbose:
            print(f"  {name:18s} {ext[0]:5.0f} x {ext[1]:5.0f} x {ext[2]:5.0f} mm, bed {bed_area:6.0f} mm², "
                  f"min wall {np.min(th[np.isfinite(th)]):.2f} mm  {'OK' if not issues else 'PROBLEM'}")
        probs += [f"{name}: {i}" for i in issues]
    return probs


def plate(parts, bed=BED, gap=4.0):
    """Bottom-left packing on a grid: biggest footprint first, each part tried at 0° and 90°."""
    items = []
    for n, s in parts.items():
        bb = s.val().BoundingBox()
        items.append((n, s, bb.xlen, bb.ylen))
    items.sort(key=lambda t: -t[2] * t[3])
    placed, probs, rects, step = [], [], [], 2.0

    def free(x0, y0, x1, y1):
        return all(x1 + gap <= r[0] or r[2] + gap <= x0 or y1 + gap <= r[1] or r[3] + gap <= y0 for r in rects)

    for n, s, w, d in items:
        best = None
        for rot in (0, 90):
            ww, dd = (w, d) if rot == 0 else (d, w)
            y = gap
            while y + dd <= bed - gap + 1e-6 and best is None or (best and y < best[1]):
                x = gap
                while x + ww <= bed - gap + 1e-6:
                    if free(x, y, x + ww, y + dd):
                        if best is None or (y, x) < (best[1], best[0]):
                            best = (x, y, rot, ww, dd)
                        break
                    x += step
                y += step
                if y + dd > bed - gap + 1e-6:
                    break
        if best is None:
            probs.append(f"{n} ({w:.0f} x {d:.0f} mm) does not fit on the {bed:.0f} mm bed with the others")
            continue
        x, y, rot, ww, dd = best
        sh = s.rotate((0, 0, 0), (0, 0, 1), rot) if rot else s
        bb = sh.val().BoundingBox()
        placed.append((n, sh.translate((x - bb.xmin, y - bb.ymin, -bb.zmin)), (x, y, x + ww, y + dd)))
        rects.append((x, y, x + ww, y + dd))
    plate.placed = placed
    used = max((r[3] for _, _, r in placed), default=0)
    print(f"  {len(placed)} of {len(items)} parts placed, bed used to y = {used:.0f} of {bed:.0f} mm")
    return probs
