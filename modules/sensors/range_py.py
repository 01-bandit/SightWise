"""Pure-Python range layer: the D7 FALLBACK for the C++ sw-reflex (plan steps 4.1, 8.0, decision D7).

What it does
    Reads the three range sensors on the glasses and turns their numbers into two kinds of events:
      * on_beep(side, mm)        - a VL53L0X at the LEFT or RIGHT hinge sees something closer than 0.5 m
      * on_beep("front", mm)     - the HC-SR04 (forward, ~7 deg down, head/chest height, D51) sees something
                                   closer than 1.5 m ahead (default SONAR_MODE = "front")
      * on_floor(state, delta)   - only with SONAR_MODE = "floor" (sensor 42 deg down, D47): a step DOWN
                                   ("drop"), something ON the floor ("obstacle"), or no echo ("unknown")

Why it exists
    The real system does this in C++ (sw-reflex, D31) because the beep path must be fast (p95 < 100 ms).
    If on Dec 7 the C++ VL53L0X driver does not read the sensors, decision D7 says the SENSORS move to Python
    (this file, using the Adafruit library) while C++ keeps the arbiter + audio. The logic below is the same
    rule set as the C++ reflex, so switching is only a change of who reads the hardware.

How it is organised (so it can be tested on the laptop)
    1. Pure logic, NO hardware imports:  median(), SideGuard, FloorMonitor.  Each takes (reading, time) and
       returns an event or None.  tests/unit/test_range_py.py tests these with made-up numbers.
    2. Hardware helpers (imported lazily, only on the Pi): xshut_readdress_smbus(), open_tof_pair(),
       HcSr04 (lgpio edge timestamps).  tools/bringup.py reuses them.
    3. RangeSensors: one thread per sensor, each writing its newest value into a "mailbox" (a dict guarded
       by a lock), and feeding SideGuard / FloorMonitor, which call the callbacks.
    4. FakeRangeSensors: the same pipeline driven by a scripted timeline, for laptop runs and tests.

Run it:   venv/bin/python -m modules.sensors.range_py            (Pi: real sensors, prints events)
          python -m modules.sensors.range_py --fake               (laptop: scripted timeline)
"""
import argparse
import threading
import time
from collections import deque

# ---------------------------------------------------------------------------------------------------------
# Settings. Pins are BCM numbers from docs/shop_spec.md section 3 (D49). Physical pin numbers in brackets.
# ---------------------------------------------------------------------------------------------------------
I2C_BUS = 1                  # the Pi's I2C bus on pins 3 (SDA) and 5 (SCL)
TOF_DEFAULT_ADDR = 0x29      # every VL53L0X wakes up at this address
TOF_LEFT_NEW_ADDR = 0x30     # ToF #1 (LEFT) is moved here at boot so both can share the bus
TOF_ADDR_REGISTER = 0x8A     # VL53L0X register I2C_SLAVE_DEVICE_ADDRESS (the Pololu/Adafruit drivers use it)
XSHUT_LEFT = 16              # wearer-LEFT ToF XSHUT (pin 36), as built; its INT is GPIO6 (pin 31), unused here
XSHUT_RIGHT = 21             # wearer-RIGHT ToF XSHUT (pin 40); INT GPIO26 (pin 37). GPIO21 needs the I2S overlay
SONAR_TRIG = 23              # HC-SR04 TRIG (pin 16)
SONAR_ECHO = 24              # HC-SR04 ECHO (pin 18) through the 1.5k/2.2k divider (5 V -> ~3.0 V)
GPIO_CHIP = 0                # /dev/gpiochip0 = the 40-pin header on a Pi 4

SPEED_OF_SOUND_MM_PER_S = 343_000   # in air at ~20 C
SONAR_MIN_MM, SONAR_MAX_MM = 20, 4000   # HC-SR04 datasheet: 2 cm - 4 m; outside = not a real echo
SONAR_PERIOD_S = 0.06        # datasheet: wait >= 60 ms between pings so old echoes die out (~16 Hz)
SONAR_TIMEOUT_S = 0.03       # 4 m and back = 8 m / 343 m/s = 23 ms; after 30 ms there will be no echo
TOF_PERIOD_S = 0.035         # one VL53L0X reading takes ~33 ms (default timing budget)
TOF_MAX_MM = 8000            # the VL53L0X reports ~8190 when nothing is in range

