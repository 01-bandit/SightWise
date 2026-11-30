"""CAD v2 digital validation: everything that must be true BEFORE the single print.

    python checks_v2.py            run every check on the real design, print a report
    python checks_v2.py --prove    run every check on a deliberately BROKEN design and confirm
                                   each one reports the problem (a check that cannot fail
                                   proves nothing)

Checks
  1 collisions   cradles + sensors through their whole tilt range, temples through their whole
                 splay range, ToF boards, camera ribbon path: no overlap with the frame
  2 head_fit     glasses "sat" on 3 heads (small/medium/large): which nose saddle fits, forehead
                 gap, temple splay needed, speaker-to-ear-canal distance, temple vs ear root
  3 fov          rays across every sensor's field of view: nothing printed (or the head) in the way;
                 HC-SR04 near-field: no surface inside its beam within 40 mm (false echoes)
  4 wiring       camera FFC and harness lengths from the CAD coordinates + head/neck model, with
                 the slack the FFC needs for head turning
  5 printability every STL in its print orientation: watertight, on the bed, overhangs > 45°
                 that are not short bridges or small holes, walls thinner than 1.0 mm, bed contact
  6 plate        every printed part on one 256 x 256 mm bed, no footprints touching
  7 tolerances   clearance parameters and measured gaps (cradle/wall, temple/fork) vs FDM minimums
  8 mass         printed + component mass on the head, nose vs ear load (report)
"""
import math
import sys
from pathlib import Path

import cadquery as cq
import numpy as np
import trimesh

import anthro
import glasses as g
import neck_unit as nu
from parts import FIT, M3_CLEAR, M3_TAP

OUT = Path("exports")
BED = 256.0
BRIDGE_MAX = 20.0      # longest unsupported horizontal span we trust in PLA (with part cooling; clean
                       # PLA bridges of 30-50 mm are routine, so 20 mm keeps a wide margin)
HOLE_MAX = 7.0         # overhanging patches smaller than this (tops of horizontal holes) print fine
MIN_WALL = 1.0         # thinnest wall: 2.5 perimeters of a 0.4 mm nozzle
FFC_LEN = 500.0        # the camera ribbon on the shopping list
FFC_SLACK_MIN = 60.0   # head turn 60° left moves the right ear ~30 mm further from the nape, a 30° nod ~15 mm more
NECK_TOP = -78.0       # neck unit top edge at the nape hairline, mm below eye level (medium head)
FFC_EXIT_U = 92.0      # the ribbon leaves the right temple here (mm behind the pivot), right above the ear root


def vol(a, b):
    try:
        return a.intersect(b).val().Volume()
    except Exception:
        return 0.0


def to_mesh(shape, tol=0.2):
    v, t = shape.val().tessellate(tol, 0.2)
    return trimesh.Trimesh(np.array([(p.x, p.y, p.z) for p in v]), np.array(t), process=True)


# ======================================================================= 1
def collisions(mounts=None, shift=0.0, splay_step=4.0, splay=g.SPLAY):
    mounts = mounts or g.MOUNTS
    frame, cr, sb = g.build_frame(), g.build_cradles(), g.sensor_bodies()
    ffc = g.ffc_path_solids()
    probs = []
    for k, m in mounts.items():
        v = vol(cr[k], sb[k])
        if v > 0.5:
            probs.append(f"{k}: sensor body overlaps its own cradle by {v:.1f} mm³")
        a = m.a_min
        while a <= m.a_max + 1e-6:
            body = g.placed(cr[k].union(sb[k]), m, a).translate((shift, 0, 0))
            v = vol(frame, body)
            if v > 1.0:
                probs.append(f"{k} at {a:.0f}°: overlaps the frame by {v:.1f} mm³")
            v = vol(ffc, body)
            if v > 0.5:
                probs.append(f"{k} at {a:.0f}°: pinches the camera ribbon ({v:.1f} mm³)")
            a += 5
    for s, n in ((-1, "L"), (1, "R")):
        v = vol(frame, g.tof_place(g.tof_board_local(), s))
        if v > 0.5:
            probs.append(f"ToF {n} board overlaps the frame by {v:.1f} mm³")
        t = g.temple(s) if s > 0 else g.temple(s).mirror("YZ")
        sp = splay[0]
        while sp <= splay[1] + 1e-6:
            v = vol(frame, g.temple_place(t, s, sp))
            if v > 1.0:
                probs.append(f"temple {n} at splay {sp:+.0f}°: overlaps the frame by {v:.1f} mm³")
            sp += splay_step
    n_ang = sum(int((m.a_max - m.a_min) / 5) + 1 for m in mounts.values())
    print(f"  tested {n_ang} cradle angles, {2 * (int((splay[1] - splay[0]) / splay_step) + 1)} temple positions, 2 ToF boards")
    return probs


