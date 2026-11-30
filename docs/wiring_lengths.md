# SightWise v3 — wire lengths (from CAD v1)

Basis: head circumference 57 cm (adult average; measure yours with a tape just above the
eyebrows and tell me — every number below scales with it), front pod 71 mm wide, rear
module 99 mm wide. Path along the band = half the circumference minus half of each part.
Every length includes ~15 % slack for strain relief. Cut long, trim at assembly.

| Run | From → to | Wires | Length to cut | Notes |
|---|---|---|---|---|
| Front↔rear harness | front pod left-wall exit → rear module +X wall Ø9 hole | 12 (3.3V, GND, SDA, SCL, XSHUT1, XSHUT2, INT1, INT2, 5V, GND, TRIG, ECHO) | **35 cm** | Band path ≈ 20 cm + 6 cm inside the pod + 8 cm inside the rear module. Braided sleeve, label both ends. |
| Camera ribbon | camera (front pod) → Pi CSI connector | 15-pin 1.0 mm FFC | **50 cm** (as on the shopping list) | Needs ≈ 37 cm; fold the extra flat in the rear module, never crease it. |
| Left speaker | PAM8403 L± (rear outer wall) → left ear pocket | 2 | **25 cm** | Exits the rear module's +X wall Ø5 hole. Twist the pair. |
| Right speaker | PAM8403 R± → right ear pocket | 2 | **25 cm** | Exits the −X wall Ø5 hole. Never tie L− or R− to GND. |
| Mic (I2S) | SPH0645 (outer wall, top) → Pi header | 6 | **8 cm** | Must stay under 10 cm. |
| GPS | lid pocket → Pi header | 4 | **12 cm** | Through the lid's 10 × 6 slot; leave a loop so the lid can open. |
| Pi power | XL4015 OUT → Pi USB-C | 2 | **10 cm**, thick (20–22 AWG) | Right-angle USB-C plug: the port points down into the power level. |
| Audio | Pi 3.5 mm jack → PAM8403 in | 3 | **12 cm** | Right-angle 3.5 mm plug (already on the list). |
| Battery chain | BMS P+ → fuse → INA219 → KCD1 → XL4015 IN | 22 AWG silicone | 4 × **8 cm** | All inside the rear module. |
| Charger | charger OUT → BMS P+/P− | 2 | **8 cm** | |
| Fan | XL4015 5V / transistor → fan | 2 | **10 cm** | |
| Shutdown button | GPIO27 / pin 34 → button (+X wall, low) | 2 | **12 cm** | |

## Inside the front pod: solder, don't plug
The tilting holders leave no room for straight Dupont plugs on the ToF boards: a header plus
Dupont housing sticks out 24 mm behind the board, and at 15° or 65° it would hit the back plate
or the shelf. Solder thin silicone wires (26–28 AWG) straight to the ToF and HC-SR04 pads,
heat-shrink them, and put ONE 12-pin connector (Dupont or JST-XH) just outside the pod's left
wall, so the pod still unplugs from the harness. Plugs on a moving head also work loose, so
soldered joints are more reliable here anyway.
