# SightWise v3 — wire lengths

> **Current frame: clip-on bar (D39), numbers from `cad/checks_v3.py wiring` (2026-11-30 19:30).**
> Camera FFC 437 mm of 500 (slack 63 mm, need 60: neck unit top edge at the hairline) · HC-SR04 313 mm (cut 40 cm) ·
> ToF R 423 mm (cut 50 cm) · ToF L 327 mm (cut 40 cm) · right speaker 344 mm (cut 40 cm, runs down with the FFC and
> round the neck unit to the +X hole) · left speaker 187 mm (cut 25 cm). The FFC leaves the bar's right end, runs beside
> the head, over and behind the right ear, down to the neck unit. The v2 table below is kept for reference.

# SightWise v3 — wire lengths (CAD v2: glasses + neck unit, D26/D32)

Computed by `cad/checks_v2.py wiring` from the CAD coordinates and the medium head model
(`cad/anthro.py`), with the neck unit hanging on its cord so that its **top edge is at the nape
hairline** (about 78 mm below eye level). "Cut" = path length + 15 % slack, rounded up to 5 cm.
Re-run the check if any dimension changes; the numbers below are its output on 2026-11-30.

| Run | Path | Wires | Path length | Cut | Notes |
|---|---|---|---|---|---|
| Camera FFC | camera → inside the bar behind the cradles → right hinge → **inside** face of the right temple → leaves the temple above the ear (92 mm behind the hinge) → behind the ear → over the top of the neck unit → outer-wall slot → Pi CSI | 15-pin 1.0 mm FFC | **435 mm** | 500 (the one on the list) | Slack 65 mm. Turning the head 60° left moves the right ear ~30 mm further from the nape and a 30° nod adds ~15 mm, so 60 mm is the minimum. **The neck unit may sit at most 10 mm lower than "top edge at the hairline"**, or the ribbon goes tight. One 45° fold behind the camera; no fold inside the neck unit. |
| ToF R | pocket top → duct on top of the bar → left end → left temple → behind the left ear → neck unit +X hole | 6 of the 16 | 423 mm | **50 cm** | Shares 3.3 V, GND, SDA, SCL with ToF L (spliced in the duct). |
| ToF L | pocket top → duct → left temple → nape | 6 of the 16 | 309 mm | **40 cm** | |
| HC-SR04 | top-plate slot → duct → left temple → nape | 4 of the 16 (5 V, GND, TRIG, ECHO) | 346 mm | **40 cm** | ECHO divider stays in the neck unit (perfboard). |
| Right speaker | pod → forward along the right temple → duct → left temple → nape | 2 of the 16 | 533 mm | **65 cm** | Goes the long way so all 16 wires use ONE connector: the glasses unplug with one plug + the FFC. Twist the pair. |
| Left speaker | pod → left temple tip → nape | 2 of the 16 | 206 mm | **25 cm** | |
| Inside the neck unit (unchanged from v1) | | | | | Mic 8 cm (keep < 10), GPS 12 cm, Pi power 10 cm (20-22 AWG), audio 12 cm, battery chain 4 × 8 cm, charger 8 cm, fan 10 cm, shutdown button 12 cm. |

## Harness build (soldered, D34)
- 26-28 AWG silicone wire, soldered straight onto the ToF and HC-SR04 pads, heat-shrink on every joint.
  The shared ToF lines (3.3 V, GND, SDA, SCL) are spliced inside the duct, so the bundle on the temple
  is 12 sensor wires + 4 speaker wires = 16.
- The 16 wires run in the duct, then along the left temple (3 zip-tie points), then free behind the ear
  in braided sleeve or heat-shrink, into the neck unit's +X Ø9 hole. Two zip-tie slots beside the hole take
  the pull, then a short pigtail ends in the **16-pin (2 x 8) connector** inside the neck unit.
- Label both ends of every wire (masking tape + pen) before you close anything.

## Camera FFC rules (why the route looks like this)
- A flat ribbon can bend across its face (like a page turning) but **not** sideways in its own plane.
  That is why it rides on its edge (16 mm tall) behind the cradles and on the temple's inner face: every
  turn there is a "page turn". It must leave the temple *before* the ear bend for the same reason.
- One gentle 45° fold behind the camera turns it from "coming down out of the camera" to "running along
  the bar". Fold once, flatten with a finger, never crease it again.
- It leaves the Pi's CSI connector straight outwards through the 16.8 x 2 mm slot in the neck unit's
  outer wall (below the fan); two zip-tie holes beside the slot clamp it.