# ======================================================================= 2
def _rest_height(saddle_shape, nose_shape, lo=-25.0, hi=25.0):
    """Lower the frame until the saddle touches the nose (bisection on 'overlap > 0.05 mm³')."""
    if vol(saddle_shape.translate((0, 0, hi)), nose_shape) > 0.05:
        return None
    if vol(saddle_shape.translate((0, 0, lo)), nose_shape) <= 0.05:
        return None
    for _ in range(11):
        mid = (lo + hi) / 2
        if vol(saddle_shape.translate((0, 0, mid)), nose_shape) > 0.05:
            lo = mid
        else:
            hi = mid
    return hi


def _spk_world(side, splay, u, dz):
    _, (cy, cz) = g.speaker_pod()
    p_local = cq.Vector(side * (g.T_OUT + 2.0), -u + 6.0 + cy, cz)
    a = math.radians(side * splay)
    x = p_local.x * math.cos(a) - p_local.y * math.sin(a) + side * g.HINGE[0]
    y = p_local.x * math.sin(a) + p_local.y * math.cos(a) + g.HINGE[1]
    return np.array([x, y, p_local.z + dz])


def head_fit(heads=anthro.HEADS, splay=g.SPLAY, max_shift=8.0):
    frame = g.build_frame()
    saddles = {sd.name: g.saddle(sd) for sd in g.SADDLES}
    probs = []
    for h in heads:
        head, nose, cran = anthro.head_solid(h), anthro.nose(h), anthro.cranium(h)
        best = None
        for name, sh in saddles.items():
            dz = _rest_height(sh, nose)
            if dz is None:
                continue
            f = frame.translate((0, 0, dz))
            hit = vol(f, head)
            gap = f.val().distance(cran.val()) if hit < 0.5 else 0.0
            ok = hit < 0.5 and abs(dz) <= max_shift
            if ok and (best is None or abs(dz) < abs(best[1])):
                best = (name, dz, gap)
        if best is None:
            probs.append(f"{h.name} head: no saddle seats the frame within ±{max_shift} mm without the bar hitting the face")
            continue
        name, dz, gap = best
        # temples: smallest splay with 1.5 mm clearance to the head (pods included)
        chosen = None
        sp = splay[0]
        while sp <= splay[1] + 1e-6:
            clear = True
            for s in (-1, 1):
                # the temple RESTS on the ear root (reported below as "temple bottom vs ear root"),
                # so it is tested against the skull + nose; the speaker pod must clear the whole head
                skull = cran.union(nose)
                t = g.temple(s) if s > 0 else g.temple(s).mirror("YZ")
                pod = g.pod_on_temple(91.0) if s > 0 else g.pod_on_temple(91.0).mirror("YZ")
                tw = g.temple_place(t, s, sp).translate((0, 0, dz))
                pw = g.temple_place(pod, s, sp).translate((0, 0, dz))
                if (vol(tw, skull) > 0.05 or tw.val().distance(skull.val()) < 1.5
                        or vol(pw, head) > 0.05 or pw.val().distance(head.val()) < 1.0):
                    clear = False
                    break
            if clear:
                chosen = sp
                break
            sp += 1.0
        if chosen is None:
            probs.append(f"{h.name} head: temples cannot clear the head anywhere in {splay[0]:+.0f}…{splay[1]:+.0f}°")
            continue
        # speaker: slide the pod so the cup sits ~15 mm in front of the ear canal
        x_side = anthro.head_half_width(h, h.tragion_y)
        canal = np.array([x_side, h.tragion_y, h.ear_root_z - 28.0])
        us = np.arange(g.SPK_SLOT[0], g.SPK_SLOT[1] + 0.1, 1.0)
        errs = [abs(_spk_world(1, chosen, u, dz)[1] - (h.tragion_y + 15.0)) for u in us]
        u = float(us[int(np.argmin(errs))])
        d_canal = float(np.linalg.norm(_spk_world(1, chosen, u, dz) - canal))
        ear_gap = (g.Z_T - g.T_H / 2 + dz) - h.ear_root_z
        line = (f"{h.name:6s} saddle {name}: frame sits {dz:+5.1f} mm vs design, forehead gap {gap:4.1f} mm,"
                f" temple splay {chosen:+.0f}°, speaker slot {u:.0f} mm → cup {d_canal:4.1f} mm from the ear canal,"
                f" temple bottom {ear_gap:+.1f} mm vs ear root")
        print("  " + line)
        if not 1.0 <= gap <= 12.0:
            probs.append(f"{h.name}: forehead gap {gap:.1f} mm is outside 1-12 mm (foam pad range)")
        if not 8.0 <= d_canal <= 30.0:
            probs.append(f"{h.name}: speaker {d_canal:.1f} mm from the ear canal (want 8-30)")
        if min(errs) > 4.0:
            probs.append(f"{h.name}: speaker slot can't reach 15 mm in front of the canal (off by {min(errs):.0f} mm)")
        if ear_gap < -4.0:
            probs.append(f"{h.name}: temple presses {-ear_gap:.0f} mm into the ear root")
    return probs


