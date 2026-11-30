# SightWise — wire lengths (current design, D42)

From `cad/checks.py wiring` (2026-12-01), medium head model, bought plastic frame ~52-18-140, neck unit worn
with its top edge at the nape hairline (~78 mm below eye level). "Cut" = length + 15 %, rounded up to 5 cm.
Re-run the check after buying the frame or changing anything.

| Run | Route | Wires | Length | Cut |
|---|---|---|---|---|
| Camera FFC (primary) | camera housing → round the right lens corner to the hinge → along the right arm → behind the ear → over the neck unit → outer-wall slot → CSI | 15-pin 1 mm FFC | 420 mm | 50 cm ribbon (slack 80 mm, 60 needed for head turns) |
| Camera FFC (backup) | stock 15 cm ribbon → CSI-to-HDMI adapter ~80 mm along the right arm → HDMI cable → adapter in the neck unit (HDMI window) | | 133 mm | 15 cm (slack 17 mm) |
| ToF R | pocket → brow tunnel → left end → left arm → behind the ear → +X hole | part of the glasses cable | 366 mm | 45 cm |
| HC-SR04 | housing → stem → brow tunnel → left end → nape | part of the glasses cable | 358 mm | 45 cm |
| ToF L | pocket → tunnel → left end → nape | part of the glasses cable | 281 mm | 35 cm |
| Left speaker | pod → along the left arm → behind the ear → +X hole | 2 | 176 mm | 25 cm |
| Right speaker | pod → along the right arm → behind the ear → round the neck unit | 2 | 329 mm | 40 cm |

**Glasses cable** = 11 sensor wires (3V3, 5V, GND, SDA, SCL, XSHUT1, XSHUT2, INT1, INT2, TRIG, ECHO) joined in
the brow tunnel per wiring diagram v2 (shared 3V3/SDA/SCL Y-split; all grounds common) + the 4 speaker wires
joining on the arms = 15 wires into the 16-pin connector at the neck unit. The HC-SR04 ECHO voltage divider stays
in the neck unit. Cut the HC-SR04 header pins to ~3 mm before soldering. 26-28 AWG silicone wire, heat-shrink every
joint, label both ends.

Inside the neck unit (unchanged): mic 8 cm (keep < 10), GPS 12 cm, Pi power 10 cm (20-22 AWG), audio 12 cm,
battery chain 4 x 8 cm, charger 8 cm, fan 10 cm, shutdown button 12 cm.
