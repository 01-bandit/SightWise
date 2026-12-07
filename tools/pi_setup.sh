#!/usr/bin/env bash
# tools/pi_setup.sh - one-time software setup of the SightWise Raspberry Pi for the shop-built hardware.
#
# What it does (each step prints what it is doing; running it twice changes nothing the second time):
#   1. apt packages: build tools for the C++ sw-reflex, I2C/GPIO/serial libraries, espeak-ng, tesseract
#   2. pip packages into the project venv: the Adafruit VL53L0X driver (D7 fallback), pyzmq (IPC), Piper TTS
#   3. /boot/firmware/config.txt: I2C on, UART on, fan overlay (GPIO17), shutdown-button overlay (GPIO27).
#      A dated backup is made first. The existing I2S microphone overlay is kept. NO overclock is added.
#   4. raspi-config: I2C on, serial login console OFF, serial hardware ON (the GPS uses the UART)
#   5. user groups so bandit can use gpio, i2c, serial, audio, camera and input devices without sudo
#   6. passwordless sudo for bandit (approved by the user, 2026-12-04), checked with visudo first
#   7. install + enable sw-reflex.service and sw-main.service; the old sightwise.service stays disabled
#
# Why: on Dec 7 the hardware comes back from the shop and there is ~1.5 days before the freeze, so setup
# must be one command, not a list of manual edits. Order of the day: docs/bringup.md.
#
# Usage (on the Pi, in /home/bandit/sightwise):
#   sudo tools/pi_setup.sh --dry-run     print every step, change nothing (no sudo needed)
#   sudo tools/pi_setup.sh               do it; reboot afterwards if config.txt changed
#   sudo tools/pi_setup.sh --start       ...and also start the two services now
#   sudo tools/pi_setup.sh --no-enable   install the services but do not enable them at boot (bring-up day)
set -euo pipefail          # stop on the first error, on unset variables, and on errors inside pipes

DRY=0
START=0
ENABLE=1
for arg in "$@"; do
  case "$arg" in
    --dry-run)   DRY=1 ;;
    --start)     START=1 ;;
    --no-enable) ENABLE=0 ;;
    -h|--help)   sed -n '2,26p' "$0"; exit 0 ;;
    *) echo "unknown option: $arg (use --dry-run, --start, --no-enable)"; exit 2 ;;
  esac
done

SW_USER="${SW_USER:-bandit}"
REPO="$(cd "$(dirname "$0")/.." && pwd)"          # the folder this script lives in, one level up
VENV="$REPO/venv"
CONFIG=/boot/firmware/config.txt
SUDOERS=/etc/sudoers.d/010-bandit-nopasswd
UNIT_DIR=/etc/systemd/system
TODAY="$(date +%F)"
REBOOT_NEEDED=0

APT_PACKAGES=(cmake g++ libgpiod-dev libasound2-dev libzmq3-dev i2c-tools python3-smbus2 python3-lgpio
              espeak-ng tesseract-ocr
              pipewire-alsa)   # D52: ALSA device "pipewire" so sw-reflex/aplay reach the jack + Bluetooth output
# Same versions as requirements-pi.txt (the Pi's pip freeze, 2026-11-30)
PIP_PACKAGES=(adafruit-circuitpython-vl53l0x==3.6.19 pyzmq==26.4.0)
CONFIG_LINES=("dtparam=i2c_arm=on"                       # I2C bus 1 on pins 3/5 (ToF x2, INA219)
              "enable_uart=1"                            # UART on pins 8/10 for the GPS
              "dtoverlay=gpio-fan,gpiopin=17,temp=60000" # kernel switches the fan on GPIO17 above 60 C (D21)
              "dtoverlay=gpio-shutdown,gpio_pin=27")     # button GPIO27->GND = clean shutdown (D22)

step() { echo; echo "==> $*"; }
# run: print the command; execute it unless --dry-run
run() {
  echo "    + $*"
  if [[ $DRY -eq 0 ]]; then "$@"; fi
}

if [[ $DRY -eq 0 && $EUID -ne 0 ]]; then
  echo "Run with sudo (or use --dry-run to only print the steps)."
  exit 1
fi
[[ $DRY -eq 1 ]] && echo "DRY RUN: nothing will be changed."
if ! id "$SW_USER" >/dev/null 2>&1; then
  echo "WARNING: user $SW_USER does not exist on this machine (set SW_USER=... to change it)"
  [[ $DRY -eq 0 ]] && exit 1
fi
echo "repo: $REPO   user: $SW_USER"

