# Prompt for design references (paste into another LLM / image model)

I'm building smart glasses as my final-year engineering project: a navigation aid for visually impaired
people. I need design references and concept directions that look minimal and modern, like a consumer
product, not a hobby prototype. Think Apple, Nothing, Bose Frames, Ray-Ban Meta, Snap Spectacles: calm
surfaces, tight radii, few visible seams, matte finish. Please research the real dimensions of every part
below from datasheets or reliable listings, state the numbers you use, and design around them.

## Part 1: the sensor bar on the glasses
- It clips onto a cheap off-the-shelf glasses frame bought only for this (probably plastic, no lenses
  needed, typical size ~52□18-140, rim thickness unknown, ~3-8 mm). Its top rim carries the bar; the
  clamp must adjust to the unknown rim.
- The bar holds:
  - an HC-SR04 ultrasonic module (two Ø16 mm transducers on a ~45 x 20 mm PCB; header pins on the
    top edge) centred over the nose. The two transducers face forward and must stay fully exposed;
  - a Raspberry Pi Camera Module 3 (standard lens, autofocus) next to it, with a 15-pin 1.0 mm ribbon
    leaving from its bottom edge.
  Both need a small, hidden way to tilt them down by a few degrees (camera ~13°, ultrasonic ~7°,
  adjustable ±10°).
- **Sensor openings must be tight**: only as large as each sensor face plus a small clearance (round
  holes around the transducers, a small square window for the lens), not big open bays.
- Two tiny pods for VL53L0X time-of-flight boards (the purple "CJMCU / GY-530" style, about 25 x 13 mm
  with two mounting ears; sensor faces forward, turned ~11° outwards) sit at the hinges, and two speaker
  pods (20 mm round 8 Ω speakers) sit on the temple arms in front of the ears (open-ear, not in the ear).
- An elastic band behind the head helps carry the weight. A thin camera ribbon and a 16-wire bundle run
  back from the glasses to the neck unit.

## Part 2: the neck unit (worn at the back of the neck, top edge at the hairline)
- It houses: Raspberry Pi 4 (85 x 56 mm), a 2S 18650 pack (two cells side by side) with an HW-391 2S BMS,
  a 2S USB-C 8.4 V charger board, an XL4015 buck converter (plain, no display), a PAM8403 mini amplifier,
  an INA219 current sensor, a 30 x 30 x 7 mm 5 V fan, a KCD1 rocker switch, a mini blade fuse holder,
  a 12 mm push button, an SPH0645 I2S microphone and a NEO-M8N GPS with its ceramic antenna (needs to
  face the sky).
- It needs: airflow for the Pi (fan + vents), a USB-C charging opening, the switch and button reachable
  by feel, a slot for the camera ribbon, an entry for the wire bundle, and a way to hang it on a neck
  cord or strap. Smallest sensible volume, comfortable against the neck.

## Constraints for both
- Printed on a hobby FDM printer, in PLA, one attempt, no support material: no overhangs steeper than
  45°, walls at least 1.2 mm, no thin fins, a flat face on the print bed for each part, edge radii of
  2-3 mm or more. Everything must fit on a 256 x 256 mm bed.
- Assembly with M2/M2.5/M3 screws, foam tape and zip ties; screws hidden or styled on purpose.
- Filament colours only: matte black, grey, white, at most one accent.

## What I want back
1. The real dimensions you found for each part (with sources), in a table.
2. 3-4 concept directions for the whole set (bar + pods + neck unit), each with a name, one paragraph on
   the visual idea, and bullets for: silhouettes, how the sensor openings are framed, seams/covers,
   colour and finish, and how the parts read as one product family.
3. For each concept: the outer dimensions you'd aim for, the internal layout of the neck unit (what goes
   where and why), and how it stays printable under the constraints above.
4. 5-8 real products or design references (with names) for this visual language.
5. For each concept, an image-generation prompt for a clean studio render (front 3/4 view, worn by a
   person, neutral background), plus one for the neck unit on its own.

Keep it concise and practical; don't promise what an FDM print can't do.