# Side guard (same numbers as the C++ reflex and the old modules/sensors/distance.py)
SIDE_THRESHOLD_MM = 500      # beep if something is closer than 0.5 m
SIDE_CONFIRM = 2             # ...for 2 filtered readings in a row (one noisy reading is ignored)
SIDE_COOLDOWN_S = 5.0        # then stay quiet for 5 s for that sensor

# What the HC-SR04 does (D51): "front" = forward head/chest guard (default), "floor" = floor monitor (D47).
SONAR_MODE = "front"

# Front guard (D51): sensor ~7 deg down. The lower edge of its +-15 deg cone (22 deg down) meets the floor
# 1.60 / tan 22 deg = 3.96 m ahead, past the 4 m limit, so any echo under 4 m is a real object.
FRONT_THRESHOLD_MM = 1500    # beep under 1.5 m: ~1.2 s of warning at walking pace (1.2 m/s)
FRONT_CONFIRM = 2            # 2 filtered readings in a row (~0.13 s at 15 Hz)
FRONT_COOLDOWN_S = 3.0       # repeat every 3 s while something stays close

# Floor monitor (D47: sensor 42 deg down, 1.60 m high -> flat floor ~2400 mm away along the beam)
FLOOR_CAL_S = 2.0            # baseline = median of the first 2 s while the user stands still
FLOOR_CAL_MIN_VALID = 0.5    # ...and at least half of those pings must have had an echo
FLOOR_WINDOW = 5             # median of the last 5 pings
FLOOR_DROP_MM = 200          # longer than baseline + 200 mm -> the floor went away (step down)
FLOOR_OBSTACLE_MM = 180      # shorter than baseline - 180 mm -> something stands on the floor
FLOOR_CONFIRM = 4            # the condition must hold for 4 filtered readings in a row (~0.25 s)
FLOOR_COOLDOWN_S = 4.0       # one floor alert per 4 s at most


# =========================================================================================================
# 1. Pure logic (no hardware): tested in tests/unit/test_range_py.py
# =========================================================================================================
def median(values):
    """Middle value of a list (mean of the two middle ones for an even count). None for an empty list.

    A median ignores single wild readings: in [2400, 2410, 9000] the 9000 has no effect on the answer.
    """
    s = sorted(values)
    n = len(s)
    if n == 0:
        return None
    mid = n // 2
    return s[mid] if n % 2 else (s[mid - 1] + s[mid]) / 2


def clean_tof(mm):
    """Turn a raw VL53L0X reading into mm, or None when it means 'nothing in range' or an error."""
    if mm is None or mm <= 0 or mm >= TOF_MAX_MM:
        return None
    return mm


def clean_sonar(mm):
    """Turn a raw HC-SR04 reading into mm, or None (no echo / outside the 2 cm - 4 m the sensor can do)."""
    if mm is None or mm < SONAR_MIN_MM or mm > SONAR_MAX_MM:
        return None
    return mm


