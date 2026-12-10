import math
import os
import re
import sqlite3
import threading

from modules.outdoor.router import RoadRouter


# Sector center points (lat, lon). Add more as you collect them from Google Maps.
SECTORS = {
    "D-12": (33.701610, 72.947375),
    "E-11": (33.697544, 72.976472),
    "F-6":  (33.728315, 73.077972),
    "F-7":  (33.719935, 73.059476),
    "F-8":  (33.713181, 73.040379),
    "F-9":  (33.700797, 73.019553),
    "F-10": (33.692352, 73.005794),
    "F-11": (33.683844, 72.986772),
    "G-6":  (33.715620, 73.085791),
    "G-7":  (33.706114, 73.069251),
    "G-8":  (33.695730, 73.050229),
    "G-9":  (33.686347, 73.031884),
    "G-10": (33.678026, 73.017373),
    "G-11": (33.667702, 72.999479),
    "G-12": (33.659692, 72.982261),
    "G-13": (33.650993, 72.962337),
    "H-8":  (33.678084, 73.060094),
    "H-9":  (33.672155, 73.046301),
    "H-10": (33.662813, 73.026751),
    "H-11": (33.651436, 73.011592),
    "H-12": (33.640215, 72.995957),
    "H-13": (33.636036, 72.976432),
    "I-8":  (33.668591, 73.071341),
    "I-9":  (33.658606, 73.053401),
    "I-10": (33.649765, 73.037993),
    "I-11": (33.638712, 73.014947),
    "I-12": (33.630780, 73.001817),
}


