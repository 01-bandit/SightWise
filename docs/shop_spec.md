SightWise - hardware fitting spec for the shop
Version 2, 4 Dec 2026. Diagram: docs/diagram/sightwise_wiring_v3.png (same content). Contact: Muhammad Hammad ur Rehman.

Please read sections 2 and 7 before starting. If anything here cannot be done,
call before changing it - especially the sensor angles and the two XSHUT wires.


1. WHAT GOES WHERE
------------------
On the glasses (keep it light, nothing else up there):
  - Raspberry Pi Camera Module 3
  - HC-SR04 ultrasonic sensor
  - 2 x VL53L0X distance sensors (small purple boards)

In one box worn at the back of the neck, as high as possible (or a pouch):
  - Raspberry Pi 4 + heatsink + 30 mm fan
  - 2 x 18650 cells in series + HW-391 2S BMS + 2S USB-C charger board
  - 3 A fuse, INA219 current sensor, KCD1 rocker switch, XL4015 buck converter
  - shutdown push button, SPH0645 microphone, NEO-M8N GPS (antenna facing the sky)

Audio: wired headphones plug straight into the Pi's 3.5 mm jack.
NOT needed any more: PAM8403 amplifier, speakers, USB sound card.


2. SENSOR POSITIONS AND ANGLES  (most important part)
-----------------------------------------------------
User height 1.70 m, so the sensors sit about 1.60 m above the ground.

How to measure the angles:
  "Down" means the sensor face is tilted towards the floor. Angles are measured
  from horizontal, as worn, looking straight ahead. Easy way: open the glasses and
  lay them on a flat table resting on their arms. The arms are then roughly
  horizontal. Put a phone inclinometer app (or a protractor) flat against the
  sensor's face.

  Sensor          Position                          Angle                     Tolerance
  --------------  --------------------------------  ------------------------  ---------
  HC-SR04         centred over the nose bridge      7 deg DOWN                +/- 3 deg
  Camera Module 3 next to the bridge, max 3 cm from 13 deg DOWN, not rolled   +/- 2 deg
                  the centre                        (image must be level)
  VL53L0X #1      LEFT hinge                        level (0 deg), turned     +/- 3 deg
                                                    11 deg OUTWARD (to left)
  VL53L0X #2      RIGHT hinge                       level (0 deg), turned     +/- 3 deg
                                                    11 deg OUTWARD (to right)

  If possible, mount the HC-SR04 on a bracket that can be bent or adjusted
  between 0 and 15 deg down and locked. If not, fix it at 7 deg.

Mounting rules:
  - Everything must be rigid: no wobble. A sensor that moves gives wrong readings.
  - HC-SR04: both round transducers fully exposed. Nothing within 5 cm in front of
    them, including the frame, the lens rims and the user's nose.
  - Camera: the lens must be fully exposed and must not see the frame. Do not press
    on the lens (it is autofocus). Tell us which way up the camera is mounted.
  - VL53L0X: NOTHING over the sensor window (no plastic, glass, tape or glue).
    A cover makes it measure the cover. Label them clearly: #1 LEFT, #2 RIGHT.