# ======================================================================= 3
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


def fov(extra_blocker=None, angles_override=None, max_dist=300.0):
    frame, cr, sb = g.build_frame(), g.build_cradles(), g.sensor_bodies()
    temples = [g.temple_place(g.temple(1).union(g.pod_on_temple(91)), 1, 6.0),
               g.temple_place(g.temple(-1).union(g.pod_on_temple(91)).mirror("YZ"), -1, 6.0)]
    head = anthro.head_solid(anthro.MEDIUM)
    probs = []
    static = [frame, g.saddle(g.SADDLES[1]), head] + temples
    if extra_blocker is not None:
        static.append(extra_blocker)
    static_mesh = trimesh.util.concatenate([to_mesh(s) for s in static])

    def blocked(origins, dirs, others):
        mesh = trimesh.util.concatenate([static_mesh] + [to_mesh(o) for o in others])
        locs, idx, _ = mesh.ray.intersects_location(origins, dirs, multiple_hits=False)
        hit = np.zeros(len(dirs), bool)
        for p, k in zip(locs, idx):
            if np.linalg.norm(p - origins[k]) < max_dist:
                hit[k] = True
        return hit

    for k, m in g.MOUNTS.items():
        for a in sorted({m.a_min, m.a_start, m.a_max} if angles_override is None else {angles_override[k]}):
            others = [g.placed(cr[k], m, a)] + [g.placed(cr[o].union(sb[o]), g.MOUNTS[o], g.MOUNTS[o].a_start)
                                                for o in g.MOUNTS if o != k]
            origins_local = ([(0, m.face_y + 0.3, 0)] if k == "camera"
                             else [(-13.5, m.face_y + 0.3, 0), (13.5, m.face_y + 0.3, 0)])
            dirs = _dirs(m.fov_v, m.fov_h, a)
            res = []
            for ol in origins_local:
                o = _rotx(np.array(ol, float), -a) + np.array([m.x, g.Y_P, g.Z_P])
                hit = blocked(np.repeat([o], len(dirs), 0), dirs, others)
                res.append(int(hit.sum()))
            print(f"  {k:7s} at {a:5.1f}°: {sum(res)}/{len(dirs) * len(res)} rays blocked")
            if sum(res):
                probs.append(f"{k} at {a:.0f}°: {sum(res)} of {len(dirs) * len(res)} rays blocked")
    # ToF: fixed pockets, 25° cone, yawed outward
    others = [g.placed(cr[o].union(sb[o]), g.MOUNTS[o], g.MOUNTS[o].a_start) for o in g.MOUNTS]
    for s, n in ((-1, "L"), (1, "R")):
        yaw = s * g.TOF_YAW
        o = np.array([s * g.TOF_X, g.TOF_Y, g.Z_P]) + 0.3 * np.array([math.sin(math.radians(yaw)), math.cos(math.radians(yaw)), 0])
        dirs = _dirs(25.0, 25.0, 0.0, yaw=yaw)
        hit = blocked(np.repeat([o], len(dirs), 0), dirs, others)
        print(f"  ToF {n}   yaw {yaw:+.0f}°: {int(hit.sum())}/{len(dirs)} rays blocked")
        if hit.sum():
            probs.append(f"ToF {n}: {int(hit.sum())} rays blocked")
    # HC-SR04 near field: anything inside its ±15° beam within 40 mm of the cans echoes back
    m = g.MOUNTS["hcsr04"]
    others = [g.placed(cr["camera"].union(sb["camera"]), g.MOUNTS["camera"], g.MOUNTS["camera"].a_start)]
    for x in (-13.5, 13.5):
        o = _rotx(np.array([x, m.face_y + 0.3, 0.0]), -m.a_start) + np.array([m.x, g.Y_P, g.Z_P])
        dirs = _dirs(30.0, 30.0, m.a_start, n=9)
        mesh = trimesh.util.concatenate([static_mesh] + [to_mesh(q) for q in others])
        locs, idx, _ = mesh.ray.intersects_location(np.repeat([o], len(dirs), 0), dirs, multiple_hits=False)
        near = sum(1 for p, i in zip(locs, idx) if np.linalg.norm(p - o) < 40.0)
        if near:
            probs.append(f"HC-SR04 can at x={x:+.1f}: {near} beam rays hit a surface within 40 mm (false echoes)")
    return probs