class NavigationModule:
    UPDATE_INTERVAL = 10      # seconds between guidance updates
    ARRIVAL_RADIUS = 20       # meters
    OFF_ROUTE_M = 40          # meters away from route before recalculating

    def __init__(self, gps_handler, db_path=None, tts_callback=print):
        self.gps = gps_handler
        self.tts = tts_callback

        # Absolute path, so it works no matter where main.py is launched from
        if db_path is None:
            root = os.path.abspath(
                os.path.join(os.path.dirname(__file__), "..", "..")
            )
            db_path = os.path.join(root, "data", "islamabad_map.db")
        self.db_path = db_path

        self.is_navigating = False
        self.current_destination = None
        self.nav_thread = None
        self._stop = threading.Event()

        # Road graph loads in the background so startup is not blocked
        self.router = None
        self._router_error = None
        threading.Thread(target=self._load_router, daemon=True).start()

    def _load_router(self):
        try:
            self.router = RoadRouter()
            print("[NAV] Road map loaded. Navigation is ready.")
        except Exception as e:
            self._router_error = str(e)
            print(f"[NAV ERROR] Could not load road map: {e}")

    # ==================================================
    # MATH HELPERS
    # ==================================================

    @staticmethod
    def _distance_m(lat1, lon1, lat2, lon2):
        R = 6371000
        p1, p2 = math.radians(lat1), math.radians(lat2)
        dp = math.radians(lat2 - lat1)
        dl = math.radians(lon2 - lon1)
        a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
        return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    # ==================================================
    # DATABASE
    # ==================================================

    def _query(self, sql, params=()):
        """Open a fresh connection per call (safe across threads)."""
        if not os.path.exists(self.db_path):
            print(f"[NAV DB] Database missing at {self.db_path}")
            return []
        conn = sqlite3.connect(self.db_path)
        try:
            return conn.execute(sql, params).fetchall()
        finally:
            conn.close()

    def _get_sector(self, lat, lon, max_m=1200):
        """Nearest known sector center within max_m, else None."""
        best, best_d = None, float("inf")
        for name, (s_lat, s_lon) in SECTORS.items():
            d = self._distance_m(lat, lon, s_lat, s_lon)
            if d < best_d:
                best, best_d = name, d
        return best if best_d <= max_m else None

    def _reverse_geocode(self, lat, lon):
        """Returns (street, landmark). Either can be None."""
        try:
            delta = 0.005  # about 500 m box
            rows = self._query(
                """
                SELECT name, type, lat, lon FROM elements
                WHERE name IS NOT NULL AND name != ''
                AND lat BETWEEN ? AND ? AND lon BETWEEN ? AND ?
                """,
                (lat - delta, lat + delta, lon - delta, lon + delta),
            )

            skip = ("road_footway", "road_steps", "road_path", "road_cycleway")
            street, street_d = None, float("inf")
            poi, poi_d = None, float("inf")

            for name, ftype, f_lat, f_lon in rows:
                ftype = ftype or ""
                d = self._distance_m(lat, lon, f_lat, f_lon)
                if ftype.startswith("road_") and ftype not in skip:
                    if d < street_d:
                        street, street_d = name, d
                elif ftype == "poi" and not name.strip().isdigit():
                    if d < poi_d and d <= 300:
                        poi, poi_d = name, d

            print(
                f"[NAV DB] street={street} ({int(street_d) if street else '-'}m), "
                f"landmark={poi} ({int(poi_d) if poi else '-'}m)"
            )
            return street, poi

        except Exception as e:
            print(f"[NAV DB ERROR] Reverse geocode failed: {e}")
            return None, None

    def _find_destination(self, query, near=None):
        """
        Search elements by name. Exact name match wins, then the closest
        match to our position. Returns (name, lat, lon) or None.
        """
        try:
            query = re.sub(r"^(the|a|an)\s+", "", query.strip().lower())
            if not query:
                return None

            rows = self._query(
                """
                SELECT name, lat, lon FROM elements
                WHERE name IS NOT NULL AND name LIKE ? COLLATE NOCASE
                """,
                (f"%{query}%",),
            )
            if not rows:
                return None

            def rank(r):
                exact = 0 if r[0].strip().lower() == query else 1
                if near:
                    return (exact, self._distance_m(near[0], near[1], r[1], r[2]))
                return (exact, len(r[0]))

            rows.sort(key=rank)
            return rows[0]

        except Exception as e:
            print(f"[NAV DB ERROR] Destination search failed: {e}")
            return None

    # ==================================================
    # CURRENT LOCATION
    # ==================================================

    def _no_fix_message(self):
        # The GPS says how many satellites it hears and what to do (2026-12-10: the flat "cannot get a
        # fix" gave no clue whether the antenna was shielded or the module just needed more time).
        msg = getattr(self.gps, "no_fix_message", None)
        return msg() if msg else "I cannot get a GPS fix yet. Please move to an open area and try again."

    def get_current_location_info(self):
        coords = self.gps.get_location()
        if not coords:
            return self._no_fix_message()

        lat, lon = coords
        sector = self._get_sector(lat, lon)
        street, poi = self._reverse_geocode(lat, lon)

        parts = []
        if sector:
            parts.append(f"You are in {sector}, Islamabad")
        else:
            parts.append("You are in Islamabad")
        if street:
            parts.append(f"near {street}")
        if poi:
            parts.append(f"close to {poi}")

        return ", ".join(parts) + f". Latitude {lat:.4f}, longitude {lon:.4f}."

    def get_status(self):
        """Called by CommandRouter for 'where am i'."""
        text = self.get_current_location_info()
        if self.is_navigating and self.current_destination:
            text += f" Navigating to {self.current_destination}."
        return text

    # ==================================================
    # NAVIGATION
    # ==================================================

    def start_navigation(self, destination_query):
        if self.is_navigating:
            return (
                f"Already navigating to {self.current_destination}. "
                "Say stop navigation to cancel."
            )

        if self.router is None:
            if self._router_error:
                return "Navigation is unavailable because the road map failed to load."
            return "The road map is still loading. Please try again in a moment."

        coords = self.gps.get_location()
        if not coords:
            return "I cannot start navigation yet. " + self._no_fix_message()

        dest = self._find_destination(destination_query, near=coords)
        if dest is None:
            return f"I could not find {destination_query} on the map."

        name, d_lat, d_lon = dest

        total = self.router.plan(coords, (d_lat, d_lon))
        if total is None:
            return f"I could not find a walking route to {name}."

        self._stop.clear()
        self.is_navigating = True
        self.current_destination = name

        self.nav_thread = threading.Thread(
            target=self._guidance_loop,
            args=(name, d_lat, d_lon),
            daemon=True,
        )
        self.nav_thread.start()

        return (
            f"Starting navigation to {name}. "
            f"The route is about {int(total)} meters. "
            "Only the command stop navigation will work until you arrive."
        )

    def stop_navigation(self):
        if not self.is_navigating:
            return "No active navigation session to stop."

        self._stop.set()
        self.is_navigating = False
        self.current_destination = None
        return "Navigation stopped. Returning to normal mode."

    def _guidance_loop(self, name, d_lat, d_lon):
        self.tts(f"[NAV] Route active towards {name}.")
        arrived = False

        while not self._stop.is_set():
            coords = self.gps.get_location()

            if not coords:
                self.tts("[NAV] Waiting for GPS signal...")
            else:
                lat, lon = coords

                if self._distance_m(lat, lon, d_lat, d_lon) <= self.ARRIVAL_RADIUS:
                    arrived = True
                    break

                text, left, off = self.router.instruction(coords)

                if off > self.OFF_ROUTE_M:
                    self.tts("[NAV] You are off the route. Recalculating.")
                    if self.router.plan(coords, (d_lat, d_lon)) is not None:
                        text, left, off = self.router.instruction(coords)

                self.tts(f"[NAV] {text}")

            # sleeps 10s but wakes instantly if navigation is stopped
            self._stop.wait(self.UPDATE_INTERVAL)

        if arrived:
            self.tts(f"[NAV] You have arrived at {name}. Navigation finished.")
            self.is_navigating = False
            self.current_destination = None