# Dec 7 bring-up: order of operations

What this is: the checklist for the day the shop-built glasses come back (plan Phase 8, steps 8.0 and
8.4). Follow it top to bottom. Every step says how you know it worked. Pinout = `docs/shop_spec.md`
section 3 (D49); the numbers in brackets below are PHYSICAL pin numbers.

Tools used: `tools/pi_setup.sh` (software setup), `tools/bringup.py` (hardware checks),
`modules/sensors/range_py.py` (Python fallback for the range sensors, D7), `systemd/*.service`.

## 0. On the laptop, before going to the Pi

```bash
./tools/deploy.sh --dry-run      # check what will be copied
./tools/deploy.sh                # push the code (export SW_PI=bandit@10.42.0.254 first)
python tools/bringup.py --fake --yes    # the script runs and shows a FAIL example (GPS)
```

## 1. Before the first power-on (shop spec section 6) - multimeter, Pi NOT connected

| Check | Expect | If not |
|---|---|---|
| XL4015 output, no load | 5.1 V | turn the XL4015 trim pot; never connect the Pi above 5.25 V |
| 5V to GND, 3.3V to GND (header pins 2/4 and 1/17 vs 6/9) | no short (no beep, > 1 kOhm) | find the short before powering anything |
| HC-SR04 ECHO divider: 5 V on the ECHO side | ~3.0 V at the GPIO24 side (pin 18) | 1.5k / 2.2k swapped or missing: 5 V would damage GPIO24 |
| Fuse in place, KCD1 switch OFF while connecting the battery | - | - |
| VL53L0X boards labelled #1 LEFT, #2 RIGHT | - | ask the shop which is which |
| Shop photos + measured angles received (spec section 7) | - | compare pins against section 3 before power-on |

First power-on on the 5 V / 3 A wall adapter (not the battery, not a laptop port).

## 2. Software setup (once)

```bash
ssh bandit@10.42.0.254
cd ~/sightwise
sudo tools/pi_setup.sh --dry-run     # read what it will do
sudo tools/pi_setup.sh --no-enable   # do it; services installed but NOT enabled yet (they would grab the sensors)
sudo reboot
```

Done when: the script ends with `DONE`, and after the reboot `ls /dev/i2c-1 /dev/serial0` shows both,
`groups` lists gpio i2c dialout audio video input, and `sudo -n true` works without a password.

## 3. Hardware checks

```bash
sudo systemctl stop sw-main sw-reflex sightwise 2>/dev/null   # nothing may own the camera/sensors
venv/bin/python tools/bringup.py           # all checks; answers y/n for the beeps and the fan
venv/bin/python tools/bringup.py --only tof,sonar   # repeat just the ones you are fixing
```

Each check prints PASS / WARN / FAIL / SKIP with a hint; results go to `docs/bringup_<date>.md`
(`./tools/deploy.sh pull docs` brings it to the laptop). The shutdown-button check runs last; the
script blocks the power key while it waits, and if it cannot, it warns you that a press will shut down.
Target before moving on: everything PASS except GPS fix (indoors "no fix" is fine) and `ina219`
(WARN 0 V is expected on the wall adapter).

Then build and check the C++ reflex (step 4.1):

```bash
cd reflex && cmake -B build && cmake --build build -j3 && cd ..
venv/bin/python tools/bringup.py --only reflex
```

**D7 decision point (evening of Dec 7):** if `sw-reflex --sensors-only` does not read both VL53L0X,
use the Python sensors: `venv/bin/python -m modules.sensors.range_py --seconds 20` must print
`floor baseline ~2400 mm` and a BEEP when you hold a hand < 50 cm from a side sensor. C++ keeps the
arbiter + audio.

## 4. Calibration on the real glasses (step 8.4)

1. **Angles** with a phone inclinometer app (or protractor), glasses lying on a flat table on their
   arms (arms = horizontal), phone flat against each sensor face:
   - camera tilt (target 13 deg down, +/- 2) and check the image is not rolled;
   - HC-SR04 tilt (target 42 deg down, +/- 3);
   - both VL53L0X level and ~11 deg outward.
2. **Camera height**: wear the glasses, stand straight, measure floor to camera lens with a tape
   (expected ~1.60 m).
3. Put the numbers in `config.py`: `CAMERA_HEIGHT_M`, `CAMERA_TILT_DEG`, and the HC-SR04 tilt /
   height constants (use the names `config.py` has after integration). Redeploy.
4. **Cross-check the HC-SR04 angle**: wearing the glasses, standing still on the classroom tile floor
   where the demo happens: `venv/bin/python tools/bringup.py --only sonar --tilt <measured> --height <measured>`.
   The `sonar_floor` line shows the measured slant vs expected (1.60 / sin 42 deg = 2.39 m) and the
   tilt it implies. A big difference means the angle on the glasses is not what the inclinometer said.
