"""Tests for tools/bringup.py (plan step 8.0) using its fake hardware, so they run on the laptop.

Each test checks a code path that matters on Dec 7: all-pass run, every simulated failure produces a FAIL
(or SKIP) line WITH a hint, --only filtering, missing libraries become SKIP, the report file, and the small
helpers (NMEA checksum, stereo beep, throttled-bit decoding).
"""
import array
import os
import sys
import wave

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools"))
import bringup  # noqa: E402


def run(tmp_path, *argv):
    out = tmp_path / "report.md"
    code = bringup.main(["--fake", "--yes", "--out", str(out), *argv])
    return code, out.read_text()


def results_for(fail, only):
    """Run the checks in `only` against FakeHardware(fail) and return {name: Result}."""
    args = bringup.parse_args(["--fake", "--yes"])
    ctx = bringup.Ctx(bringup.FakeHardware(fail), args)
    fn = dict(bringup.CHECKS)[only]
    return {r.name: r for r in bringup.run_check(ctx, only, fn)}


def test_all_pass_when_nothing_fails(tmp_path, capsys):
    code, report = run(tmp_path, "--fake-fail", "none")
    assert code == 0
    out = capsys.readouterr().out
    assert "FAIL" not in out.split("check")[0]          # no FAIL line before the summary table
    for name in ("power", "i2c", "ina219", "tof_left", "tof_right", "tof_map", "sonar", "sonar_front",
                 "audio_left", "audio_right", "mic", "camera", "gps", "fan", "reflex", "button"):
        assert f"| {name} | PASS |" in report


def test_default_fake_shows_a_failing_check(tmp_path, capsys):
    code, report = run(tmp_path)
    assert code == 1
    out = capsys.readouterr().out
    assert "FAIL  gps" in out and "hint: GPS TX -> pin 10" in out
    assert "PASS 15 WARN 0 FAIL 1 SKIP 0" in out


@pytest.mark.parametrize("check,name,status,hint_word", [
    ("power", "power", "FAIL", "under-voltage"),
    ("i2c", "i2c", "FAIL", "only 0x29 seen"),
    ("tof", "tof_left", "FAIL", "pin 40"),
    ("sonar", "sonar", "FAIL", "GPIO24"),
    ("audio", "audio_left", "FAIL", "Headphones"),
    ("mic", "mic", "FAIL", "SEL to GND"),
    ("camera", "camera", "FAIL", "ribbon"),
    ("gps", "gps", "FAIL", "enable_uart"),
    ("fan", "fan", "PASS", "sudo sh -c"),        # overlay active but toggling needs root: PASS + manual hint
    ("reflex", "reflex", "FAIL", "D7"),
    ("button", "button", "SKIP", "GPIO27"),
])
def test_each_simulated_failure_has_a_hint(check, name, status, hint_word):
    r = results_for({check}, check)[name]
    assert r.status == status
    assert hint_word in r.hint


def test_tof_failure_skips_mapping():
    res = results_for({"tof"}, "tof")
    assert res["tof_map"].status == "SKIP"


def test_tof_swapped_left_right_detected():
    class Swapped(bringup.FakeHardware):
        def tof_read(self, side):
            other = {"left": "right", "right": "left"}[side]
            return 32 if self.covered == other else 800

    ctx = bringup.Ctx(Swapped(), bringup.parse_args(["--fake", "--yes"]))
    res = {r.name: r for r in bringup.check_tof(ctx)}
    assert res["tof_map"].status == "FAIL" and "swapped" in res["tof_map"].detail


def test_only_runs_selected_checks(tmp_path, capsys):
    code, report = run(tmp_path, "--only", "i2c,sonar", "--fake-fail", "none")
    assert code == 0
    assert "| i2c |" in report and "| sonar |" in report
    assert "| camera |" not in report and "| gps |" not in report


def test_unknown_check_name(tmp_path, capsys):
    assert bringup.main(["--fake", "--only", "lidar", "--out", str(tmp_path / "r.md")]) == 2