# ======================================================================= 4
def neck_place(p_unit, top_z=-85.0, back_y=None):
    """Neck-unit coordinates → head coordinates. The unit hangs at the nape, head-side wall on
    the neck: unit X = wearer's left (world -X), unit Y = away from the neck (world -Y)."""
    h = anthro.MEDIUM
    back_y = back_y if back_y is not None else h.glabella_y - h.length + 28.0   # back of the neck ≈ 28 mm in front of the occiput
    x, y, z = p_unit
    return np.array([-x, back_y - y, top_z - (nu.H + nu.LID) + z])


def wiring(neck_drop=0.0, splay=6.0, verbose=True, exit_u=FFC_EXIT_U):
    """Lengths along the real path, from CAD coordinates. Returns problems; prints the table."""
    probs, rows = [], []
    top_z = NECK_TOP - neck_drop
    h = anthro.MEDIUM
    a = math.radians(splay)
    tip_r = np.array([g.HINGE[0] + g.T_LEN * math.sin(a), g.HINGE[1] - g.T_LEN * math.cos(a), g.Z_T - 6.0])
    tip_l = tip_r * np.array([-1, 1, 1])
    behind_ear = lambda s: np.array([s * (anthro.head_half_width(h, h.tragion_y - 30) + 4), h.tragion_y - 30, h.ear_root_z - 45])

    def poly(*pts):
        return sum(float(np.linalg.norm(np.array(b) - np.array(a))) for a, b in zip(pts, pts[1:]))

    # --- camera FFC ---
    cam = g.MOUNTS["camera"]
    in_frame = ((g.Z_P - 14.5) - g.BOT) + (g.Y_P - 18.0) + 16.0 + ((g.HINGE[0] - 3.6) - (cam.x)) + 6.0
    ffc_exit = np.array([g.HINGE[0] + exit_u * math.sin(a), g.HINGE[1] - exit_u * math.cos(a), g.Z_T - 6.0])
    temple_run = float(np.linalg.norm(ffc_exit[:2] - np.array([g.HINGE[0] - 3.0, 18.0])))
    cx, _ = nu.pi_to_xz(*nu.CSI_UV)
    slot = neck_place((cx, nu.D, nu.FFC_Z), top_z)                       # outer-wall slot
    over_top = neck_place((cx - 25.0, nu.D + 2.0, nu.H + nu.LID), top_z)  # up the outer face, over the top edge
    free = poly(ffc_exit, behind_ear(1), over_top, slot)
    inside = nu.D - (nu.Y_IN0 + nu.STANDOFF + nu.PI4.t + 4.0)
    total = in_frame + temple_run + free + inside
    slack = FFC_LEN - total
    rows.append(("Camera FFC", f"in frame {in_frame:.0f} + temple {temple_run:.0f} + ear→nape {free:.0f} + in neck unit {inside:.0f}",
                 total, f"{FFC_LEN:.0f} FFC, slack {slack:+.0f} mm (need ≥ {FFC_SLACK_MIN:.0f})"))
    if verbose and neck_drop == 0.0:
        d = 0.0
        while wiring_ffc_slack(d, splay, exit_u) >= FFC_SLACK_MIN:
            d += 2.0
        print(f"  FFC: the neck unit may sit up to {d - 2:.0f} mm lower than its top-at-hairline position before slack < {FFC_SLACK_MIN:.0f} mm")
    if slack < FFC_SLACK_MIN:
        probs.append(f"camera FFC needs {total:.0f} mm of the {FFC_LEN:.0f} mm ribbon: slack {slack:.0f} mm < {FFC_SLACK_MIN:.0f} mm for head turning")

    # --- harness (16 wires): from each sensor to the left temple tip, then to the neck unit ---
    hole = neck_place((nu.X_IN + nu.WALL, nu.HARNESS_YZ[0], nu.HARNESS_YZ[1]), top_z)
    duct_l = np.array([-63.0, 23.0, g.Z_HI + 2.5])
    to_neck = poly(tip_l, behind_ear(-1), hole) + float(np.linalg.norm(tip_l[:2] - np.array([-g.HINGE[0], 30.0]))) + 15.0
    starts = {"ToF R": np.array([g.TOF_X, g.TOF_Y - 2, g.Z_HI]), "ToF L": np.array([-g.TOF_X, g.TOF_Y - 2, g.Z_HI]),
              "HC-SR04": np.array([g.X_HC, g.Y_P, g.Z_HI])}
    for name, p in starts.items():
        run = poly(p, np.array([p[0], 23.0, g.Z_HI + 2.5]), duct_l) + to_neck
        rows.append((f"{name} wires", "sensor → duct → left temple → nape", run, ""))
    spk_r = poly(_spk_world(1, splay, 91, 0), np.array([g.HINGE[0], 20.0, g.Z_HI]), duct_l) + to_neck
    spk_l = poly(_spk_world(-1, splay, 91, 0) * np.array([1, 1, 1]), tip_l) + to_neck - float(np.linalg.norm(tip_l[:2] - np.array([-g.HINGE[0], 30.0])))
    rows.append(("Right speaker pair", "pod → right temple → duct → left temple → nape", spk_r, ""))
    rows.append(("Left speaker pair", "pod → left temple tip → nape", spk_l, ""))
    if verbose:
        print(f"  neck unit top {top_z:.0f} mm below eye level")
        for name, how, L, note in rows:
            cut = math.ceil(L * 1.15 / 50.0) * 50 if "FFC" not in name else FFC_LEN
            print(f"  {name:20s} {L:5.0f} mm  (cut {cut:.0f})  {how}  {note}")
    wiring.rows = rows
    return probs


