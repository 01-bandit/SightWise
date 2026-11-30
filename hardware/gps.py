import threading
import time

try:
    import serial
except ImportError:
    serial = None


class GPSHandler:
    def __init__(self, port="/dev/ttyUSB0", baudrate=9600,
                 use_mock=False, mock_coords=(33.6844, 73.0479),
                 max_fix_age=15):
        self.port = port
        self.baudrate = baudrate
        self.use_mock = use_mock          # True = fake coords for testing
        self.mock_coords = mock_coords
        self.max_fix_age = max_fix_age    # seconds before a fix is "stale"

        self.connected = False
        self._ser = None
        self._lock = threading.Lock()
        self._coords = None
        self._fix_time = 0
        self._stop = threading.Event()
        self._thread = None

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
            except Exception as e:
                print(f"[GPS ERROR] Read failed: {e}")
                time.sleep(1)

    @staticmethod
    def _to_degrees(value, hemisphere):
        # NMEA format: ddmm.mmmm (lat) / dddmm.mmmm (lon)
        if not value or not hemisphere:
            return None
        dot = value.index(".")
        degrees = float(value[:dot - 2])
        minutes = float(value[dot - 2:])
        result = degrees + minutes / 60.0
        return -result if hemisphere in ("S", "W") else result

    def _parse(self, line):
        if not line.startswith("$"):
            return
        f = line.split("*")[0].split(",")
        kind = f[0][3:]  # strips talker id: GPGGA / GNGGA -> GGA

        lat = lon = None
        if kind == "GGA" and len(f) > 6 and f[6] not in ("", "0"):
            lat = self._to_degrees(f[2], f[3])
            lon = self._to_degrees(f[4], f[5])
        elif kind == "RMC" and len(f) > 6 and f[2] == "A":
            lat = self._to_degrees(f[3], f[4])
            lon = self._to_degrees(f[5], f[6])

        if lat is not None and lon is not None:
            with self._lock:
                self._coords = (lat, lon)
                self._fix_time = time.time()

    # ---------- public API ----------
    def get_location(self):
        """Returns (lat, lon) or None if no fresh fix."""
        if not self.connected:
            return None
        if self.use_mock:
            return self.mock_coords
        with self._lock:
            if self._coords and (time.time() - self._fix_time) <= self.max_fix_age:
                return self._coords
        return None

    def stop(self):
        self._stop.set()
        if self._ser:
            self._ser.close()
