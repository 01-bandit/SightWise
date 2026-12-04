"""Tests for the pure logic of the Python fallback range layer (modules/sensors/range_py.py, decision D7).

No hardware: SideGuard and FloorMonitor are fed made-up readings with made-up timestamps, so each rule
(baseline, drop, obstacle, no echo, head-nod spike, ToF confirmation + cooldown) is checked exactly.
"""
from modules.sensors.range_py import (FakeRangeSensors, FloorMonitor, SideGuard, median,
                                      SONAR_PERIOD_S)

DT = SONAR_PERIOD_S          # one ping every 60 ms, like the real HC-SR04 loop


def feed(mon, values, t0=0.0, dt=DT):
    """Feed a list of readings starting at t0; return (events, next time)."""
    events, t = [], t0
    for v in values:
        ev = mon.update(v, t)
        if ev:
            events.append(ev)
        t += dt
    return events, t


def calibrated(baseline=2400):
    """A FloorMonitor that has finished its 2 s calibration on a flat floor, plus the current time."""
    mon = FloorMonitor()
    events, t = feed(mon, [baseline] * 40)           # 40 x 60 ms = 2.4 s > 2 s
    assert ("calibrated", baseline) in events
    events, t = feed(mon, [baseline] * 5, t)         # fill the median-of-5 window
    assert events == []
    return mon, t


# ----------------------------------------------------------------------------------------------- median
def test_median_odd_even_empty():
    assert median([3, 1, 2]) == 2
    assert median([1, 2, 3, 4]) == 2.5
    assert median([]) is None


# --------------------------------------------------------------------------------------------- baseline
def test_baseline_is_median_of_first_2_s():
    mon = FloorMonitor()
    readings = [2390, 2400, 2410, 9999, 2405] * 8     # 9999 is outside 4 m -> treated as no echo
    events, _ = feed(mon, readings)
    assert events[0][0] == "calibrated"
    assert 2395 <= mon.baseline <= 2410
    assert mon.state == "ok"


def test_baseline_unknown_with_too_few_echoes():
    mon = FloorMonitor()
    readings = [2400, None, None] * 14                # only 1/3 valid during calibration
    events, _ = feed(mon, readings)
    assert ("unknown", 0) in events
    assert mon.baseline is None
    assert mon.state == "unknown"


def test_recalibrate_finds_new_floor():
    mon, t = calibrated(2400)
    mon.recalibrate()
    events, _ = feed(mon, [2200] * 40, t)
    assert ("calibrated", 2200) in events


# ------------------------------------------------------------------------------------ drop and obstacle
def test_drop_after_4_consecutive():
    mon, t = calibrated(2400)
    # floor 300 mm farther; the median of 5 needs 3 far readings before it moves, then 4 confirmations
    events, _ = feed(mon, [2700] * 10, t)
    assert events and events[0][0] == "drop"
    assert events[0][1] == 300
    assert len(events) == 1                           # cooldown: only one alert in 0.6 s


def test_drop_needs_more_than_200_mm():
    mon, t = calibrated(2400)
    events, _ = feed(mon, [2590] * 20, t)             # +190 mm: inside the dead band
    assert events == []


def test_obstacle_after_4_consecutive():
    mon, t = calibrated(2400)
    events, _ = feed(mon, [2150] * 10, t)             # -250 mm
    assert events == [("obstacle", -250)]


def test_three_readings_are_not_enough():
    mon, t = calibrated(2400)
    # 3 far readings move the median for only 1 filtered step -> far below 4 consecutive
    events, _ = feed(mon, [2700, 2700, 2700, 2400, 2400, 2400, 2400], t)
    assert events == []


def test_floor_cooldown_4_s():
    mon, t = calibrated(2400)
    events, t = feed(mon, [2700] * 30, t)             # 1.8 s of a drop -> one alert
    assert len(events) == 1
    events, t = feed(mon, [2700] * 50, t)             # 3 s more -> past 4 s, a second alert
    assert len(events) == 1 and events[0][0] == "drop"


# ------------------------------------------------------------------------------------------- no echo
def test_no_echo_is_unknown_never_drop():
    mon, t = calibrated(2400)
    events, t = feed(mon, [None] * 40, t)
    assert events == [("unknown", 0)]
    assert mon.state == "unknown"
    assert all(e[0] != "drop" for e in events)
    events, _ = feed(mon, [2400] * 10, t)             # echo comes back
    assert events == [("ok", 0)]