def test_missing_library_becomes_skip():
    class NoLibs(bringup.FakeHardware):
        def camera_test(self):
            return bringup.need("no_such_camera_lib_xyz", "sudo apt install python3-picamera2")

    ctx = bringup.Ctx(NoLibs(), bringup.parse_args(["--fake", "--yes"]))
    (r,) = bringup.run_check(ctx, "camera", bringup.check_camera)
    assert r.status == "SKIP" and "python3-picamera2" in r.hint


def test_unexpected_error_becomes_fail_not_crash():
    class Broken(bringup.FakeHardware):
        def gps_lines(self, seconds):
            raise OSError("could not open port /dev/serial0")

    ctx = bringup.Ctx(Broken(), bringup.parse_args(["--fake", "--yes"]))
    (r,) = bringup.run_check(ctx, "gps", bringup.check_gps)
    assert r.status == "FAIL" and "serial0" in r.detail


def test_low_battery_warns():
    class Low(bringup.FakeHardware):
        def ina219(self):
            return 6.5, 900.0

    ctx = bringup.Ctx(Low(), bringup.parse_args(["--fake", "--yes"]))
    res = {r.name: r for r in bringup.check_i2c(ctx)}
    assert res["ina219"].status == "WARN" and "6.8" in res["ina219"].hint


def test_sonar_front_sees_floor_warns():
    """Front mode (D51): if open space gives steady echoes at ~2.4 m, the sensor points at the floor."""
    class TiltedDown(bringup.FakeHardware):
        def sonar_ping(self):
            self._ping += 1
            return 1000 if self.covered == "wall_1m" else 2390     # floor at 1.6 m / sin 42 deg
    args = bringup.parse_args(["--fake", "--yes"])
    assert args.sonar_mode == "front" and args.tilt == 7.0
    res = {r.name: r for r in bringup.check_sonar(bringup.Ctx(TiltedDown(), args))}
    assert res["sonar"].status == "PASS"
    assert res["sonar_front"].status == "WARN" and "implies ~42 deg" in res["sonar_front"].detail


def test_sonar_wrong_angle_warns_in_floor_mode():
    args = bringup.parse_args(["--fake", "--yes", "--sonar-mode", "floor", "--tilt", "30"])   # expected 3.2 m, measured 2.39 m
    res = {r.name: r for r in bringup.check_sonar(bringup.Ctx(bringup.FakeHardware(), args))}
    assert res["sonar"].status == "PASS"
    assert res["sonar_floor"].status == "WARN" and "implies 42" in res["sonar_floor"].detail


def test_nmea_checksum():
    assert bringup.nmea_ok("$GNGGA,101500.00,,,,,0,00,99.99,,,,,,*7D")
    assert not bringup.nmea_ok("$GNGGA,101500.00,,,,,0,00,99.99,,,,,,*7C")
    assert not bringup.nmea_ok("garbage\x00\xff")


def test_gps_fix_parsed():
    class Fix(bringup.FakeHardware):
        def gps_lines(self, seconds):
            body = "GPGGA,101500.00,3341.06,N,07302.87,E,1,07,1.2,540.0,M,,M,,"
            cs = 0
            for ch in body:
                cs ^= ord(ch)
            return [f"${body}*{cs:02X}"]

    (r,) = bringup.check_gps(bringup.Ctx(Fix(), bringup.parse_args(["--fake"])))
    assert r.status == "PASS" and "fix, 7 satellites" in r.detail


def test_beep_is_in_one_channel_only(tmp_path):
    path = str(tmp_path / "l.wav")
    bringup.make_beep(path, 0)
    with wave.open(path) as w:
        assert w.getnchannels() == 2
        samples = array.array("h", w.readframes(w.getnframes()))
    assert max(abs(s) for s in samples[0::2]) > 10000      # left loud
    assert max(abs(s) for s in samples[1::2]) == 0         # right silent
