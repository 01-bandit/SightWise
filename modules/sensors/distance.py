"""
SightWise Safety System - continuous VL53L0X distance monitor.

Runs in its own daemon thread, independent of the STT -> Router -> Vision
command pipeline. It never waits for the user to ask for anything.

Behaviour:
  * Reads the sensor ~10x per second.
  * If distance < 0.5 m: beep, then speak "Please stop, there is a wall in front of you."
  * After an alert, waits 5 seconds (cooldown). If the user is still < 0.5 m
    after that, the same alert repeats. If they moved away, it resets.

Usage (in main.py):
    from modules.sensors.distance import SafetyMonitor

    safety = SafetyMonitor(speak_fn=tts.speak_urgent)   # see notes below
    safety.start()
    ...
    safety.stop()   # on shutdown
"""

import math
import os
import struct
import subprocess
import tempfile
import threading
import time
import wave
from collections import deque

# ---- Settings -------------------------------------------------------------
THRESHOLD_M = 0.5          # alert below this distance
COOLDOWN_S = 5.0           # wait after an alert before repeating
POLL_INTERVAL_S = 0.1      # sensor read rate
CONFIRM_READINGS = 2       # consecutive close readings needed (filters noise)
OUT_OF_RANGE_MM = 8000     # VL53L0X returns ~8190 when nothing is in range
WARNING_TEXT = "Please stop. There is a wall in front of you."
AUDIO_DEVICE = "plughw:Headphones"   # speaker output card


class DistanceSensor:
    """Thin wrapper around the VL53L0X. Returns metres, or None if no valid reading."""

    def __init__(self):
        import board
        import busio
        import adafruit_vl53l0x

        i2c = busio.I2C(board.SCL, board.SDA)
        self._sensor = adafruit_vl53l0x.VL53L0X(i2c)

    def read_m(self):
        try:
            mm = self._sensor.range
        except Exception:
            return None
        if mm is None or mm <= 0 or mm >= OUT_OF_RANGE_MM:
            return None
        return mm / 1000.0


def _make_beep_wav(path, freq=1000, duration=0.25, repeats=3, gap=0.1, rate=22050):
    """Generate a short triple-beep WAV file (no external assets needed)."""
    frames = bytearray()
    beep = [
        int(32767 * 0.8 * math.sin(2 * math.pi * freq * i / rate))
        for i in range(int(rate * duration))
    ]
    silence = [0] * int(rate * gap)
    for _ in range(repeats):
        frames += struct.pack("<%dh" % len(beep), *beep)
        frames += struct.pack("<%dh" % len(silence), *silence)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))


class SafetyMonitor(threading.Thread):
    def __init__(self, speak_fn=None, beep_fn=None, sensor=None,
                 threshold_m=THRESHOLD_M, cooldown_s=COOLDOWN_S):
        """
        speak_fn(text): blocking call that speaks `text` through your TTS.
                        Should interrupt/duck any other speech if possible.
                        Falls back to espeak-ng if not given.
        beep_fn():      blocking call that plays the alert beep.
                        Defaults to a generated triple beep played with aplay.
        """
        super().__init__(name="SafetyMonitor", daemon=True)
        self.speak_fn = speak_fn or self._default_speak
        self.beep_fn = beep_fn or self._default_beep
        self.sensor = sensor
        self.threshold_m = threshold_m
        self.cooldown_s = cooldown_s

        self._stop_event = threading.Event()
        self._beep_path = None
        self._recent = deque(maxlen=CONFIRM_READINGS)
        self._last_alert_end = 0.0

        # Latest distance, readable by other modules (e.g. Vision: "how far is it?")
        self.latest_m = None

    # ---- public API -------------------------------------------------------
    def stop(self):
        self._stop_event.set()

    # ---- thread body ------------------------------------------------------
    def run(self):
        try:
            if self.sensor is None:
                self.sensor = DistanceSensor()
        except Exception as e:
            print(f"[Safety] FAILED to start distance sensor: {e}")
            return

        print("[Safety] Distance monitor running "
              f"(alert < {self.threshold_m} m, cooldown {self.cooldown_s}s)")

        while not self._stop_event.is_set():
            d = self.sensor.read_m()
            self.latest_m = d

            # None (out of range / read error) counts as "not close"
            self._recent.append(d is not None and d < self.threshold_m)

            too_close = (len(self._recent) == self._recent.maxlen
                         and all(self._recent))
            cooled_down = (time.monotonic() - self._last_alert_end) >= self.cooldown_s

            if too_close and cooled_down:
                self._alert(d)
                self._last_alert_end = time.monotonic()
                self._recent.clear()  # re-confirm with fresh readings next time

            self._stop_event.wait(POLL_INTERVAL_S)

    # ---- alert ------------------------------------------------------------
    def _alert(self, d):
        print(f"[Safety] OBSTACLE at {d:.2f} m - alerting")
        try:
            self.beep_fn()
            self.speak_fn(WARNING_TEXT)
        except Exception as e:
            print(f"[Safety] alert failed: {e}")

    # ---- defaults ---------------------------------------------------------
    def _default_beep(self):
        if self._beep_path is None:
            self._beep_path = os.path.join(tempfile.gettempdir(), "sightwise_beep.wav")
            _make_beep_wav(self._beep_path)
        subprocess.run(["aplay", "-q", "-D", AUDIO_DEVICE, self._beep_path], check=False)

    @staticmethod
    def _default_speak(text):
        tts = subprocess.Popen(
            ["espeak-ng", "-v", "en-us+f3", "-s", "160", "--stdout", text],
            stdout=subprocess.PIPE,
        )
        subprocess.run(["aplay", "-q", "-D", AUDIO_DEVICE], stdin=tts.stdout, check=False)
        tts.stdout.close()
        tts.wait()
