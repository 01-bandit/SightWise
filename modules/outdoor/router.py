import math
import os
import pickle

import networkx as nx

R = 6371000


def _xy(lat, lon, lat0):
    return (math.radians(lon) * math.cos(math.radians(lat0)) * R,
            math.radians(lat) * R)


def _bearing(a, b):
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dl = math.radians(b[1] - a[1])
    x = math.sin(dl) * math.cos(p2)
    y = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


class RoadRouter:
    TURN_MIN = 30   # degrees of change that counts as a turn

    def __init__(self):
        root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
        self.graphml = os.path.join(root, "data", "islamabad.graphml")
        self.cache = os.path.join(root, "data", "graph_cache.pkl")
        self.G, self.pos = self._load()
        self.ids = list(self.pos)

        # current route
        self.P = []       # list of (lat, lon)
        self.cum = []     # distance from start along route, per point
        self.turns = []   # (point index, signed angle)

    def _load(self):
        if os.path.exists(self.cache):
            with open(self.cache, "rb") as f:
                return pickle.load(f)
        print("[ROUTER] First run: building graph cache (takes a while)...")
        M = nx.read_graphml(self.graphml)
        G, pos = nx.Graph(), {}
        for n, d in M.nodes(data=True):
            pos[n] = (float(d["y"]), float(d["x"]))
        for u, v, d in M.edges(data=True):
            L = float(d["length"])
            if not G.has_edge(u, v) or G[u][v]["length"] > L:
                G.add_edge(u, v, length=L)
        with open(self.cache, "wb") as f:
            pickle.dump((G, pos), f)
        return G, pos

    def _nearest_node(self, lat, lon):
        px, py = _xy(lat, lon, lat)
        best, best_d = None, float("inf")
        for n in self.ids:
            x, y = _xy(*self.pos[n], lat)
            d = (x - px) ** 2 + (y - py) ** 2
            if d < best_d:
                best, best_d = n, d
        return best

    # ---------------- route ----------------

    def plan(self, start, dest):
        """Calculate route. Returns total meters, or None if no route."""
        a = self._nearest_node(*start)
        b = self._nearest_node(*dest)
        try:
            nodes = nx.shortest_path(self.G, a, b, weight="length")
        except nx.NetworkXNoPath:
            return None

        self.P = [tuple(start)] + [self.pos[n] for n in nodes] + [tuple(dest)]

        self.cum = [0.0]
        for i in range(1, len(self.P)):
            lat0 = self.P[i][0]
            x1, y1 = _xy(*self.P[i - 1], lat0)
            x2, y2 = _xy(*self.P[i], lat0)
            self.cum.append(self.cum[-1] + math.hypot(x2 - x1, y2 - y1))

        self.turns = []
        for i in range(1, len(self.P) - 1):
            b1 = _bearing(self.P[i - 1], self.P[i])
            b2 = _bearing(self.P[i], self.P[i + 1])
            delta = (b2 - b1 + 540) % 360 - 180   # + = right
            if abs(delta) >= self.TURN_MIN:
                self.turns.append((i, delta))
        return self.cum[-1]

    # ---------------- guidance ----------------

    def locate(self, pos):
        """Returns (meters along route, meters off route)."""
        lat0 = pos[0]
        px, py = _xy(*pos, lat0)
        best_s, best_off = 0.0, float("inf")
        for i in range(len(self.P) - 1):
            ax, ay = _xy(*self.P[i], lat0)
            bx, by = _xy(*self.P[i + 1], lat0)
            dx, dy = bx - ax, by - ay
            seg = dx * dx + dy * dy
            t = 0 if seg == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / seg))
            off = math.hypot(px - (ax + t * dx), py - (ay + t * dy))
            if off < best_off:
                best_off = off
                best_s = self.cum[i] + t * math.sqrt(seg)
        return best_s, best_off

    @staticmethod
    def _round(m):
        return max(5, int(round(m / 5.0)) * 5)

    def instruction(self, pos):
        """Returns (text, meters_left, meters_off_route)."""
        s, off = self.locate(pos)
        left = self.cum[-1] - s

        for idx, delta in self.turns:
            d = self.cum[idx] - s
            if d > 8:
                side = "right" if delta > 0 else "left"
                if abs(delta) < 60:
                    action = f"bear slightly {side}"
                elif abs(delta) > 135:
                    action = "turn around"
                else:
                    action = f"turn {side}"
                return (f"Walk {self._round(d)} meters, then {action}.", left, off)

        return (f"Walk {self._round(left)} meters straight to reach your destination.",
                left, off)


# Self-test: python modules/outdoor/router.py
if __name__ == "__main__":
    r = RoadRouter()
    total = r.plan((33.6342, 72.9843), (33.655748, 73.0154297))
    print("Route:", int(total), "meters,", len(r.turns), "turns")
    print("Start      :", r.instruction((33.6342, 72.9843)))
    mid = r.P[len(r.P) // 2]
    print("Midway     :", r.instruction(mid))
    print("Off route  :", r.instruction((33.6400, 72.9900)))
