"""GPS reader for the NEO-M8N on /dev/ttyS0 (NMEA 0183, 9600 baud).

A background thread reads NMEA sentences and keeps:
  - the last fix (lat, lon) from GGA (fix quality > 0) or RMC (status A), stale after max_fix_age s;
  - signal health: satellites used (GGA field 7), satellites in view and the best signal strength
    (SNR, dB-Hz) from the GSV sentences of every constellation (GP = GPS, GL = GLONASS, GA, GB).
Every 30 s, and whenever the fix is gained or lost, it prints one line such as
    [GPS] fix=0 used=0 view=4 snr_max=13
so an outdoor test can be diagnosed from the journal (2026-12-10: the walk could not be, the module
only printed "Reading from"). Rule of thumb: a fix needs about 4 satellites at >= 28 dB-Hz; open sky
gives 35-45. 8-13 dB-Hz means the antenna is shielded (body, box lid, Pi/regulator noise).
"""
import threading
import time
from functools import reduce

try:
    import serial
except ImportError:
    serial = None

STATUS_EVERY_S = 30


def checksum_ok(line):
    """'$GNGGA,...*56' -> True when the XOR of the characters between $ and * matches the hex after *.
    Sentences without a checksum are rejected: a byte lost on the serial line must not become a
    position."""
    if not line.startswith("$") or "*" not in line:
        return False
    body, _, given = line[1:].partition("*")
    try:
        return reduce(lambda a, c: a ^ ord(c), body, 0) == int(given[:2], 16)
    except ValueError:
        return False


class GPSHandler:
    def __init__(self, port="/dev/ttyUSB0", baudrate=9600,
                 use_mock=False, mock_coords=(33.6844, 73.0479),
                 max_fix_age=15, clock=time.time, log=print):
        self.port = port
        self.baudrate = baudrate
        self.use_mock = use_mock          # True = fake coords for testing
        self.mock_coords = mock_coords
        self.max_fix_age = max_fix_age    # seconds before a fix is "stale"
        self._clock = clock
        self._log = log

        self.connected = False
        self._ser = None
        self._lock = threading.Lock()
        self._coords = None
        self._fix_time = 0
        self._stop = threading.Event()
        self._thread = None
        # signal health
        self._used = 0                    # satellites used in the solution (GGA)
        self._gsv = {}                    # talker -> {"view": n, "snr": [..]} (complete cycles)
        self._gsv_partial = {}            # talker -> snr list being collected
        self._last_status = -1e9
        self._had_fix = False

    def initialize(self):
        if self.use_mock:
            self.connected = True
            print("[GPS] MOCK mode: using fixed coordinates.")
            return True

        if serial is None:
            print("[GPS ERROR] pyserial not installed: pip install pyserial")
            return False

        try:
            self._ser = serial.Serial(self.port, self.baudrate, timeout=1)
            self.connected = True
            self._thread = threading.Thread(target=self._read_loop, daemon=True)
            self._thread.start()
            print(f"[GPS] Reading from {self.port} @ {self.baudrate}")
            return True
        except Exception as e:
            print(f"[GPS ERROR] Could not open {self.port}: {e}")
            return False

    # ---------- background reader ----------
    def _read_loop(self):
        while not self._stop.is_set():
            try:
                line = self._ser.readline().decode("ascii", errors="ignore").strip()
                if line:
                    self._parse(line)
                self._maybe_log_status()
            except Exception as e:
                print(f"[GPS ERROR] Read failed: {e}")
                time.sleep(1)

    @staticmethod
    def _to_degrees(value, hemisphere):
        # NMEA format: ddmm.mmmm (lat) / dddmm.mmmm (lon). A damaged field gives None, not an exception.
        if not value or not hemisphere:
            return None
        try:
            dot = value.index(".")
            degrees = float(value[:dot - 2])
            minutes = float(value[dot - 2:])
        except ValueError:
            return None
        result = degrees + minutes / 60.0
        return -result if hemisphere in ("S", "W") else result

    def _parse(self, line):
        if not checksum_ok(line):
            return
        f = line.split("*")[0].split(",")
        talker, kind = f[0][1:3], f[0][3:]  # GPGGA / GNGGA -> GGA

        lat = lon = None
        if kind == "GGA" and len(f) > 7:
            with self._lock:
                self._used = int(f[7]) if f[7].isdigit() else 0
            if f[6] not in ("", "0"):
                lat = self._to_degrees(f[2], f[3])
                lon = self._to_degrees(f[4], f[5])
        elif kind == "RMC" and len(f) > 6 and f[2] == "A":
            lat = self._to_degrees(f[3], f[4])
            lon = self._to_degrees(f[5], f[6])
        elif kind == "GSV" and len(f) > 3:
            self._parse_gsv(talker, f)

        if lat is not None and lon is not None:
            with self._lock:
                self._coords = (lat, lon)
                self._fix_time = self._clock()

    def _parse_gsv(self, talker, f):
        # $GPGSV,<total msgs>,<msg no>,<sats in view>,{<prn>,<elev>,<azim>,<snr>} x up to 4
        try:
            total, num, view = int(f[1]), int(f[2]), int(f[3] or 0)
        except ValueError:
            return
        if num == 1:
            self._gsv_partial[talker] = []
        snrs = self._gsv_partial.setdefault(talker, [])
        for k in range(7, len(f), 4):
            if f[k].isdigit():
                snrs.append(int(f[k]))
        if num == total:
            with self._lock:
                self._gsv[talker] = {"view": view, "snr": snrs}
            self._gsv_partial.pop(talker, None)

    # ---------- signal health ----------
    def status(self):
        """{'fix': bool, 'used': n, 'view': n, 'snr_max': dB-Hz or 0} - for logs and spoken hints."""
        fix = self._fresh_coords() is not None
        with self._lock:
            view = sum(g["view"] for g in self._gsv.values())
            snr = max((s for g in self._gsv.values() for s in g["snr"]), default=0)
            return {"fix": fix, "used": self._used, "view": view, "snr_max": snr}

    def _maybe_log_status(self):
        now = self._clock()
        st = self.status()
        if st["fix"] != self._had_fix or now - self._last_status >= STATUS_EVERY_S:
            change = "" if st["fix"] == self._had_fix else (" (fix GAINED)" if st["fix"] else " (fix LOST)")
            self._log(f"[GPS] fix={int(st['fix'])} used={st['used']} view={st['view']} "
                      f"snr_max={st['snr_max']}{change}")
            self._had_fix = st["fix"]
            self._last_status = now

    def no_fix_message(self):
        """What the user hears when there is no fix: what the receiver can hear and what to do."""
        st = self.status() if self.connected and not self.use_mock else {"view": 0, "snr_max": 0}
        if not self.connected:
            return "The GPS is not connected."
        if st["view"] == 0:
            return ("No GPS fix yet. I cannot hear any satellites. Go to an open area with clear sky, "
                    "keep the neck box uncovered, and stand still for a few minutes.")
        weak = " The signal is weak." if st["snr_max"] < 28 else ""
        return (f"No GPS fix yet. I can hear {st['view']} satellites.{weak} Stand still in the open, "
                "away from buildings, for a few minutes, then ask again.")

    # ---------- public API ----------
    def _fresh_coords(self):
        with self._lock:
            if self._coords and (self._clock() - self._fix_time) <= self.max_fix_age:
                return self._coords
        return None

    def get_location(self):
        """Returns (lat, lon) or None if no fresh fix."""
        if not self.connected:
            return None
        if self.use_mock:
            return self.mock_coords
        return self._fresh_coords()

    def stop(self):
        self._stop.set()
        if self._ser:
            self._ser.close()
