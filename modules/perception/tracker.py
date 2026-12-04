"""SORT-style tracker (plan step 3.3): Kalman filter per object + IoU matching, no re-ID.

Why: the detector gives fresh, unconnected boxes every frame. The hazard scorer needs to know
"this chair is the same chair as 200 ms ago" to (a) not repeat an alert every frame and (b) see
whether the object is getting closer. Reference: Bewley et al., "Simple Online and Realtime
Tracking" (SORT), ICIP 2016, https://arxiv.org/abs/1602.00763

State per track: x = [cx, cy, w, h, vcx, vcy, vw, vh] (box centre, size, and their velocities in
pixels/second). Constant-velocity model: over dt seconds, cx += vcx*dt, etc. Using real dt (not
"one frame") matters because the Pi's frame rate wobbles between ~4 and ~6 fps.
"""

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import linear_sum_assignment

from modules.perception.detector import Detection


def iou(a, b) -> float:
    """Intersection over union of two x1,y1,x2,y2 boxes: 1 = identical, 0 = not touching."""
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def _to_z(box):
    """x1,y1,x2,y2 -> measurement z = [cx, cy, w, h]."""
    x1, y1, x2, y2 = box
    return np.array([(x1 + x2) / 2, (y1 + y2) / 2, x2 - x1, y2 - y1])


class KalmanBox:
    """Linear Kalman filter on [cx, cy, w, h] with constant velocity."""

    # H picks the measured part (position + size) out of the 8-dim state.
    H = np.hstack([np.eye(4), np.zeros((4, 4))])

    def __init__(self, box):
        self.x = np.concatenate([_to_z(box), np.zeros(4)])
        # Start: position known to ~10 px (std), velocity unknown (std 1000 px/s). P holds variances = std².
        self.P = np.diag([10.0, 10.0, 10.0, 10.0, 1000.0, 1000.0, 1000.0, 1000.0]) ** 2
        self.R = np.diag([4.0, 4.0, 9.0, 9.0]) ** 2       # detector jitter: ~4 px centre, ~9 px size
        self.q = 200.0                                    # how fast velocities may change (px/s^2)

    def predict(self, dt: float):
        F = np.eye(8)
        F[:4, 4:] = np.eye(4) * dt                        # position += velocity * dt
        # Process noise grows with dt: a long gap means more uncertainty about where it went.
        G = np.vstack([np.eye(4) * dt**2 / 2, np.eye(4) * dt])
        Q = G @ G.T * self.q**2
        self.x = F @ self.x
        self.P = F @ self.P @ F.T + Q
        self.x[2:4] = np.maximum(self.x[2:4], 1.0)        # never a negative box size

    def update(self, box):
        z = _to_z(box)
        y = z - self.H @ self.x                           # innovation: measured minus predicted
        S = self.H @ self.P @ self.H.T + self.R
        K = self.P @ self.H.T @ np.linalg.inv(S)          # Kalman gain: trust in measurement vs model
        self.x = self.x + K @ y
        self.P = (np.eye(8) - K @ self.H) @ self.P

    @property
    def box(self):
        cx, cy, w, h = self.x[:4]
        return (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)


@dataclass
class Track:
    id: int
    cls: str
    kf: KalmanBox
    conf: float
    hits: int = 1              # frames with a matched detection
    misses: int = 0            # consecutive frames without one
    history: list = field(default_factory=list)   # free slot for the hazard scorer's per-track state

    @property
    def box(self):
        return self.kf.box

    @property
    def growth(self) -> float:
        """Relative height growth ḣ/h in 1/s. For an object we approach, time-to-contact ≈ 1/growth."""
        h, vh = self.kf.x[3], self.kf.x[7]
        return float(vh / h) if h > 0 else 0.0


class Tracker:
    def __init__(self, iou_min: float = 0.25, max_misses: int = 3, min_hits: int = 2):
        self.iou_min = iou_min        # below this overlap a detection can't belong to a track
        self.max_misses = max_misses  # plan: keep the ID through 3 missed frames
        self.min_hits = min_hits      # a track must be seen twice before it can raise an alert
        self.tracks: list[Track] = []
        self._next_id = 1
        self._last_t = None

    def update(self, detections: list[Detection], t: float) -> list[Track]:
        """Feed one frame's detections taken at time t (seconds). Returns confirmed, visible tracks."""
        dt = 0.2 if self._last_t is None else max(1e-3, t - self._last_t)
        self._last_t = t
        for tr in self.tracks:
            tr.kf.predict(dt)

        matches, unmatched_dets = self._match(detections)
        matched_tracks = set()
        for ti, di in matches:
            tr, det = self.tracks[ti], detections[di]
            tr.kf.update(det.box)
            tr.conf, tr.hits, tr.misses = det.conf, tr.hits + 1, 0
            matched_tracks.add(ti)
        for ti, tr in enumerate(self.tracks):
            if ti not in matched_tracks:
                tr.misses += 1
        for di in unmatched_dets:
            det = detections[di]
            self.tracks.append(Track(self._next_id, det.cls, KalmanBox(det.box), det.conf))
            self._next_id += 1

        self.tracks = [tr for tr in self.tracks if tr.misses <= self.max_misses]
        return [tr for tr in self.tracks if tr.hits >= self.min_hits and tr.misses == 0]

    def _match(self, detections):
        """Optimal one-to-one assignment (Hungarian algorithm) on cost = 1 - IoU, same class only."""
        if not self.tracks or not detections:
            return [], list(range(len(detections)))
        cost = np.ones((len(self.tracks), len(detections)))
        for ti, tr in enumerate(self.tracks):
            for di, det in enumerate(detections):
                if tr.cls == det.cls:
                    cost[ti, di] = 1.0 - iou(tr.box, det.box)
        rows, cols = linear_sum_assignment(cost)
        matches = [(r, c) for r, c in zip(rows, cols) if cost[r, c] <= 1.0 - self.iou_min]
        matched_dets = {c for _, c in matches}
        return matches, [d for d in range(len(detections)) if d not in matched_dets]