def wiring_ffc_slack(drop, splay, exit_u):
    wiring(neck_drop=drop, splay=splay, verbose=False, exit_u=exit_u)
    return FFC_LEN - wiring.rows[0][2]


# ======================================================================= 5
def _overhang_groups(mesh, bed_tol=0.3):
    n = mesh.face_normals
    c = mesh.triangles_center
    down = np.where((n[:, 2] < -math.cos(math.radians(45))) & (c[:, 2] > bed_tol))[0]
    if len(down) == 0:
        return []
    adj = mesh.face_adjacency
    sel = set(down.tolist())
    edges = [e for e in adj if e[0] in sel and e[1] in sel]
    groups = trimesh.graph.connected_components(edges, nodes=down, min_len=1)
    out = []
    for gi in groups:
        gi = np.array(list(gi))
        pts = mesh.triangles[gi].reshape(-1, 3)
        area = float(mesh.area_faces[gi].sum())
        flat = bool(np.all(n[gi, 2] < -0.98))
        xy = pts[:, :2]
        # smallest width of the patch: minimum over 36 directions of its projected extent
        widths = []
        for ang in np.linspace(0, math.pi, 36, endpoint=False):
            d = np.array([math.cos(ang), math.sin(ang)])
            pr = xy @ d
            widths.append(pr.max() - pr.min())
        span = min(widths)
        out.append((area, flat, span, max(widths), pts.mean(0), float(np.ptp(pts[:, 2]))))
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


def printability(parts=None, bed=BED, verbose=True):
    parts = parts if parts is not None else all_print_parts()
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