5. **Floor baseline**: the floor monitor learns it itself in the first 2 s after start (standing
   still). On the demo floor, run the reflex (or `range_py`) 3 times and note the baseline each time
   (should agree within ~50 mm). Then walk: no "drop" on flat tiles, "drop" at a real step down,
   "obstacle" for a bag on the floor ~1.8 m ahead.
6. **Camera distances**: mark 1, 2, 3 m on the floor; `modules.perception.run` distances within +/- 20 %.
7. **ToF left/right**: `bringup.py --only tof` mapping line must PASS.

## 5. Services (Dec 8, step 7.2)

```bash
sudo tools/pi_setup.sh --start       # enables sw-reflex + sw-main at boot and starts them now
systemctl status sw-reflex sw-main   # both "active (running)"
journalctl -u sw-reflex -u sw-main -f
sudo kill -9 $(pgrep -f "python main.py")   # beeps must continue; sw-main is back within 2 s
```

`sw-reflex` runs on CPU core 3 at nice -10; `sw-main` on cores 0-2 (`systemd/*.service` explains each
line). If `reflex/build/sw-reflex` does not exist, `sw-reflex.service` is skipped (not a restart loop)
and `sw-main` still starts.

**Swapping with the old single service** (`sightwise.service`, kept installed but disabled):

```bash
# old -> new
sudo systemctl disable --now sightwise.service
sudo systemctl enable --now sw-reflex.service sw-main.service
# new -> old (rollback)
sudo systemctl disable --now sw-main.service sw-reflex.service
sudo systemctl enable --now sightwise.service
```

Never run both at once: they fight over the camera and the headphones.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| I2C shows only 0x29 | XSHUT wires missing/not connected, or the XSHUT sequence did not run (no readdress to 0x30) | check GPIO21 (pin 40) LEFT and GPIO16 (pin 36) RIGHT continuity to the boards' XSHUT pads; rerun `bringup.py --only i2c` |
| I2C shows only 0x30 (no 0x29) | XSHUT has no effect: both sensors were awake when 0x30 was written, so both moved | same as above; the XSHUT line must reach each board |
| No I2C devices at all | I2C disabled, or SDA/SCL/3V3/GND broken in the glasses cable | `ls /dev/i2c-1` (else pi_setup.sh + reboot); check pins 3 (SDA), 5 (SCL), 17 (3V3), 9 (GND); `i2cdetect -y 1` |
| HC-SR04 always no echo | TRIG/ECHO swapped or open, divider wrong, no 5 V, or the floor > 4 m / out of the beam | TRIG GPIO23 (pin 16), ECHO via 1.5k to GPIO24 (pin 18), 2.2k to GND (pin 30), VCC pin 4; aim at a floor; measure ~3 V at pin 18 while pinging |
| HC-SR04 jumpy on tiles | shiny tiles reflect the ping away at 42 deg; head nods change the slant (+0.27/-0.20 m for +/-5 deg) | test on the actual demo tile; median-of-5 + 4 consecutive already ignore short spikes; if many no-echoes, steepen the tilt a few degrees (shorter range = stronger echo) and re-measure the baseline |
| No sound in the headphones | wrong ALSA device, volume 0, plug not fully in, or another process has the card | `aplay -l` lists Headphones; `alsamixer -c Headphones`; `speaker-test -D plughw:Headphones -c 2 -t sine`; stop other services |
| Mic silent (RMS ~0) | I2S overlay missing, wiring, or SEL not grounded | `arecord -l` lists sph0645; BCLK GPIO18 (pin 12), LRCL GPIO19 (pin 35), DOUT GPIO20 (pin 38), SEL to GND (pin 39), 3V pin 1; I2S overlay line still in config.txt |
| Camera not detected | ribbon reversed / not seated, or bent | `rpicam-hello --list-cameras`; contacts face the HDMI ports on the Pi end; reseat both ends, power off first |
| `get_throttled` not 0x0 | under-voltage (bit 0/16) or heat (bits 1-3/17-19) | XL4015 at 5.1 V under load, short thick USB-C lead (20-22 AWG); heatsink + fan blowing on it |
| GPS: no NMEA on serial0 | UART off, serial console on serial0, TX/RX swapped, no power | `enable_uart=1`, console off (pi_setup.sh); GPS TX -> pin 10, 5V pin 2, GND pin 25; `cat /dev/serial0` should show `$GN...` lines; module LED blinks |
| GPS: garbage characters | wrong baud or the login console is still on the UART | 9600 baud; `cat /proc/cmdline` must not contain `console=serial0` |
| Pressing the button does nothing | overlay not loaded or wiring | `dtoverlay=gpio-shutdown,gpio_pin=27` in config.txt + reboot; GPIO27 (pin 13) to GND (pin 34) |
| Fan never spins | wiring of the NPN stage, or the overlay is not active | `ls /sys/class/thermal/cooling_device*/type` shows gpio-fan; test: `sudo sh -c 'echo 1 > /sys/class/thermal/cooling_deviceN/cur_state'`; check fan -> collector, emitter -> OUT-, 1 kOhm base resistor to GPIO17 (pin 11) |
