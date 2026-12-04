"""SightWise hardware bring-up and troubleshooting script (plan step 8.0, used on Dec 7).

What it does
    Checks every piece of hardware the shop fitted, one at a time, and prints ONE line per check:
        PASS  it works
        WARN  it works but something needs attention (e.g. battery below 6.8 V)
        FAIL  it does not work - the line below it says the most likely cause and where to look
        SKIP  the check could not run (library missing, user did not press the button, ...)
    Then it prints a summary table and writes the same results to docs/bringup_<date>.md.

Why
    The shop built the glasses from docs/shop_spec.md, and we only get about 1.5 days with the hardware
    before the freeze. A fixed checklist that points straight at a pin number saves that time.

How it fits the system
    It runs BEFORE the services: stop sw-main / sw-reflex first, because the camera, the I2C sensors and
    the GPIO lines can only be owned by one program at a time. The XSHUT and HC-SR04 code is shared with
    the Python fallback range layer (modules/sensors/range_py.py, decision D7).

How it is built
    Every hardware call goes through a small `Hardware` class. `FakeHardware` returns made-up but realistic
    values, so `--fake` runs the whole script on the laptop (with one deliberately failing check, GPS by
    default, to show what a FAIL looks like). Hardware libraries (smbus2, lgpio, picamera2, pyserial,
    adafruit_vl53l0x) are imported inside the functions that need them: a missing library becomes a SKIP
    line with an install hint, never a crash.

Usage (on the Pi, from /home/bandit/sightwise):
    venv/bin/python tools/bringup.py                    all checks, asks y/n for audio
    venv/bin/python tools/bringup.py --only i2c,sonar   just these checks
    venv/bin/python tools/bringup.py --yes              answer "yes" to the hearing questions
    python tools/bringup.py --fake --yes                laptop: simulated hardware
Check names: power, i2c, tof, sonar, audio, mic, camera, gps, fan, reflex, button (button always runs last).
"""
import argparse
import array
import datetime
import glob
import math
import os
import select
import struct
import subprocess
import sys
import tempfile
import time
import wave

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)                      # so "modules.sensors.range_py" imports when run as a script

from modules.sensors import range_py as rp     # noqa: E402  (pure Python at import time, no hardware)

AUDIO_DEVICE = "plughw:Headphones"            # D46: wired headphones on the Pi jack
MIC_DEVICE = "plughw:CARD=sph0645"            # SPH0645 I2S mic, 32-bit frames, data on the left channel
GPS_PORT, GPS_BAUD = "/dev/serial0", 9600     # NEO-M8N on the Pi UART (pins 8/10)
REFLEX_BIN = os.path.join(REPO, "reflex", "build", "sw-reflex")
BOOT_CONFIG = "/boot/firmware/config.txt"
INA219_ADDR = 0x40
INA219_SHUNT_OHM = 0.1                        # the R100 resistor on the common purple INA219 boards
BATTERY_LOW_V = 6.8                           # D20: below ~6.8 V the XL4015 loses its headroom
TOF_OK_MM = (50, 2000)                        # a plausible reading when pointed at a wall 0.3-1.5 m away

PASS, WARN, FAIL, SKIP = "PASS", "WARN", "FAIL", "SKIP"


class Missing(Exception):
    """A Python library or a command is not installed. Becomes a SKIP line with an install hint."""


def need(module, hint):
    """Import a hardware library only when a check needs it. Raises Missing(hint) if it is absent."""
    try:
        return __import__(module)
    except ImportError as e:
        raise Missing(f"{module} not installed ({e.__class__.__name__}): {hint}")


class Result:
    def __init__(self, name, status, detail, hint=""):
        self.name, self.status, self.detail, self.hint = name, status, detail, hint