def all_print_parts():
    pp = g.print_parts()
    pp["neck_housing"] = nu.build_housing()
    lid = nu.build_lid()
    bb = lid.val().BoundingBox()
    pp["neck_lid"] = lid.translate((0, 0, -bb.zmin))
    return pp


# ======================================================================= 6
def plate(parts=None, bed=BED, gap=4.0):
    """Bottom-left packing on a grid: biggest footprint first, each part tried at 0° and 90°."""
    parts = parts if parts is not None else all_print_parts()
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


# ======================================================================= 7
def tolerances(fit=FIT, m3_clear=M3_CLEAR, m3_tap=M3_TAP, shift=0.0):
    probs = []
    for name, val, lo, hi in (("board pocket gap (FIT, per side)", fit, 0.3, 0.8),
                              ("M3 clearance hole", m3_clear, 3.3, 3.6),
                              ("M3 self-tap hole", m3_tap, 2.6, 2.9),
                              ("peg slot clearance (per side)", (4.4 - 4.0) / 2, 0.15, 0.4)):
        status = "OK" if lo <= val <= hi else "OUT OF RANGE"
        print(f"  {name:36s} {val:5.2f} mm  (FDM range {lo}-{hi})  {status}")
        if status != "OK":
            probs.append(f"{name} = {val} mm, want {lo}-{hi}")
    frame, cr = g.build_frame(), g.build_cradles()
    for k, m in g.MOUNTS.items():
        c = g.placed(cr[k], m, m.a_start).translate((shift, 0, 0))
        side_gap = frame.val().distance(c.val()) if vol(frame, c) < 0.05 else 0.0
        print(f"  {k:7s} cradle ↔ frame, closest point     {side_gap:5.2f} mm  (want ≥ 0.15: peg in slot)")
        if side_gap < 0.15:
            probs.append(f"{k} cradle only {side_gap:.2f} mm from the frame")
    t = g.temple_place(g.temple(1), 1, 6.0)
    tg = frame.val().distance(t.val()) if vol(frame, t) < 0.05 else 0.0
    print(f"  temple ↔ fork plates                  {tg:5.2f} mm  (want ≥ 0.4)")
    if tg < 0.4:
        probs.append(f"temple only {tg:.2f} mm from the fork")
    return probs


# ======================================================================= 8
PLA = 1.24e-3          # g/mm³
FILL = 0.55            # walls + 20 % infill: printed mass ≈ 55 % of solid PLA for these wall thicknesses
COMPONENTS = {"HC-SR04": 8.5, "Camera Module 3": 4.0, "2x VL53L0X": 2.0, "2x speaker 20 mm": 6.0,
              "harness on head (16 x 28 AWG, ~0.25 m) + FFC": 8.0, "screws (9 x M3, 4 x M2)": 6.0, "foam": 2.0}


def mass():
    asm = g.assembly()
    printed = {n: s.val().Volume() * PLA * FILL for n, s in asm.items()
               if n == "frame" or n.startswith(("cradle", "temple", "saddle"))}
    m_print = sum(printed.values())
    m_comp = sum(COMPONENTS.values())
    total = m_print + m_comp
    # centre of mass along Y (front-back): frame/sensors at the front, temples spread
    ys, ms = [], []
    for n, s in asm.items():
        if n.startswith("sensor") or n.startswith("tof"):
            continue
        c = s.val().Center()
        ys.append(c.y); ms.append(printed.get(n, 0.0))
    ys += [g.Y_P + 10, g.Y_P + 5, g.TOF_Y, -70, 0.0]
    ms += [8.5, 4.0, 2.0, 6.0, 16.0]
    y_cg = float(np.average(ys, weights=ms))
    y_nose, y_ear = 12.0, anthro.MEDIUM.tragion_y + 8
    nose = total * (y_cg - y_ear) / (y_nose - y_ear)
    print(f"  printed parts on the head {m_print:.0f} g + components {m_comp:.0f} g = {total:.0f} g;"
          f" centre of mass {y_cg:.0f} mm in front of the eyes")
    print(f"  without a strap: nose carries {nose:.0f} g, ears {total - nose:.0f} g"
          f" (ordinary glasses: 25-40 g total) → the elastic band must take the forward pull")
    mass.total = total
    return []


CHECKS = {"collisions": collisions, "head_fit": head_fit, "fov": fov, "wiring": wiring,
          "printability": printability, "plate": plate, "tolerances": tolerances, "mass": mass}