# ---------------------------------------------------------------------------------------------------------
step "1/7 apt packages"
missing=()
for p in "${APT_PACKAGES[@]}"; do
  # dpkg -s exits 0 only if the package is installed: skip apt entirely when nothing is missing
  dpkg -s "$p" >/dev/null 2>&1 || missing+=("$p")
done
if [[ ${#missing[@]} -eq 0 ]]; then
  echo "    all installed"
else
  echo "    missing: ${missing[*]}"
  run apt-get update
  run apt-get install -y "${missing[@]}"
fi

# ---------------------------------------------------------------------------------------------------------
step "2/7 pip packages into $VENV"
if [[ ! -x "$VENV/bin/pip" ]]; then
  echo "    venv not found: creating it with system site packages (picamera2 etc. come from apt)"
  run sudo -u "$SW_USER" python3 -m venv --system-site-packages "$VENV"
fi
# pip as the normal user, so the venv files stay owned by bandit (not root). Already-installed = no-op.
run sudo -u "$SW_USER" "$VENV/bin/pip" install --quiet "${PIP_PACKAGES[@]}"
# Piper neural TTS for free text (OCR, scene, navigation). --no-deps: a normal install pulls a newer numpy
# that breaks scipy/ultralytics; its real dependency onnxruntime is already in the venv.
run sudo -u "$SW_USER" "$VENV/bin/pip" install --quiet --no-deps piper-tts==1.9.0 pathvalidate==3.3.1

# ---------------------------------------------------------------------------------------------------------
step "3/7 $CONFIG"
# raspi-config (step 4) also writes some of these lines; this step makes sure all four are there.
if [[ ! -f "$CONFIG" ]]; then
  echo "    $CONFIG not found - is this a Raspberry Pi? skipping"
else
  to_add=()
  for line in "${CONFIG_LINES[@]}"; do
    # -x = the whole line must match, -F = plain text (no regex), so "temp=60000" etc. match exactly
    grep -qxF "$line" "$CONFIG" || to_add+=("$line")
  done
  if [[ ${#to_add[@]} -eq 0 ]]; then
    echo "    all lines present"
  else
    backup="$CONFIG.bak-$TODAY"
    if [[ ! -f "$backup" ]]; then run cp -p "$CONFIG" "$backup"; fi
    echo "    adding: ${to_add[*]}"
    if [[ $DRY -eq 0 ]]; then
      {
        echo ""
        echo "# --- SightWise hardware (tools/pi_setup.sh, $TODAY) ---"
        echo "[all]"                       # make sure the lines apply to every Pi model, not a [cm4] section
        printf '%s\n' "${to_add[@]}"
      } >> "$CONFIG"
    fi
    REBOOT_NEEDED=1
  fi
  if grep -qiE '^dtoverlay=.*(i2s|sph0645|googlevoicehat|adau7002)' "$CONFIG"; then
    echo "    I2S mic overlay kept: $(grep -iE '^dtoverlay=.*(i2s|sph0645|googlevoicehat|adau7002)' "$CONFIG" | head -1)"
  else
    echo "    WARNING: no I2S microphone overlay found; the mic will be silent (see docs/bringup.md)"
  fi
  if grep -qE '^(arm_freq|over_voltage)' "$CONFIG"; then
    echo "    note: an overclock line is present; this script never adds or removes overclock settings"
  fi
fi

# ---------------------------------------------------------------------------------------------------------
step "4/7 raspi-config: I2C on, serial console off, serial hardware on"
if command -v raspi-config >/dev/null; then
  # raspi-config uses 0 for "on/yes" and 1 for "off/no", in both its get_* answers and do_* arguments.
  # Each setting is only changed when it differs, so a second run changes nothing.
  if [[ "$(raspi-config nonint get_i2c)" != "0" ]]; then
    run raspi-config nonint do_i2c 0           # enable I2C
    REBOOT_NEEDED=1
  else
    echo "    I2C already on"
  fi
  # newer raspi-config splits serial into console + hardware; older versions use do_serial 2 for the same
  if raspi-config nonint get_serial_hw >/dev/null 2>&1; then
    if [[ "$(raspi-config nonint get_serial_cons)" != "1" ]]; then
      run raspi-config nonint do_serial_cons 1 # disable the login console on the UART (it would garble the GPS)
      REBOOT_NEEDED=1
    else
      echo "    serial console already off"
    fi
    if [[ "$(raspi-config nonint get_serial_hw)" != "0" ]]; then
      run raspi-config nonint do_serial_hw 0   # enable the UART hardware
      REBOOT_NEEDED=1
    else
      echo "    serial hardware already on"
    fi
  else
    run raspi-config nonint do_serial 2        # 2 = console off, hardware on
    REBOOT_NEEDED=1
  fi
else
  echo "    raspi-config not found, skipping"
fi

# ---------------------------------------------------------------------------------------------------------
step "5/7 groups for $SW_USER"
for g in gpio i2c dialout audio video input; do
  if id -nG "$SW_USER" 2>/dev/null | tr ' ' '\n' | grep -qxF "$g"; then
    echo "    already in $g"
  elif getent group "$g" >/dev/null; then
    run usermod -aG "$g" "$SW_USER"            # -a = append, without it usermod would REMOVE other groups
  else
    echo "    group $g does not exist, skipping"
  fi
done

# ---------------------------------------------------------------------------------------------------------
step "6/7 passwordless sudo ($SUDOERS)"
rule="$SW_USER ALL=(ALL) NOPASSWD: ALL"
if [[ -f "$SUDOERS" ]] && grep -qxF "$rule" "$SUDOERS"; then
  echo "    already set"
else
  # A broken sudoers file can lock everyone out of sudo, so write it to a temp file, let visudo check
  # the syntax (-c check, -f file), and only then install it with the required permissions (0440).
  tmp="$(mktemp)"
  echo "$rule" > "$tmp"
  echo "    rule: $rule"
  run visudo -cf "$tmp"
  run install -m 0440 -o root -g root "$tmp" "$SUDOERS"
  rm -f "$tmp"
  run visudo -c                                # check the whole sudo configuration once more
fi

# ---------------------------------------------------------------------------------------------------------
step "7/7 systemd services"
for unit in sw-reflex.service sw-main.service; do
  if [[ -f "$UNIT_DIR/$unit" ]] && cmp -s "$REPO/systemd/$unit" "$UNIT_DIR/$unit"; then
    echo "    $unit up to date"
  else
    run install -m 0644 "$REPO/systemd/$unit" "$UNIT_DIR/$unit"
  fi
done
run systemctl daemon-reload                    # make systemd re-read the unit files
# D52: PipeWire output "sightwise_out" = jack + Bluetooth speaker. A per-user PipeWire config, so it is
# installed as bandit into ~/.config (PipeWire reads it when the desktop session starts).
PW_DIR="$(getent passwd "$SW_USER" | cut -d: -f6)/.config/pipewire/pipewire.conf.d"
PW_CONF=60-sightwise-out.conf
if [[ -f "$PW_DIR/$PW_CONF" ]] && cmp -s "$REPO/systemd/pipewire/$PW_CONF" "$PW_DIR/$PW_CONF"; then
  echo "    $PW_CONF up to date"
else
  run sudo -u "$SW_USER" mkdir -p "$PW_DIR"
  run sudo -u "$SW_USER" cp "$REPO/systemd/pipewire/$PW_CONF" "$PW_DIR/$PW_CONF"
  echo "    PipeWire config installed: active after the next login/reboot"
fi
# D52: never suspend the jack / Bluetooth outputs (an idle Bluetooth speaker cuts the first syllable).
WP_DIR="$(getent passwd "$SW_USER" | cut -d: -f6)/.config/wireplumber/wireplumber.conf.d"
WP_CONF=60-sightwise-nosuspend.conf
if [[ -f "$WP_DIR/$WP_CONF" ]] && cmp -s "$REPO/systemd/pipewire/$WP_CONF" "$WP_DIR/$WP_CONF"; then
  echo "    $WP_CONF up to date"
else
  run sudo -u "$SW_USER" mkdir -p "$WP_DIR"
  run sudo -u "$SW_USER" cp "$REPO/systemd/pipewire/$WP_CONF" "$WP_DIR/$WP_CONF"
fi
if systemctl is-enabled sightwise.service >/dev/null 2>&1; then
  run systemctl disable sightwise.service      # the old single service must not grab the camera at boot
else
  echo "    old sightwise.service is disabled (kept installed for rollback)"
fi
if [[ $ENABLE -eq 1 ]]; then
  run systemctl enable sw-reflex.service sw-main.service    # start at every boot
else
  echo "    --no-enable: services installed, not enabled"
fi
if [[ $START -eq 1 ]]; then
  run systemctl stop sightwise.service
  run systemctl restart sw-reflex.service sw-main.service
  run systemctl --no-pager status sw-reflex.service sw-main.service
else
  echo "    not started (use --start, or: sudo systemctl start sw-reflex sw-main)"
fi

echo
if [[ $REBOOT_NEEDED -eq 1 ]]; then
  echo "DONE. Reboot needed for config.txt / raspi-config / group changes: sudo reboot"
else
  echo "DONE. Nothing needs a reboot."
fi
echo "Next: venv/bin/python tools/bringup.py   (stop sw-main/sw-reflex first if they are running)"