def test_mixed_no_echo_never_drop():
    mon, t = calibrated(2400)
    events, _ = feed(mon, [None, 2400, None, None, 2410] * 20, t)
    assert all(e[0] != "drop" for e in events)


# ------------------------------------------------------------------------------------- head-nod spike
def test_two_reading_head_nod_spike_ignored():
    mon, t = calibrated(2400)
    events, _ = feed(mon, [2400, 2900, 2900, 2400, 2400, 2400, 2400, 2400], t)
    assert events == []
    events, _ = feed(mon, [2400, 1900, 1900, 2400, 2400, 2400], t + 1)   # nod the other way
    assert events == []


# ---------------------------------------------------------------------------------------- side guard
def test_tof_needs_2_consecutive_filtered():
    g = SideGuard("left")
    assert g.update(None, 0.00) is None
    assert g.update(None, 0.03) is None
    assert g.update(300, 0.06) is None                # one close reading: median of 3 still far
    assert g.update(None, 0.09) is None               # back to far -> nothing
    assert g.update(None, 0.12) is None               # window [far, far, far]
    assert g.update(300, 0.15) is None                # [far, far, 300]: median far
    assert g.update(300, 0.18) is None                # [far, 300, 300]: median 300 -> 1st close
    assert g.update(300, 0.21) == ("left", 300)       # 2nd consecutive close -> beep


def test_tof_cooldown_5_s_per_sensor():
    left, right = SideGuard("left"), SideGuard("right")
    beeps = []
    t = 0.0
    while t < 12.0:                                   # 12 s of an obstacle on both sides
        for g in (left, right):
            ev = g.update(400, t)
            if ev:
                beeps.append((ev[0], round(t, 2)))
        t += 0.035
    lefts = [b for b in beeps if b[0] == "left"]
    rights = [b for b in beeps if b[0] == "right"]
    assert len(lefts) == 3 and len(rights) == 3       # at ~0.07 s, ~5.07 s, ~10.07 s
    assert lefts[1][1] - lefts[0][1] >= 5.0


def test_tof_out_of_range_counts_as_far():
    g = SideGuard("right")
    events = [g.update(8190, i * 0.035) for i in range(20)]   # VL53L0X "nothing in range"
    assert all(e is None for e in events)
    assert g.filtered is None


def test_tof_500_mm_is_not_close():
    g = SideGuard("left")
    assert all(g.update(500, i * 0.035) is None for i in range(10))


# ------------------------------------------------------------------------------------- fake timeline
def test_fake_timeline_events_in_order():
    """Floor mode (D47) timeline."""
    beeps, floors = [], []
    fake = FakeRangeSensors(on_beep=lambda s, mm: beeps.append(s), on_floor=lambda st, d: floors.append(st),
                            sonar_mode="floor")
    fake.run_offline()
    assert beeps == ["left", "right"]
    assert floors == ["drop", "obstacle", "unknown", "ok"]
    assert fake.latest()["floor"][0] == 2400


# ------------------------------------------------------------------------------------- front guard (D51)
def test_front_mode_is_default_and_beeps_once_per_obstacle():
    beeps, floors = [], []
    fake = FakeRangeSensors(on_beep=lambda s, mm: beeps.append((s, mm)), on_floor=lambda st, d: floors.append(st))
    assert fake.sonar_mode == "front"
    fake.run_offline()
    assert [s for s, _ in beeps] == ["left", "front", "right"]   # 2.5 m wall and the 1-ping glitch: silent
    front_mm = [mm for s, mm in beeps if s == "front"][0]
    assert 800 <= front_mm < 1500
    assert floors == []                                         # no floor events in front mode


def test_front_guard_ignores_out_of_range_and_repeats_after_3_s():
    from modules.sensors.range_py import make_front_guard
    g = make_front_guard()
    assert all(g.update(mm, i * 0.066) is None for i, mm in enumerate([None, 4500, 3900, 2000] * 10))
    events = [g.update(1200, 10 + i * 0.066) for i in range(61)]    # someone 1.2 m ahead for 4 s
    times = [10 + i * 0.066 for i, e in enumerate(events) if e]
    assert len(times) == 2 and times[1] - times[0] >= 3.0
