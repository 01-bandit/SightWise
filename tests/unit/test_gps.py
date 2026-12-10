"""hardware/gps.py: checksums, fix parsing, signal health, the spoken no-fix hint."""
from functools import reduce

from hardware.gps import GPSHandler, checksum_ok


def nmea(body):
    return f"${body}*{reduce(lambda a, c: a ^ ord(c), body, 0):02X}"


def handler():
    t = [1000.0]
    logs = []
    g = GPSHandler(clock=lambda: t[0], log=logs.append)
    g.connected = True
    return g, t, logs


def test_real_sentences_from_the_glasses_pass_the_checksum():
    assert checksum_ok("$GNGGA,,,,,,0,00,99.99,,,,,,*56")
    assert checksum_ok("$GPGSV,1,1,04,03,,,13,05,,,11,12,,,11,27,,,09*76")
    assert not checksum_ok("$GNGGA,,,,,,0,00,99.99,,,,,,*57")       # one bit off
    assert not checksum_ok("$GNGGA,,,,,,0,00,99.99,,,,,,")          # no checksum


def test_no_fix_status_and_hint_from_weak_satellites():
    g, t, logs = handler()
    g._parse("$GNGGA,,,,,,0,00,99.99,,,,,,*56")
    g._parse("$GPGSV,1,1,04,03,,,13,05,,,11,12,,,11,27,,,09*76")
    assert g.get_location() is None
    assert g.status() == {"fix": False, "used": 0, "view": 4, "snr_max": 13}
    assert "4 satellites" in g.no_fix_message() and "weak" in g.no_fix_message()


def test_fix_from_gga_and_status_log_on_change():
    g, t, logs = handler()
    g._maybe_log_status()
    g._parse(nmea("GNGGA,083000.00,3341.0640,N,07302.8740,E,1,07,1.2,540.0,M,,,,"))
    assert g.get_location() == (33.0 + 41.064 / 60, 73.0 + 2.874 / 60)
    g._maybe_log_status()
    assert logs[-1].startswith("[GPS] fix=1 used=7") and "GAINED" in logs[-1]
    t[0] += 16                                    # stale after 15 s
    assert g.get_location() is None


def test_damaged_coordinate_is_ignored_not_raised():
    g, t, logs = handler()
    g._parse(nmea("GNRMC,083000.00,A,33410640,N,07302.8740,E,0.1,,101226,,,A"))
    assert g.get_location() is None


def test_gsv_cycles_over_several_messages_and_constellations():
    g, t, logs = handler()
    g._parse(nmea("GPGSV,2,1,06,01,40,100,35,02,30,200,31,03,20,300,22,04,10,050,"))
    g._parse(nmea("GPGSV,2,2,06,05,60,120,40,06,05,010,"))
    g._parse(nmea("GLGSV,1,1,02,70,50,100,29,71,20,200,"))
    st = g.status()
    assert st["view"] == 8 and st["snr_max"] == 40
    assert "weak" not in g.no_fix_message()