Why these angles (for the shop's information):
  - HC-SR04 at 7 deg down looks straight ahead at head and chest height, to catch
    walls, doors, poles and people up to about 3.5 m ahead. Its beam must NOT hit
    the floor: at 7 deg the lowest part of the beam reaches the floor about 4 m ahead,
    beyond its range. Tilted much further down it would beep at the floor.
  - Camera at 13 deg down sees the ground from about 2.4 m and still sees head
    height in front.
  - The two VL53L0X guard head height to the left and right, up to about 1.2 m.


3. WIRING - Raspberry Pi 4, PHYSICAL pin numbers (1-40)
-------------------------------------------------------
HC-SR04 ultrasonic
  VCC  -> 5V, pin 4
  GND  -> GND, pin 9
  TRIG -> GPIO23, pin 16 (direct)
  ECHO -> 1.5 kOhm resistor -> GPIO24, pin 18
          and GPIO24 -> 2.2 kOhm resistor -> GND, pin 30
  NEVER connect ECHO straight to the Pi: its 5 V output damages the GPIO.
  With the divider, pin 18 sees about 3.0 V. Put the divider in the neck box.

VL53L0X #1 (LEFT)
  VIN   -> 3.3V, pin 17 (shared)
  GND   -> GND, pin 9 (shared glasses ground)
  SCL   -> GPIO3 SCL, pin 5 (shared)
  SDA   -> GPIO2 SDA, pin 3 (shared)
  GPIO1 -> GPIO26, pin 37
  XSHUT -> GPIO21, pin 40

VL53L0X #2 (RIGHT)
  VIN   -> 3.3V, pin 17 (shared)
  GND   -> GND, pin 9 (shared glasses ground)
  SCL   -> pin 5 (shared)
  SDA   -> pin 3 (shared)
  GPIO1 -> GPIO6, pin 31
  XSHUT -> GPIO16, pin 36

  BOTH XSHUT wires are required. The two sensors come with the same address, and
  the software uses XSHUT to give them different addresses at boot. Without these
  two wires only one sensor will work. Join the shared lines (3.3V, SDA, SCL) on
  a small perfboard or a Y-splice, not by stacking jumpers on one pin.

SPH0645 I2S microphone (keep its wires under 10 cm)
  3V   -> 3.3V, pin 1
  GND  -> GND, pin 6
  BCLK -> GPIO18, pin 12
  LRCL -> GPIO19, pin 35
  DOUT -> GPIO20, pin 38
  SEL  -> GND, pin 39

NEO-M8N GPS (antenna on top of the box, facing the sky)
  VCC -> 5V, pin 2
  GND -> GND, pin 25
  TX  -> GPIO15 RXD, pin 10
  RX  -> GPIO14 TXD, pin 8

INA219 current sensor (I2C address 0x40, default: leave the address pads open)
  VCC -> 3.3V, pin 17 (shared)
  GND -> GND, pin 25 (shared with GPS)
  SDA -> pin 3 (shared)
  SCL -> pin 5 (shared)
  VIN+ / VIN- -> in series in the battery + line (see section 4)

30 mm 5 V fan (switched by the Pi)
  Fan +  -> XL4015 OUT+ (5.1 V)
  Fan -  -> collector of a small NPN transistor (2N2222 / S8050 / BC547)
  Emitter -> XL4015 OUT-
  Base   -> 1 kOhm resistor -> GPIO17, pin 11
  1N4148 diode across the fan: cathode (band) to fan +

Shutdown button (12 mm push button)
  one leg -> GPIO27, pin 13
  other leg -> GND, pin 34

Camera
  15-pin ribbon (we supply it, 30-50 cm) into the Pi's CAMERA (CSI) port, metal
  contacts facing the HDMI ports. No adapters needed. Place the neck box so the
  ribbon reaches without being pulled tight when the head turns (back of the
  neck, high up). Do not fold the ribbon sharply.

Headphones -> Pi 3.5 mm audio jack.

Glasses-to-box cable: 11 wires (3V3, 5V, GND, SDA, SCL, XSHUT1, XSHUT2, INT1,
INT2, TRIG, ECHO), 26-28 AWG silicone wire, about 45 cm, soldered, heat-shrink on
every joint, both ends labelled. A connector at the box end is welcome.
On the glasses, the HC-SR04 and both VL53L0X grounds join into the single GND
wire, which goes to pin 9. All grounds are common.


4. POWER CHAIN
--------------
  Cells: 2 x genuine, matched 18650 in series, spot-welded (no soldering on the
  cells) -> HW-391 BMS pads (B-, BM, B+).
  Charging: USB-C 2S charger board (8.4 V CC/CV) output -> BMS P+ / P-
  (never straight to the cells).
  Load: BMS P+ -> 3 A fuse -> INA219 VIN+ -> INA219 VIN- -> KCD1 switch
        -> XL4015 IN+ ; BMS P- -> XL4015 IN-
  XL4015 output: SET TO 5.1 V WITH A MULTIMETER BEFORE CONNECTING THE PI.
  XL4015 OUT -> Pi USB-C power input, using a short, thick cable (20-22 AWG).
  The fan also runs from the XL4015 output.


5. COOLING
----------
  Heatsink on the Pi 4 CPU (and on the other chips if the kit has more pieces).
  The fan blows across the heatsink. Vent holes in the box for air in and out.
  Keep the battery away from the Pi's hot side.


6. BEFORE THE FIRST POWER-ON
----------------------------
  [ ] XL4015 output measured at 5.1 V (Pi not connected yet)
  [ ] No short between 5V and GND, or between 3.3V and GND (multimeter)
  [ ] HC-SR04 ECHO divider checked: about 3.0 V at the GPIO24 side when 5 V is
      applied to the ECHO side
  [ ] Fuse in place, switch OFF when connecting the battery
  [ ] VL53L0X boards labelled #1 LEFT and #2 RIGHT


7. PLEASE SEND BACK WITH THE GLASSES
------------------------------------
  - Photos of all the wiring (Pi header close-up, the box inside, the glasses)
  - A side photo of the glasses lying on a table, plus the angle you measured
    for each sensor
  - Any change from this sheet (different pins, angles, parts)
  - Please do not reflash the SD card or change software on the Pi: we handle
    the software.