# ======================================================================= prove mode
def prove():
    """Feed every check a broken design; each must report at least one problem."""
    blocker = cq.Workplane("XY").box(30, 4, 30).translate((g.X_CAM, g.Y_P + 25, g.Z_P - 10))
    slab = (cq.Workplane("XY").box(20, 20, 4).translate((10, 10, 2))
            .union(cq.Workplane("XY").box(4, 4, 30).translate((2, 2, 15)))
            .union(cq.Workplane("XY").box(40, 40, 3).translate((22, 22, 31.5))))     # 40 mm shelf on a post
    thin = cq.Workplane("XY").box(40, 0.6, 20).translate((20, 0.3, 10)).union(
        cq.Workplane("XY").box(40, 10, 2).translate((20, 5, 1)))
    huge = {"too_big": cq.Workplane("XY").box(300, 20, 10).translate((150, 10, 5))}
    wide_head = anthro.Head("huge", 210, 200, 7, 10, 0.4, 37, -96, 10, 18)
    tall_nose = anthro.Head("beak", 152, 188, 7, 30, 0.4, 37, -88, 10, 18)
    bad_mounts = dict(g.MOUNTS)
    from dataclasses import replace
    bad_mounts["camera"] = replace(g.MOUNTS["camera"], a_max=70)
    cases = [
        ("collisions", lambda: collisions(mounts=bad_mounts), "camera tilted to 70° (past its slot)"),
        ("collisions", lambda: collisions(shift=3.0), "cradles moved 3 mm sideways"),
        ("head_fit", lambda: head_fit(heads=(wide_head,)), "a 210 mm wide head"),
        ("head_fit", lambda: head_fit(heads=(tall_nose,)), "a nose 30 mm in front of the eyes"),
        ("fov", lambda: fov(extra_blocker=blocker), "a plate 25 mm in front of the camera"),
        ("wiring", lambda: wiring(neck_drop=80.0, verbose=False), "neck unit worn 8 cm lower"),
        ("printability", lambda: printability({"shelf_on_post": slab}, verbose=False), "40 mm shelf with no support"),
        ("printability", lambda: printability({"thin_wall": thin}, verbose=False), "0.6 mm wall"),
        ("printability", lambda: printability(huge, verbose=False), "300 mm part"),
        ("plate", lambda: plate(bed=150.0), "150 mm bed"),
        ("tolerances", lambda: tolerances(fit=0.1), "0.1 mm board gap"),
        ("tolerances", lambda: tolerances(shift=0.5), "cradle 0.5 mm off centre"),
    ]
    ok = True
    for name, fn, what in cases:
        probs = fn()
        caught = bool(probs)
        ok &= caught
        print(f"[{'CAUGHT' if caught else 'MISSED'}] {name:12s} broken by: {what}" + (f"  → {probs[0]}" if probs else ""))
    # neck-unit fit check (rear_module code) proven separately: move the FFC into the fan
    old = nu.FFC_Z
    nu.FFC_Z = nu.PI_Z0 + 25.0
    probs = nu.fit_report(nu.build_housing())
    nu.FFC_Z = old
    print(f"[{'CAUGHT' if probs else 'MISSED'}] neck fit     broken by: FFC routed at fan height" + (f"  → {probs[0]}" if probs else ""))
    ok &= bool(probs)
    return 0 if ok else 1


def main(only=None):
    total = []
    for name, fn in CHECKS.items():
        if only and name not in only:
            continue
        print(f"\n== {name} ==")
        probs = fn()
        if name == "plate":
            pl = None
            for _, s, _ in plate.placed:
                pl = s if pl is None else pl.add(s.vals())
            cq.exporters.export(pl, str(OUT / "v2_plate_all_parts.stl"))
        print("  RESULT:", "OK" if not probs else f"{len(probs)} problem(s)")
        for p in probs:
            print("   -", p)
        total += probs
    print("\nneck unit fit:", "OK" if not nu.fit_report(nu.build_housing()) else "PROBLEM")
    print(f"\nTOTAL: {'ALL CHECKS PASS' if not total else f'{len(total)} problem(s)'}")
    return 1 if total else 0


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    if "--prove" in sys.argv:
        sys.exit(prove())
    sys.exit(main([a for a in sys.argv[1:] if not a.startswith("-")]))