class SideGuard:
    """Beep rule for ONE VL53L0X (left or right hinge).

    Rule: filter = median of the last 3 readings; if the filtered value is < 500 mm on 2 consecutive
    readings, emit (side, mm) and then stay quiet for 5 s. 'Nothing in range' (None) counts as far away.
    """

    def __init__(self, side, threshold_mm=SIDE_THRESHOLD_MM, confirm=SIDE_CONFIRM, cooldown_s=SIDE_COOLDOWN_S,
                 clean=None):
        self.side = side
        self.clean = clean or clean_tof       # sensor-specific "is this a real reading?" filter
        self.threshold_mm = threshold_mm
        self.confirm = confirm
        self.cooldown_s = cooldown_s
        self._window = deque(maxlen=3)        # last 3 raw readings
        self._close_count = 0                 # how many filtered readings in a row were close
        self._last_alert = None               # time of the last beep (None = never)
        self.filtered = None                  # newest filtered value, for logs / the world model

    def update(self, mm, now):
        """Feed one reading (mm or None) taken at time `now` (seconds). Returns (side, mm) or None."""
        mm = self.clean(mm)
        # None = nothing in range = "far": use infinity so it can never look close
        self._window.append(mm if mm is not None else float("inf"))
        f = median(self._window)
        self.filtered = None if f == float("inf") else f

        if f < self.threshold_mm:
            self._close_count += 1
        else:
            self._close_count = 0

        cooled = self._last_alert is None or (now - self._last_alert) >= self.cooldown_s
        if self._close_count >= self.confirm and cooled:
            self._last_alert = now
            self._close_count = 0             # the next beep needs fresh confirmation
            return (self.side, int(f))
        return None


def make_front_guard():
    """The HC-SR04 front guard (D51): the side rule with the sonar's own numbers and validity filter."""
    return SideGuard("front", FRONT_THRESHOLD_MM, FRONT_CONFIRM, FRONT_COOLDOWN_S, clean=clean_sonar)