# =========================================================================================================
# Real hardware. Every method talks to one device and returns plain numbers/strings.
# =========================================================================================================
class Hardware:
    fake = False

    def __init__(self):
        self._gpio = None

    def sleep(self, s):
        time.sleep(s)

    def run(self, cmd, timeout=10, binary=False):
        """Run a command; returns (exit code, output). Missing command -> Missing."""
        try:
            p = subprocess.run(cmd, capture_output=True, timeout=timeout, text=not binary)
        except FileNotFoundError:
            raise Missing(f"command '{cmd[0]}' not found")
        return p.returncode, (p.stdout if binary else (p.stdout + p.stderr).strip())

    def service_active(self, name):
        try:
            return self.run(["systemctl", "is-active", name], timeout=5)[1] == "active"
        except Exception:
            return False

    # --- power ---
    def vcgencmd(self, *args):
        rc, out = self.run(["vcgencmd", *args])
        if rc != 0:
            raise RuntimeError(out)
        return out

    # --- I2C ---
    def i2c_scan(self):
        """List the I2C addresses that answer on bus 1 (like `i2cdetect -y 1`)."""
        smbus2 = need("smbus2", "sudo apt install python3-smbus2")
        found = []
        with smbus2.SMBus(rp.I2C_BUS) as bus:
            for addr in range(0x03, 0x78):
                try:
                    bus.read_byte(addr)      # a device that exists ACKs its address; others raise OSError
                    found.append(addr)
                except OSError:
                    pass
        return found

    def xshut_readdress(self):
        """Run the XSHUT sequence (#1 LEFT -> 0x30). Keeps the GPIO handle open so XSHUT stays high."""
        need("lgpio", "sudo apt install python3-lgpio")
        need("smbus2", "sudo apt install python3-smbus2")
        self._gpio, bus = rp.xshut_readdress_smbus(self._gpio)
        bus.close()

    def ina219(self):
        """Battery voltage (V) and current (mA) from the INA219 at 0x40, using its power-on defaults."""
        smbus2 = need("smbus2", "sudo apt install python3-smbus2")

        def read_reg(bus, reg):
            # INA219 sends the high byte first; SMBus read_word_data assumes low byte first -> swap
            w = bus.read_word_data(INA219_ADDR, reg)
            return ((w & 0xFF) << 8) | (w >> 8)

        with smbus2.SMBus(rp.I2C_BUS) as bus:
            raw_bus = read_reg(bus, 0x02)        # bus voltage register: bits 15..3, 4 mV per step
            raw_shunt = read_reg(bus, 0x01)      # shunt voltage register: signed, 10 uV per step
        volts = (raw_bus >> 3) * 0.004
        if raw_shunt & 0x8000:                   # two's complement: negative current
            raw_shunt -= 1 << 16
        shunt_v = raw_shunt * 10e-6
        milliamps = shunt_v / INA219_SHUNT_OHM * 1000   # Ohm's law I = V / R across the 0.1 ohm shunt
        return volts, milliamps

    # --- ToF ---
    def tof_open(self):
        need("adafruit_vl53l0x", "venv/bin/pip install adafruit-circuitpython-vl53l0x (tools/pi_setup.sh)")
        need("lgpio", "sudo apt install python3-lgpio")
        if self._gpio is not None:              # free the lines claimed by the I2C check first
            import lgpio
            lgpio.gpiochip_close(self._gpio)
            self._gpio = None
        self._tofs = rp.open_tof_pair()

    def tof_read(self, side):
        try:
            return rp.clean_tof(self._tofs[side].range)
        except OSError:
            return None

    # --- HC-SR04 ---
    def sonar_open(self):
        need("lgpio", "sudo apt install python3-lgpio")
        self._sonar = rp.HcSr04()

    def sonar_ping(self):
        return self._sonar.ping()

    def sonar_close(self):
        self._sonar.close()

    # --- audio / mic ---
    def play(self, wav_path):
        rc, out = self.run(["aplay", "-q", "-D", AUDIO_DEVICE, wav_path], timeout=10)
        if rc != 0:
            raise RuntimeError(out)

    def record(self, seconds):
        """Raw 2-channel S32_LE audio from the SPH0645 (same format as hardware/microphone.py)."""
        cmd = ["arecord", "-q", "-D", MIC_DEVICE, "-c", "2", "-r", "16000", "-f", "S32_LE",
               "-t", "raw", "-d", str(seconds)]
        try:
            p = subprocess.run(cmd, capture_output=True, timeout=seconds + 5)
        except FileNotFoundError:
            raise Missing("command 'arecord' not found: sudo apt install alsa-utils")
        if p.returncode != 0:
            raise RuntimeError(p.stderr.decode(errors="replace").strip() or f"arecord exit {p.returncode}")
        return p.stdout

    # --- camera ---
    def camera_test(self):
        """One 1280x720 stream frame and one 4608x2592 still, with timings (like hardware/camera.py)."""
        picamera2 = need("picamera2", "sudo apt install python3-picamera2")
        if not picamera2.Picamera2.global_camera_info():
            return None                          # libcamera sees no camera at all
        cam = picamera2.Picamera2()
        try:
            cam.configure(cam.create_video_configuration(main={"size": (1280, 720), "format": "RGB888"}))
            cam.start()
            time.sleep(1.0)                      # exposure settles
            t = time.monotonic()
            frame = cam.capture_array("main")
            frame_ms = (time.monotonic() - t) * 1000
            still_cfg = cam.create_still_configuration(main={"size": (4608, 2592), "format": "RGB888"})
            t = time.monotonic()
            still = cam.switch_mode_and_capture_array(still_cfg, "main")
            still_s = time.monotonic() - t
            return {"frame": frame.shape, "frame_ms": frame_ms, "still": still.shape, "still_s": still_s}
        finally:
            cam.stop()
            cam.close()

    # --- GPS ---
    def gps_lines(self, seconds):
        serial = need("serial", "sudo apt install python3-serial")
        lines = []
        with serial.Serial(GPS_PORT, GPS_BAUD, timeout=0.5) as port:
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                line = port.readline().decode("ascii", errors="replace").strip()
                if line:
                    lines.append(line)
        return lines

    # --- fan ---
    def read_file(self, path):
        with open(path) as f:
            return f.read().strip()

    def fan_info(self):
        """Find the gpio-fan cooling device the overlay creates; None if the overlay is not active."""
        temp_c = int(self.read_file("/sys/class/thermal/thermal_zone0/temp")) / 1000
        for dev in glob.glob("/sys/class/thermal/cooling_device*"):
            if self.read_file(os.path.join(dev, "type")) == "gpio-fan":
                return {"path": dev, "state": int(self.read_file(os.path.join(dev, "cur_state"))),
                        "max": int(self.read_file(os.path.join(dev, "max_state"))), "temp_c": temp_c}
        return {"path": None, "temp_c": temp_c}

    def fan_set(self, info, on):
        """Turn the fan on/off: through the overlay's sysfs file (needs root) or GPIO17 directly."""
        if info["path"]:
            with open(os.path.join(info["path"], "cur_state"), "w") as f:
                f.write("1" if on else "0")
            return
        lgpio = need("lgpio", "sudo apt install python3-lgpio")
        if self._gpio is None:
            self._gpio = lgpio.gpiochip_open(rp.GPIO_CHIP)
        lgpio.gpio_claim_output(self._gpio, 17, 1 if on else 0)

    def config_txt(self):
        try:
            return self.read_file(BOOT_CONFIG)
        except OSError:
            return ""

    # --- shutdown button ---
    def button_wait(self, timeout):
        """Wait for a press of the GPIO27 button. Returns 'pressed', 'timeout' or raises."""
        event_dev = find_input_device("shutdown")
        if event_dev is None:
            # overlay not active: read GPIO27 ourselves (button pulls it to GND when pressed)
            lgpio = need("lgpio", "sudo apt install python3-lgpio")
            h = self._gpio if self._gpio is not None else lgpio.gpiochip_open(rp.GPIO_CHIP)
            self._gpio = h
            lgpio.gpio_claim_input(h, 27, lgpio.SET_PULL_UP)
            end = time.monotonic() + timeout
            while time.monotonic() < end:
                if lgpio.gpio_read(h, 27) == 0:
                    return "pressed (GPIO27 read directly: overlay NOT active)"
                time.sleep(0.02)
            return "timeout"
        # The overlay turns the button into a POWER key. systemd-logind would power the Pi off on a press,
        # so first take an "inhibitor lock" that tells logind to ignore the power key while we test.
        inhibit = None
        for prefix in ([], ["sudo", "-n"]):
            p = subprocess.Popen(prefix + ["systemd-inhibit", "--what=handle-power-key", "--who=bringup",
                                           "--why=button test", "--mode=block", "sleep", str(timeout + 2)],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(0.5)
            if p.poll() is None:                 # still running = we hold the lock
                inhibit = p
                break
        if inhibit is None:
            print("    WARNING: could not block the power key: a press WILL shut the Pi down "
                  "(results are already saved). Ctrl+C now to skip.")
        try:
            ev_size = struct.calcsize("llHHi")   # struct input_event: time (2 longs), type, code, value
            with open(event_dev, "rb", buffering=0) as f:   # unbuffered: select() sees every event
                end = time.monotonic() + timeout
                while time.monotonic() < end:
                    ready, _, _ = select.select([f], [], [], max(0.0, end - time.monotonic()))
                    if not ready:
                        break
                    _, _, ev_type, code, value = struct.unpack("llHHi", f.read(ev_size))
                    if ev_type == 1 and value == 1:       # EV_KEY, key down
                        return f"pressed (key code {code} on {event_dev})"
            return "timeout"
        finally:
            if inhibit:
                inhibit.terminate()

    # --- sw-reflex ---
    def reflex_run(self, seconds):
        """Start sw-reflex --sensors-only, let it run, stop it. Returns (still running?, output)."""
        p = subprocess.Popen([REFLEX_BIN, "--sensors-only"], stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True)
        time.sleep(seconds)
        alive = p.poll() is None
        p.terminate()
        try:
            out, _ = p.communicate(timeout=2)
        except subprocess.TimeoutExpired:
            p.kill()
            out, _ = p.communicate()
        return alive, out

    def reflex_exists(self):
        return os.path.exists(REFLEX_BIN) and os.access(REFLEX_BIN, os.X_OK)


def find_input_device(name_part):
    """/dev/input/eventN of the input device whose name contains name_part (from /proc/bus/input/devices)."""
    try:
        with open("/proc/bus/input/devices") as f:
            blocks = f.read().split("\n\n")
    except OSError:
        return None
    for block in blocks:
        name = next((ln for ln in block.splitlines() if ln.startswith("N: Name=")), "")
        handlers = next((ln for ln in block.splitlines() if ln.startswith("H: Handlers=")), "")
        if name_part in name.lower():
            for word in handlers.split("=", 1)[-1].split():
                if word.startswith("event"):
                    return "/dev/input/" + word
    return None


# =========================================================================================================
# Fake hardware for the laptop: realistic values, no sleeping, one injected failure.
# =========================================================================================================
class FakeHardware(Hardware):
    """Simulates every device. `fail` = set of check names that should behave like broken hardware."""
    fake = True

    def __init__(self, fail=()):
        super().__init__()
        self.fail = set(fail)
        self.covered = None          # which ToF the "user" is covering (set by the prompts)
        self._ping = 0

    def sleep(self, s):
        pass

    def service_active(self, name):
        return False

    def vcgencmd(self, *args):
        if args[0] == "get_throttled":
            return "throttled=0x50005" if "power" in self.fail else "throttled=0x0"
        if args[0] == "measure_temp":
            return "temp=51.6'C"
        return "volt=0.8600V"

    def i2c_scan(self):
        return [0x29, 0x40] if "i2c" in self.fail else [0x29, 0x30, 0x40]

    def xshut_readdress(self):
        pass

    def ina219(self):
        return 7.62, 1180.0

    def tof_open(self):
        pass

    def tof_read(self, side):
        if "tof" in self.fail:
            return None                       # always 'nothing in range'
        if self.covered == side:
            return 32
        return 820 if side == "left" else 760

    def sonar_open(self):
        pass

    def sonar_ping(self):
        self._ping += 1
        if "sonar" in self.fail:
            return None
        if self.covered == "wall_1m":     # front mode: facing a wall 1 m away
            return [1004, 998, 1011, None, 1002, 995, 1007, 1001, 999, 1005][self._ping % 10]
        if self.covered == "open":        # front mode: open space, the floor must NOT echo (beyond 4 m)
            return [None, None, None, 4210, None, None, None, None, None, None][self._ping % 10]
        return [2385, 2392, None, 2401, 2388, 2397, 2390, 2410, 2383, 2395][self._ping % 10]

    def sonar_close(self):
        pass

    def play(self, wav_path):
        if "audio" in self.fail:
            raise RuntimeError("aplay: main:850: audio open error: No such file or directory")

    def record(self, seconds):
        # 1 s of a quiet room: a 300 Hz tone at a small level, left channel only, in the top 18 bits
        frames = array.array("i")
        amp = 0 if "mic" in self.fail else 400 * 65536
        for i in range(16000 * seconds):
            frames.append(int(amp * math.sin(2 * math.pi * 300 * i / 16000)))   # left
            frames.append(0)                                                    # right (unused)
        return frames.tobytes()

    def camera_test(self):
        if "camera" in self.fail:
            return None
        return {"frame": (720, 1280, 3), "frame_ms": 5.2, "still": (2592, 4608, 3), "still_s": 0.41}

    def gps_lines(self, seconds):
        if "gps" in self.fail:
            return []
        return ["$GNRMC,101500.00,V,,,,,,,041226,,,N*65",
                "$GNGGA,101500.00,,,,,0,00,99.99,,,,,,*7D",
                "$GNGSV,1,1,01,05,,,22*63"]

    def fan_info(self):
        return {"path": "/sys/class/thermal/cooling_device0", "state": 0, "max": 1, "temp_c": 51.6}

    def fan_set(self, info, on):
        if "fan" in self.fail:
            raise PermissionError("[Errno 13] Permission denied")

    def config_txt(self):
        return "dtparam=i2c_arm=on\nenable_uart=1\ndtoverlay=gpio-fan,gpiopin=17,temp=60000\n" \
               "dtoverlay=gpio-shutdown,gpio_pin=27\n"

    def button_wait(self, timeout):
        return "timeout" if "button" in self.fail else "pressed (key code 116 on /dev/input/event0)"

    def reflex_exists(self):
        return True

    def reflex_run(self, seconds):
        if "reflex" in self.fail:
            return False, "terminate called after throwing an instance of 'std::runtime_error'"
        return True, "L 812 mm  R 760 mm  F 2391 mm  (left 28 Hz, right 28 Hz, sonar 16 Hz)\n" * 3


# =========================================================================================================
# The checks. Each takes a Ctx and returns a list of Results.
# =========================================================================================================
class Ctx:
    """What every check needs: the hardware, the options and the way to talk to the user."""

    def __init__(self, hw, args):
        self.hw, self.args = hw, args

    def ask(self, question):
        """Yes/no question. --yes answers yes; in fake mode too (so tests never wait for input)."""
        if self.args.yes or self.hw.fake:
            print(f"    {question} [y/n] y (auto)")
            return True
        return input(f"    {question} [y/n] ").strip().lower().startswith("y")

    def wait_user(self, message, tag=None, seconds=3):
        """Tell the user to do something; wait for Enter (or `seconds` with --yes)."""
        if self.hw.fake:
            self.hw.covered = tag
            print(f"    >> {message} (fake: done)")
            return
        if self.args.yes:
            print(f"    >> {message} ({seconds} s)")
            time.sleep(seconds)
        else:
            input(f"    >> {message}, then press Enter ")


def check_power(ctx):
    hw = ctx.hw
    out = hw.vcgencmd("get_throttled")             # e.g. "throttled=0x0"
    value = int(out.split("=")[1], 16)
    temp = hw.vcgencmd("measure_temp").split("=")[1]
    volts = hw.vcgencmd("measure_volts").split("=")[1]
    detail = f"{out}, {temp}, core {volts}"
    if value == 0:
        return [Result("power", PASS, detail)]
    # The firmware sets one bit per problem. Bits 0-3 = happening NOW, bits 16-19 = happened since boot.
    names = {0: "under-voltage now", 1: "ARM frequency capped now", 2: "throttled now",
             3: "soft temperature limit now", 16: "under-voltage since boot", 17: "freq capped since boot",
             18: "throttled since boot", 19: "soft temp limit since boot"}
    bits = [n for b, n in names.items() if value & (1 << b)]
    hint = ("under-voltage: XL4015 below 5.1 V under load or a thin/long USB-C lead; re-set it to 5.1 V"
            if value & 0x10001 else "too hot: check the heatsink and that the fan blows across it")
    return [Result("power", FAIL, detail + " (" + "; ".join(bits) + ")", hint)]


def check_i2c(ctx):
    hw = ctx.hw
    results = []
    try:
        hw.xshut_readdress()
        note = "after XSHUT sequence"
    except Missing as e:
        note = f"XSHUT sequence skipped ({e})"       # still scan: smbus2 alone can list the devices
    except OSError as e:
        # nothing ACKed at 0x29 while only #1 was awake: XSHUT wiring or the sensor itself
        note = f"XSHUT sequence failed ({e})"
    found = hw.i2c_scan()
    seen = " ".join(f"0x{a:02x}" for a in found) or "nothing"
    want = {0x29, 0x30, 0x40}
    missing = want - set(found)
    if not found:
        results.append(Result("i2c", FAIL, f"{note}: {seen}",
                              "no I2C devices: I2C off (pi_setup.sh, reboot) or SDA/SCL/3V3/GND not connected "
                              "(pins 3, 5, 17, 9)"))
    elif not missing:
        results.append(Result("i2c", PASS, f"{note}: {seen}"))
    elif missing == {0x30}:
        results.append(Result("i2c", FAIL, f"{note}: {seen}",
                              "only 0x29 seen: XSHUT wires missing or ToF #1 not readdressed; check pin 40/36 "
                              "(GPIO21 LEFT, GPIO16 RIGHT)"))
    elif 0x29 in missing and 0x30 in missing:
        results.append(Result("i2c", FAIL, f"{note}: {seen}",
                              "no VL53L0X: glasses cable SDA/SCL/3V3/GND (pins 3, 5, 17, 9) or both boards"))
    elif missing == {0x29}:
        # If the XSHUT wires do nothing, BOTH sensors are awake when 0x30 is written, so both move to 0x30
        results.append(Result("i2c", FAIL, f"{note}: {seen}",
                              "only 0x30 seen: XSHUT wires not working (both sensors moved together) or "
                              "ToF #2 RIGHT dead; check pin 36 (GPIO16) and pin 40 (GPIO21)"))
    else:
        results.append(Result("i2c", FAIL, f"{note}: {seen}", "INA219 missing: see the ina219 line"))

    # INA219: battery voltage and current
    if 0x40 not in found:
        results.append(Result("ina219", FAIL, "no device at 0x40",
                              "INA219 VCC/GND/SDA/SCL (pins 17, 25, 3, 5); address pads must be open"))
    else:
        v, ma = hw.ina219()
        detail = f"battery {v:.2f} V, {ma:.0f} mA"
        if v < 1.0:
            results.append(Result("ina219", WARN, detail,
                                  "~0 V: KCD1 off or the Pi is on a wall adapter (fine on the bench)"))
        elif v < BATTERY_LOW_V:
            results.append(Result("ina219", WARN, detail, f"below {BATTERY_LOW_V} V: charge the 2S pack (8.4 V full)"))
        else:
            results.append(Result("ina219", PASS, detail))
    return results


def read_tof_median(hw, side, n=5):
    vals = []
    for _ in range(n):
        vals.append(hw.tof_read(side))
        hw.sleep(rp.TOF_PERIOD_S)
    valid = [v for v in vals if v is not None]
    return rp.median(valid) if len(valid) >= 3 else None


def check_tof(ctx):
    hw = ctx.hw
    hw.tof_open()
    ctx.wait_user("Point the glasses at a wall 0.3-1.5 m away and hold still")
    results, base = [], {}
    for side, num, pin in (("left", 1, "40"), ("right", 2, "36")):
        mm = read_tof_median(hw, side)
        base[side] = mm
        lo, hi = TOF_OK_MM
        if mm is not None and lo <= mm <= hi:
            results.append(Result(f"tof_{side}", PASS, f"ToF #{num} {side.upper()} {mm:.0f} mm"))
        else:
            got = "no reading (out of range/error)" if mm is None else f"{mm:.0f} mm"
            results.append(Result(f"tof_{side}", FAIL, f"ToF #{num} {side.upper()} {got}",
                                  f"expected {lo}-{hi} mm: something over the sensor window, not facing the "
                                  f"wall, or XSHUT (pin {pin}) wiring"))
    if None in base.values():
        results.append(Result("tof_map", SKIP, "needs both ToF readings"))
        return results

    # Mapping test: cover one sensor, its value must drop and the other must not
    drops = {}
    for covered in ("left", "right"):
        ctx.wait_user(f"Cover the {covered.upper()} sensor with your palm (~2 cm away)", tag=covered)
        now = {s: read_tof_median(hw, s) for s in ("left", "right")}
        drops[covered] = {s: (now[s] is not None and now[s] < 0.6 * base[s]) for s in now}
    hw.covered = None
    ok = drops["left"] == {"left": True, "right": False} and drops["right"] == {"left": False, "right": True}
    swapped = drops["left"] == {"left": False, "right": True} and drops["right"] == {"left": True, "right": False}
    if ok:
        results.append(Result("tof_map", PASS, "covering LEFT drops left, covering RIGHT drops right"))
    elif swapped:
        results.append(Result("tof_map", FAIL, "LEFT and RIGHT are swapped",
                              "XSHUT wires on GPIO21/GPIO16 (pins 40/36) swapped or boards mislabelled; "
                              "swap the wires or the pin constants in range_py.py / reflex"))
    else:
        results.append(Result("tof_map", FAIL, f"unclear: {drops}", "cover the window fully; repeat --only tof"))
    return results


def _pings(hw, n=10):
    out = []
    for _ in range(n):
        out.append(hw.sonar_ping())
        hw.sleep(rp.SONAR_PERIOD_S)        # 60 ms between pings so the last echo has died out
    return out


def check_sonar(ctx):
    """HC-SR04 in FRONT mode (D51: forward, ~7 deg down, head/chest height).

    1. Facing a wall 1.0 m away: the median must be 1.0 m +-15 % (wiring, divider and timing work).
    2. Facing open space: the floor must NOT echo. At 7 deg down the beam's lower edge (22 deg down) meets
       the floor ~3.96 m ahead, beyond the 4 m limit, so steady echoes under 3.5 m mean the sensor is
       tilted too far down (it would beep at the floor). The tilt that explains a floor echo at slant
       distance r is asin(h / r), the same triangle as the floor mode.
    """
    hw, args = ctx.hw, ctx.args
    if args.sonar_mode == "floor":
        return check_sonar_floor(ctx)
    hw.sonar_open()
    try:
        ctx.wait_user("Wear the glasses and face a wall squarely from 1.0 m away", tag="wall_1m")
        wall = _pings(hw)
        ctx.wait_user("Now face open space (nothing within 4 m at head height), look straight ahead", tag="open")
        open_space = _pings(hw)
    finally:
        hw.sonar_close()
    results = []
    valid = [p for p in wall if p is not None]
    if not valid:
        return [Result("sonar", FAIL, "wall at 1 m: 10/10 no echo",
                       "TRIG GPIO23 (pin 16), ECHO divider -> GPIO24 (pin 18), 5V pin 4, GND pin 9; "
                       "check ~3.0 V at the divider")]
    med = rp.median(valid)
    detail = f"wall at 1.0 m: median {med:.0f} mm, {len(valid)}/10 valid"
    if abs(med - 1000) <= 150 and len(valid) >= 8:
        results.append(Result("sonar", PASS, detail))
    else:
        results.append(Result("sonar", WARN, detail, "re-measure the 1 m; loose ECHO wire if many pings are lost"))
    near = [p for p in open_space if p is not None and p < 3500]
    detail = f"open space: {len(near)}/10 echoes under 3.5 m"
    if len(near) <= 2:
        results.append(Result("sonar_front", PASS, detail + f" (beam clears the floor at {args.tilt:.0f} deg)"))
    else:
        fm = rp.median(near)
        implied = math.degrees(math.asin(min(1.0, args.height * 1000 / fm)))
        results.append(Result("sonar_front", WARN, detail + f", median {fm:.0f} mm: implies ~{implied:.0f} deg down",
                              "sensor sees the floor: tilt it up towards 7 deg, or something is in front of it"))
    return results


def check_sonar_floor(ctx):
    """HC-SR04 in FLOOR mode (D47, sensor 42 deg down): flat-floor slant range vs the expected h / sin(tilt)."""
    hw, args = ctx.hw, ctx.args
    hw.sonar_open()
    ctx.wait_user("Wear the glasses, stand still on a flat floor, look straight ahead")
    pings = []
    try:
        for _ in range(10):
            pings.append(hw.sonar_ping())
            hw.sleep(rp.SONAR_PERIOD_S)    # 60 ms between pings so the last echo has died out
    finally:
        hw.sonar_close()
    valid = [p for p in pings if p is not None]
    no_echo = len(pings) - len(valid)
    if not valid:
        return [Result("sonar", FAIL, "10/10 no echo",
                       "TRIG GPIO23 (pin 16), ECHO divider -> GPIO24 (pin 18), 5V pin 4, GND pin 9; "
                       "check ~3.0 V at the divider; floor within 4 m?")]
    med = rp.median(valid)
    detail = f"median {med:.0f} mm, {len(valid)}/10 valid, {no_echo} no echo"
    results = []
    if no_echo <= 2:
        results.append(Result("sonar", PASS, detail))
    else:
        results.append(Result("sonar", WARN, detail,
                              "many missed echoes: shiny floor scatters the ping, or a loose ECHO wire"))
    # Flat floor: the beam hits the floor after h / sin(tilt) metres (right triangle: height opposite tilt)
    expected = args.height / math.sin(math.radians(args.tilt)) * 1000
    implied = math.degrees(math.asin(min(1.0, args.height * 1000 / med)))   # tilt that would give `med`
    detail = (f"slant {med:.0f} mm vs expected {expected:.0f} mm ({args.tilt:.0f} deg, {args.height:.2f} m); "
              f"implies {implied:.1f} deg")
    if abs(med - expected) <= 0.15 * expected:
        results.append(Result("sonar_floor", PASS, detail))
    else:
        results.append(Result("sonar_floor", WARN, detail,
                              f"HC-SR04 angle differs from {args.tilt:.0f} deg: measure it and put it in config.py"))
    return results


def make_beep(path, channel, freq=880, seconds=0.6, rate=22050):
    """Stereo WAV with a tone in ONE channel (0 = left, 1 = right) and silence in the other."""
    frames = array.array("h")
    for i in range(int(rate * seconds)):
        s = int(12000 * math.sin(2 * math.pi * freq * i / rate))
        frames.extend((s, 0) if channel == 0 else (0, s))       # samples alternate L, R, L, R ...
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(frames.tobytes())


def check_audio(ctx):
    results = []
    with tempfile.TemporaryDirectory() as d:
        for ch, side in ((0, "left"), (1, "right")):
            path = os.path.join(d, f"beep_{side}.wav")
            make_beep(path, ch)
            try:
                ctx.hw.play(path)
            except RuntimeError as e:
                results.append(Result(f"audio_{side}", FAIL, str(e)[:80],
                                      "aplay -l must list 'Headphones'; dtparam=audio=on in config.txt"))
                continue
            if ctx.ask(f"Did you hear the beep in the {side.upper()} ear only?"):
                results.append(Result(f"audio_{side}", PASS, f"beep on {AUDIO_DEVICE} {side} channel"))
            else:
                results.append(Result(f"audio_{side}", FAIL, "user did not hear it in that ear",
                                      "plug fully in; alsamixer volume; earbuds swapped L/R?"))
    return results


def check_mic(ctx):
    ctx.wait_user("Talk or clap during the next second", seconds=0)
    try:
        raw = ctx.hw.record(1)
    except RuntimeError as e:
        return [Result("mic", FAIL, str(e)[:80],
                       f"`arecord -l` must list sph0645: I2S mic overlay in config.txt, then reboot ({MIC_DEVICE})")]
    samples = array.array("i")
    samples.frombytes(raw[: len(raw) // 4 * 4])
    left = [s / 65536.0 for s in samples[0::2]]   # mic data is on the left channel, in the top bits
    if not left:
        return [Result("mic", FAIL, "no audio data", "arecord -l must list sph0645 (I2S mic overlay)")]
    mean = sum(left) / len(left)                   # remove the DC offset the mic adds
    rms = math.sqrt(sum((x - mean) ** 2 for x in left) / len(left))   # root-mean-square = loudness
    detail = f"1 s recorded, RMS {rms:.1f} (16-bit scale), {len(left)} samples"
    if rms < 2.0:
        return [Result("mic", FAIL, detail,
                       "silent: SPH0645 BCLK/LRCL/DOUT on pins 12/35/38, SEL to GND (pin 39), 3V on pin 1")]
    return [Result("mic", PASS, detail)]


def check_camera(ctx):
    r = ctx.hw.camera_test()
    if r is None:
        return [Result("camera", FAIL, "no camera detected",
                       "ribbon: contacts towards HDMI on the Pi, seated both ends; `rpicam-hello --list-cameras`")]
    return [Result("camera", PASS, f"frame {r['frame'][1]}x{r['frame'][0]} in {r['frame_ms']:.1f} ms, "
                                   f"still {r['still'][1]}x{r['still'][0]} in {r['still_s']:.2f} s")]


def nmea_ok(line):
    """True if an NMEA sentence's checksum matches: XOR of every char between '$' and '*'."""
    if not line.startswith("$") or "*" not in line:
        return False
    body, _, given = line[1:].partition("*")
    calc = 0
    for ch in body:
        calc ^= ord(ch)
    try:
        return calc == int(given[:2], 16)
    except ValueError:
        return False


def check_gps(ctx):
    lines = ctx.hw.gps_lines(5)
    good = [ln for ln in lines if nmea_ok(ln)]
    if not lines:
        return [Result("gps", FAIL, f"no data on {GPS_PORT} in 5 s",
                       "GPS TX -> pin 10 (RXD), 5V pin 2, GND pin 25; enable_uart=1, serial console off "
                       "(pi_setup.sh); LED on the module blinking?")]
    if not good:
        return [Result("gps", FAIL, f"{len(lines)} lines, none valid NMEA",
                       "garbage = wrong baud (expect 9600) or the serial console is still on serial0")]
    fix = "no fix"
    for ln in good:
        f = ln.split("*")[0].split(",")
        if f[0].endswith("GGA") and len(f) > 7 and f[6] not in ("", "0"):
            fix = f"fix, {int(f[7] or 0)} satellites"
        elif f[0].endswith("RMC") and len(f) > 2 and f[2] == "A" and fix == "no fix":
            fix = "fix (RMC)"
    note = "" if fix != "no fix" else " (normal indoors: go outside for a fix)"
    return [Result("gps", PASS, f"{len(good)} NMEA sentences in 5 s, {fix}{note}")]


def check_fan(ctx):
    hw = ctx.hw
    info = hw.fan_info()
    overlay = "gpio-fan" in hw.config_txt()
    if info["path"]:
        detail = (f"gpio-fan overlay active, state {info['state']}/{info['max']}, CPU {info['temp_c']:.1f} C "
                  f"(turns on at 60 C)")
    else:
        detail = f"no gpio-fan cooling device (overlay line {'present' if overlay else 'missing'}), " \
                 f"CPU {info['temp_c']:.1f} C"
    try:
        hw.fan_set(info, True)
        hw.sleep(3)
        heard = ctx.ask("Is the fan spinning?")
        hw.fan_set(info, False)
    except PermissionError:
        # writing the overlay's sysfs file needs root: report the overlay state, explain the manual test
        if info["path"]:
            return [Result("fan", PASS, detail + "; toggle needs root",
                           f"manual test: sudo sh -c 'echo 1 > {info['path']}/cur_state'")]
        return [Result("fan", FAIL, detail, "add the gpio-fan overlay (pi_setup.sh) and reboot")]
    if heard:
        status = PASS if info["path"] else WARN
        hint = "" if info["path"] else "fan works on GPIO17 but the overlay is not active: pi_setup.sh + reboot"
        return [Result("fan", status, detail + "; spins when switched on", hint)]
    return [Result("fan", FAIL, detail + "; did not spin",
                   "fan + to XL4015 OUT+, - to NPN collector, base via 1k to GPIO17 (pin 11), emitter to OUT-")]


def check_button(ctx):
    print("    >> Press the shutdown button (GPIO27, pin 13) within 15 s")
    r = ctx.hw.button_wait(15)
    if r == "timeout":
        return [Result("button", SKIP, "not pressed within 15 s",
                       "if you did press: button legs to GPIO27 (pin 13) and GND (pin 34)")]
    return [Result("button", PASS, r)]


def check_reflex(ctx):
    hw = ctx.hw
    if not hw.reflex_exists():
        return [Result("reflex", SKIP, "reflex/build/sw-reflex not built yet",
                       "cd reflex && cmake -B build && cmake --build build -j3")]
    if hw.service_active("sw-reflex.service"):
        return [Result("reflex", SKIP, "sw-reflex.service is running (it owns the sensors)",
                       "sudo systemctl stop sw-reflex sw-main, then rerun --only reflex")]
    alive, out = hw.reflex_run(2)
    last = (out.strip().splitlines() or ["(no output)"])[-1][:90]
    if alive:
        return [Result("reflex", PASS, f"--sensors-only ran 2 s: {last}")]
    return [Result("reflex", FAIL, f"exited early: {last}",
                   "run it by hand to see the error; if the ToF driver fails, use the D7 Python fallback")]


# order matters: button is last because a press could power the Pi off if the inhibitor lock fails
CHECKS = [("power", check_power), ("i2c", check_i2c), ("tof", check_tof), ("sonar", check_sonar),
          ("audio", check_audio), ("mic", check_mic), ("camera", check_camera), ("gps", check_gps),
          ("fan", check_fan), ("reflex", check_reflex), ("button", check_button)]


def run_check(ctx, name, fn):
    """Run one check; turn missing libraries and unexpected errors into SKIP/FAIL lines."""
    try:
        return fn(ctx)
    except Missing as e:
        return [Result(name, SKIP, "library or command missing", str(e))]
    except KeyboardInterrupt:
        return [Result(name, SKIP, "skipped by user (Ctrl+C)")]
    except Exception as e:                       # never crash: report and go on to the next check
        return [Result(name, FAIL, f"{e.__class__.__name__}: {str(e)[:80]}",
                       "unexpected error: rerun with --only " + name)]


def print_line(r):
    print(f"{r.status}  {r.name:<12} {r.detail}")
    if r.hint and r.status != PASS:
        print(f"      hint: {r.hint}")


def summary_table(results):
    w = max(len(r.name) for r in results)
    lines = [f"{'check':<{w}}  status  detail", f"{'-' * w}  ------  {'-' * 40}"]
    lines += [f"{r.name:<{w}}  {r.status:<6}  {r.detail}" for r in results]
    counts = {s: sum(r.status == s for r in results) for s in (PASS, WARN, FAIL, SKIP)}
    lines.append(" ".join(f"{k} {v}" for k, v in counts.items()))
    return "\n".join(lines)


def write_report(path, results, args, started):
    with open(path, "w") as f:
        f.write(f"# Bring-up results {started:%Y-%m-%d %H:%M}\n\n")
        f.write(f"Command: `tools/bringup.py {' '.join(sys.argv[1:])}`" + (" (FAKE hardware)" if args.fake else "")
                + "\n\n| check | status | detail | hint |\n|---|---|---|---|\n")
        for r in results:
            f.write(f"| {r.name} | {r.status} | {r.detail.replace('|', '/')} | "
                    f"{(r.hint if r.status != PASS else '').replace('|', '/')} |\n")


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="SightWise hardware bring-up checks (step 8.0)")
    ap.add_argument("--only", default="", help="comma list: " + ",".join(n for n, _ in CHECKS))
    ap.add_argument("--fake", action="store_true", help="simulate all hardware (laptop)")
    ap.add_argument("--fake-fail", default="gps",
                    help="with --fake: checks that simulate broken hardware (default gps; 'none' for all OK)")
    ap.add_argument("--yes", action="store_true", help="answer yes to the 'did you hear/see it' questions")
    ap.add_argument("--sonar-mode", choices=("front", "floor"), default="front",
                    help="front: HC-SR04 forward ~7 deg down (D51, default); floor: 42 deg down (D47)")
    ap.add_argument("--tilt", type=float, default=None,
                    help="HC-SR04 tilt below horizontal, deg (default 7 in front mode, 42 in floor mode)")
    ap.add_argument("--height", type=float, default=1.60, help="sensor height above the floor, m (D33)")
    ap.add_argument("--out", default=None, help="report path (default docs/bringup_<date>.md; fake: $TMPDIR)")
    args = ap.parse_args(argv)
    if args.tilt is None:
        args.tilt = 7.0 if args.sonar_mode == "front" else 42.0
    return args


def main(argv=None):
    args = parse_args(argv)
    names = [n for n, _ in CHECKS]
    only = [n.strip() for n in args.only.split(",") if n.strip()]
    unknown = [n for n in only if n not in names]
    if unknown:
        print(f"unknown check(s): {', '.join(unknown)}; choose from {', '.join(names)}")
        return 2
    fail = [] if args.fake_fail == "none" else args.fake_fail.split(",")
    hw = FakeHardware(fail) if args.fake else Hardware()
    ctx = Ctx(hw, args)
    started = datetime.datetime.now()
    if args.out:
        out = args.out
    elif args.fake:
        out = os.path.join(tempfile.gettempdir(), f"bringup_fake_{started:%Y-%m-%d}.md")
    else:
        out = os.path.join(REPO, "docs", f"bringup_{started:%Y-%m-%d}.md")

    print(f"SightWise bring-up {started:%Y-%m-%d %H:%M}" + ("  [FAKE hardware]" if args.fake else ""))
    for svc in ("sw-main.service", "sw-reflex.service", "sightwise.service"):
        if hw.service_active(svc):
            print(f"WARNING: {svc} is running and owns the camera/sensors: sudo systemctl stop {svc}")

    results = []
    for name, fn in CHECKS:
        if only and name not in only:
            continue
        if name == "button":
            write_report(out, results, args, started)   # save first: a press may power the Pi off
        print(f"-- {name}")
        for r in run_check(ctx, name, fn):
            print_line(r)
            results.append(r)

    print("\n" + summary_table(results))
    write_report(out, results, args, started)
    print(f"\nreport written to {out}")
    return 1 if any(r.status == FAIL for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