class FloorMonitor:
    """Floor rule for the HC-SR04 pointing 42 deg down at the floor ~1.8 m ahead (D47).

    1. Calibrate: for the first 2 s (user standing still) collect pings. If at least half had an echo,
       baseline = their median (about 2400 mm on a flat floor: 1.60 m / sin 42 deg = 2.39 m).
       Otherwise the floor is 'unknown' and calibration starts again (shiny tiles can scatter the ping).
    2. Monitor: filtered = median of the last 5 pings (at least 3 must have an echo, else 'unknown').
         filtered > baseline + 200 mm for 4 readings in a row -> 'drop'     (the floor fell away: step down)
         filtered < baseline - 180 mm for 4 readings in a row -> 'obstacle' (something is on the floor)
       A missing echo is 'unknown', NEVER 'drop': silence could be a soft or shiny floor, not a hole.
       A head nod that spoils 1-2 pings cannot move a median of 5, so it is ignored.
    3. After an alert, stay quiet for 4 s.  recalibrate() starts step 1 again (e.g. a new floor).

    update() returns an event (state, delta_mm) or None. Events: ('drop', +d), ('obstacle', -d),
    ('unknown', 0) once when the echo is lost, ('ok', 0) once when it comes back.
    """

    def __init__(self, cal_s=FLOOR_CAL_S, drop_mm=FLOOR_DROP_MM, obstacle_mm=FLOOR_OBSTACLE_MM,
                 confirm=FLOOR_CONFIRM, cooldown_s=FLOOR_COOLDOWN_S, window=FLOOR_WINDOW):
        self.cal_s = cal_s
        self.drop_mm = drop_mm
        self.obstacle_mm = obstacle_mm
        self.confirm = confirm
        self.cooldown_s = cooldown_s
        self.window = window
        self.recalibrate()

    def recalibrate(self):
        """Forget the baseline and measure it again over the next cal_s seconds."""
        self.baseline = None
        self.state = "calibrating"
        self._cal_start = None
        self._cal_readings = []
        self._recent = deque(maxlen=self.window)
        self._drop_count = 0
        self._obstacle_count = 0
        self._last_alert = None
        self.filtered = None

    def update(self, mm, now):
        mm = clean_sonar(mm)
        if self.baseline is None:
            return self._calibrate(mm, now)

        # --- monitoring ---
        self._recent.append(mm)
        valid = [r for r in self._recent if r is not None]
        if len(self._recent) < self.window:
            return None                         # wait until the window is full after calibrating
        if len(valid) < (self.window // 2 + 1):
            # most of the last 5 pings had no echo: we do not know what the floor is doing
            self.filtered = None
            self._drop_count = self._obstacle_count = 0
            if self.state != "unknown":
                self.state = "unknown"
                return ("unknown", 0)
            return None

        self.filtered = median(valid)
        delta = self.filtered - self.baseline   # + = farther than the flat floor, - = closer

        if delta > self.drop_mm:
            self._drop_count += 1
            self._obstacle_count = 0
        elif delta < -self.obstacle_mm:
            self._obstacle_count += 1
            self._drop_count = 0
        else:
            self._drop_count = self._obstacle_count = 0
            if self.state != "ok":
                was_unknown = self.state == "unknown"
                self.state = "ok"
                if was_unknown:
                    return ("ok", 0)
            return None

        cooled = self._last_alert is None or (now - self._last_alert) >= self.cooldown_s
        for name, count in (("drop", self._drop_count), ("obstacle", self._obstacle_count)):
            if count >= self.confirm:
                self.state = name
                if cooled:
                    self._last_alert = now
                    self._drop_count = self._obstacle_count = 0
                    return (name, int(delta))
        return None

    def _calibrate(self, mm, now):
        if self._cal_start is None:
            self._cal_start = now
        self._cal_readings.append(mm)
        if now - self._cal_start < self.cal_s:
            return None
        valid = [r for r in self._cal_readings if r is not None]
        if valid and len(valid) >= FLOOR_CAL_MIN_VALID * len(self._cal_readings):
            self.baseline = median(valid)
            self.state = "ok"
            return ("calibrated", int(self.baseline))
        # not enough echoes: report unknown and try again with the next 2 s
        self.state = "unknown"
        self._cal_start = None
        self._cal_readings = []
        return ("unknown", 0)


# =========================================================================================================
# 2. Hardware helpers (lazy imports, Pi only)
# =========================================================================================================
def xshut_readdress_smbus(gpio_handle=None, sleep=time.sleep):
    """Give the two VL53L0X different I2C addresses using their XSHUT pins (needs lgpio + smbus2).

    Both sensors wake up at 0x29, so on a shared bus they would answer at the same time. XSHUT is a
    'shutdown' input: held LOW the sensor is off and invisible on the bus. The trick:
      1. pull BOTH XSHUT low       -> both off (this also resets any address set earlier)
      2. release #1 LEFT (high)    -> only #1 is on, at 0x29
      3. write 0x30 into its address register 0x8A -> #1 now answers at 0x30
      4. release #2 RIGHT (high)   -> #2 comes up at 0x29; no clash any more
    The address is kept in RAM, so this must run after every power-up (and is lost if XSHUT goes low).
    Returns (gpio_handle, smbus) so the caller can keep the XSHUT lines held.
    """
    import lgpio
    from smbus2 import SMBus

    h = gpio_handle if gpio_handle is not None else lgpio.gpiochip_open(GPIO_CHIP)
    lgpio.gpio_claim_output(h, XSHUT_LEFT, 0)      # step 1: both off
    lgpio.gpio_claim_output(h, XSHUT_RIGHT, 0)
    sleep(0.01)
    lgpio.gpio_write(h, XSHUT_LEFT, 1)             # step 2: #1 on at 0x29
    sleep(0.01)                                    # datasheet boot time is 1.2 ms; 10 ms is safe
    bus = SMBus(I2C_BUS)
    # step 3: VL53L0X registers have 8-bit indexes; writing the 7-bit address into 0x8A moves the sensor
    bus.write_byte_data(TOF_DEFAULT_ADDR, TOF_ADDR_REGISTER, TOF_LEFT_NEW_ADDR & 0x7F)
    sleep(0.01)
    lgpio.gpio_write(h, XSHUT_RIGHT, 1)            # step 4: #2 on at 0x29
    sleep(0.01)
    return h, bus


def open_tof_pair(sleep=time.sleep):
    """Run the XSHUT sequence with the Adafruit driver and return {'left': sensor, 'right': sensor}.

    Uses adafruit-circuitpython-vl53l0x (it has set_address). Each returned object has a `.range`
    property in mm. The lgpio handle is stored on the dict so the XSHUT lines stay claimed (high).
    """
    import lgpio
    import board
    import busio
    import adafruit_vl53l0x

    h = lgpio.gpiochip_open(GPIO_CHIP)
    lgpio.gpio_claim_output(h, XSHUT_LEFT, 0)      # both off (resets earlier addresses)
    lgpio.gpio_claim_output(h, XSHUT_RIGHT, 0)
    sleep(0.01)
    i2c = busio.I2C(board.SCL, board.SDA)

    lgpio.gpio_write(h, XSHUT_LEFT, 1)             # only LEFT awake, at 0x29
    sleep(0.01)
    left = adafruit_vl53l0x.VL53L0X(i2c)           # talks to 0x29 = LEFT
    left.set_address(TOF_LEFT_NEW_ADDR)            # LEFT moves to 0x30

    lgpio.gpio_write(h, XSHUT_RIGHT, 1)            # RIGHT wakes at 0x29
    sleep(0.01)
    right = adafruit_vl53l0x.VL53L0X(i2c)

    for s in (left, right):
        s.start_continuous()                       # sensor measures by itself; .range returns the newest
    return {"left": left, "right": right, "_gpio": h, "_i2c": i2c}


class HcSr04:
    """HC-SR04 driver with lgpio edge timestamps (the same method as the C++ reflex's libgpiod code).

    A ping: TRIG high for >= 10 us -> the sensor sends 8 ultrasonic pulses -> ECHO goes high and stays
    high until the echo returns. The kernel timestamps both ECHO edges (nanoseconds), so Python's
    slowness does not matter. Sound travels to the floor AND back, so:
        distance = echo_high_time x speed_of_sound / 2 = t x 343 m/s / 2
        e.g. 14.0 ms x 343 000 mm/s / 2 = 2401 mm (a flat floor at 42 deg)
    """

    def __init__(self, trig=SONAR_TRIG, echo=SONAR_ECHO, gpio_handle=None):
        import lgpio
        self._lgpio = lgpio
        self.trig, self.echo = trig, echo
        self._own_handle = gpio_handle is None
        self.h = lgpio.gpiochip_open(GPIO_CHIP) if gpio_handle is None else gpio_handle
        lgpio.gpio_claim_output(self.h, trig, 0)
        lgpio.gpio_claim_alert(self.h, echo, lgpio.BOTH_EDGES)
        self._rise = None
        self._width_ns = None
        self._done = threading.Event()
        self._cb = lgpio.callback(self.h, echo, lgpio.BOTH_EDGES, self._edge)

    def _edge(self, chip, gpio, level, tick_ns):
        # called by lgpio's thread on every ECHO edge; tick_ns = kernel timestamp of the edge
        if level == 1:
            self._rise = tick_ns
        elif level == 0 and self._rise is not None:
            self._width_ns = tick_ns - self._rise
            self._done.set()

    def ping(self):
        """One measurement in mm, or None when no echo came back within 30 ms."""
        self._rise, self._width_ns = None, None
        self._done.clear()
        self._lgpio.gpio_write(self.h, self.trig, 1)
        time.sleep(0.00001)                        # >= 10 us trigger pulse
        self._lgpio.gpio_write(self.h, self.trig, 0)
        if not self._done.wait(SONAR_TIMEOUT_S) or self._width_ns is None:
            return None
        seconds = self._width_ns / 1e9
        return clean_sonar(seconds * SPEED_OF_SOUND_MM_PER_S / 2)

    def close(self):
        try:
            self._cb.cancel()
            self._lgpio.gpio_free(self.h, self.trig)
            self._lgpio.gpio_free(self.h, self.echo)
            if self._own_handle:
                self._lgpio.gpiochip_close(self.h)
        except Exception:
            pass


# =========================================================================================================
# 3. RangeSensors: threads + mailboxes + the logic above
# =========================================================================================================
def _print_beep(side, mm):
    print(f"[RANGE] BEEP {side} {mm} mm")


def _print_floor(state, delta_mm):
    print(f"[RANGE] FLOOR {state} ({delta_mm:+d} mm)")


class RangeSensors:
    """Reads both VL53L0X and the HC-SR04, each in its own thread, and fires the callbacks.

    Mailbox: latest() returns the newest {'left': (mm, t), 'right': (mm, t), 'floor': (mm, t)}.
    A mailbox keeps only the newest value (no queue), so a slow reader never sees old data.
    """

    def __init__(self, on_beep=_print_beep, on_floor=_print_floor, sonar_mode=None):
        self.on_beep = on_beep
        self.on_floor = on_floor
        self.sonar_mode = sonar_mode or SONAR_MODE
        self.guards = {"left": SideGuard("left"), "right": SideGuard("right")}
        self.front = make_front_guard()
        self.floor = FloorMonitor()
        self._lock = threading.Lock()
        self._latest = {"left": (None, 0.0), "right": (None, 0.0), "floor": (None, 0.0)}
        self._stop = threading.Event()
        self._threads = []
        self._tofs = None
        self._sonar = None

    # --- shared by the real and the fake sensors ---
    def _store(self, key, mm, t):
        with self._lock:
            self._latest[key] = (mm, t)

    def latest(self):
        with self._lock:
            return dict(self._latest)

    def feed_tof(self, side, mm, t):
        self._store(side, clean_tof(mm), t)
        ev = self.guards[side].update(mm, t)
        if ev:
            self.on_beep(*ev)

    def feed_sonar(self, mm, t):
        self._store("floor", clean_sonar(mm), t)     # key kept as "floor" for compatibility: = the sonar
        if self.sonar_mode == "front":
            ev = self.front.update(mm, t)
            if ev:
                self.on_beep(*ev)
            return
        ev = self.floor.update(mm, t)
        if ev and ev[0] != "calibrated":
            self.on_floor(*ev)
        elif ev:
            print(f"[RANGE] floor baseline {ev[1]} mm")

    def recalibrate(self):
        """Measure the floor baseline again (user standing still for 2 s)."""
        self.floor.recalibrate()

    # --- real hardware ---
    def start(self):
        self._tofs = open_tof_pair()
        self._sonar = HcSr04(gpio_handle=self._tofs["_gpio"])   # one handle for all our GPIO lines
        for side in ("left", "right"):
            self._spawn(self._tof_loop, side)
        self._spawn(self._sonar_loop)

    def _spawn(self, fn, *args):
        t = threading.Thread(target=fn, args=args, daemon=True, name=f"range-{fn.__name__}{args}")
        t.start()
        self._threads.append(t)

    def _tof_loop(self, side):
        sensor = self._tofs[side]
        while not self._stop.is_set():
            try:
                mm = sensor.range
            except Exception:                       # an I2C glitch must not kill the thread
                mm = None
            self.feed_tof(side, mm, time.monotonic())
            self._stop.wait(TOF_PERIOD_S)

    def _sonar_loop(self):
        while not self._stop.is_set():
            mm = self._sonar.ping()
            self.feed_sonar(mm, time.monotonic())
            self._stop.wait(SONAR_PERIOD_S)

    def stop(self):
        self._stop.set()
        for t in self._threads:
            t.join(timeout=1)
        if self._sonar:
            self._sonar.close()


# =========================================================================================================
# 4. Fake sensors for the laptop
# =========================================================================================================
# A timeline is a list of segments: (seconds, left_mm, right_mm, sonar_mm). None = no reading/echo.
# Front mode (D51): the sonar looks ahead at head height; None = open space.
FRONT_TIMELINE = [
    (2.0, None, None, None),     # open corridor
    (1.0, 350, None, None),      # a door frame passes on the LEFT at 35 cm -> BEEP left
    (1.0, None, None, 2500),     # a wall 2.5 m ahead: noted, no beep yet
    (1.0, None, None, 1300),     # ... now 1.3 m -> BEEP front
    (0.07, None, None, 800),     # (still close)
    (2.0, None, None, None),     # turned away
    (0.07, None, None, 900),     # one glitch echo -> ignored
    (1.0, None, 420, None),      # wall on the RIGHT -> BEEP right
    (1.0, None, None, None),
]

# Floor mode (D47): the sonar looks 42 deg down at the floor.
FLOOR_TIMELINE = [
    (2.5, None, None, 2400),     # standing still: floor baseline ~2400 mm, nothing at the sides
    (2.0, None, None, 2410),     # walking on flat floor
    (1.0, 350, None, 2400),      # a door frame passes on the LEFT at 35 cm -> BEEP left
    (1.0, None, None, 2700),     # top of a step down: floor 300 mm farther -> FLOOR drop
    (4.5, None, None, 2400),     # flat again (cooldown runs out)
    (0.12, None, None, 2900),    # head nod: 2 wild pings -> ignored by the median of 5
    (1.0, None, 420, 2150),      # bag on the floor (-250 mm) + wall on the RIGHT -> obstacle + BEEP right
    (1.0, None, None, None),     # shiny tile: no echo -> 'unknown', never 'drop'
    (1.0, None, None, 2400),     # echo back -> 'ok'
]


DEFAULT_TIMELINE = FRONT_TIMELINE


class FakeRangeSensors(RangeSensors):
    """Same pipeline as RangeSensors, but readings come from a scripted timeline instead of the I2C/GPIO."""

    def __init__(self, timeline=None, on_beep=_print_beep, on_floor=_print_floor, sonar_mode=None):
        super().__init__(on_beep, on_floor, sonar_mode)
        self.timeline = timeline or (FLOOR_TIMELINE if self.sonar_mode == "floor" else FRONT_TIMELINE)

    def value_at(self, t):
        """(left, right, floor) of the segment that contains time t (seconds from the start)."""
        start = 0.0
        for seconds, left, right, floor in self.timeline:
            if t < start + seconds:
                return left, right, floor
            start += seconds
        return None, None, None

    def duration(self):
        return sum(seg[0] for seg in self.timeline)

    def run_offline(self):
        """Step through the whole timeline in simulated time (no sleeping): used by the tests."""
        t, next_tof, next_sonar = 0.0, 0.0, 0.0
        step = 0.005
        while t < self.duration():
            left, right, floor = self.value_at(t)
            if t >= next_tof:
                self.feed_tof("left", left, t)
                self.feed_tof("right", right, t)
                next_tof += TOF_PERIOD_S
            if t >= next_sonar:
                self.feed_sonar(floor, t)
                next_sonar += SONAR_PERIOD_S
            t += step

    def start(self):
        """Play the timeline in real time in a background thread (for laptop demos of main.py)."""
        t0 = time.monotonic()

        def loop():
            while not self._stop.is_set():
                t = time.monotonic() - t0
                left, right, floor = self.value_at(t % self.duration())
                self.feed_tof("left", left, t)
                self.feed_tof("right", right, t)
                self.feed_sonar(floor, t)
                self._stop.wait(SONAR_PERIOD_S)

        self._spawn(loop)


def main():
    ap = argparse.ArgumentParser(description="Python fallback range layer (D7)")
    ap.add_argument("--fake", action="store_true", help="scripted timeline, no hardware (laptop)")
    ap.add_argument("--seconds", type=float, default=30.0, help="how long to run on the Pi")
    ap.add_argument("--sonar-mode", choices=("front", "floor"), default=SONAR_MODE,
                    help="front: HC-SR04 forward (D51, default); floor: 42 deg down (D47)")
    args = ap.parse_args()
    if args.fake:
        FakeRangeSensors(sonar_mode=args.sonar_mode).run_offline()
        return
    rs = RangeSensors(sonar_mode=args.sonar_mode)
    rs.start()
    try:
        end = time.monotonic() + args.seconds
        while time.monotonic() < end:
            time.sleep(1)
            print("[RANGE] latest", rs.latest())
    finally:
        rs.stop()


if __name__ == "__main__":
    main()
