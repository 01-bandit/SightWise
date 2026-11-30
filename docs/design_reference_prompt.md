# Prompt for design references (paste into another LLM / image model)

I'm designing a 3D-printed clip-on sensor bar for my own prescription glasses (final-year engineering
project: a navigation aid for visually impaired people). I need design references and concept directions
that look minimal and modern, like a consumer product, not a hobby prototype. Think Apple, Nothing,
Bose Frames, Ray-Ban Meta, Snap Spectacles: calm surfaces, tight radii, few visible seams, matte finish.

## What it is
- A slim horizontal bar that sits on top of the upper rim of my thin black metal rectangular glasses
  (lenses ~48 x 36 mm, bridge ~20 mm, total front ~125 mm wide), centred over the nose bridge.
- Inside: an HC-SR04 ultrasonic sensor (PCB 45 x 20 mm, two silver Ø16 mm cylinders 12 mm deep at
  ~26 mm pitch that MUST stay exposed at the front) over the nose, and a Raspberry Pi Camera Module 3
  (25 x 24 mm board, ~8.5 mm square lens block) 28 mm to the right of the nose. Both sit on small
  internal tilting holders, so their front openings must allow ~±15° of tilt.
- Current envelope: 96 mm wide, 36 mm tall, 26 mm deep, plus 8 mm band loops at each end and a 2 mm top
  cover. The ultrasonic cylinders stick ~6 mm out of the front face.
- Attached to the glasses, separately: two tiny distance-sensor pods (~18 x 31 x 12 mm) clamped on the
  temple arms just behind the hinges, and two speaker pods (20 mm round speaker) clamped on the arms in
  front of the ears. A thin camera ribbon and a small wire bundle run back to a box worn at the neck.
- Held by two small clamps that grip the top rim from below, plus an elastic band around the head.

## Constraints the design must respect
- Printed in one go on a hobby FDM printer, in PLA, with no support material: no overhangs steeper
  than 45°, walls at least 1.2 mm, no paper-thin fins, no fully enclosed hollow shapes that need
  supports, flat back face on the print bed. A 2-3 mm edge radius is the practical minimum.
- Assembly uses M3 screws; screws should be hidden (top cover, underside) or styled on purpose.
- Colour options limited to filament (matte black, grey, white; one accent colour at most).

## What I want back
1. 4 distinct concept directions for the bar, each with a name, one paragraph on the visual idea, and
   bullet points for: overall silhouette (front and side), how the two ultrasonic "eyes" and the camera
   are framed (bezels, recesses, grille, tinted window…), how the ends finish, where the seams/cover go,
   colour and finish.
2. For each concept, how to keep it printable (the constraints above) and what to change in a
   96 x 36 x 26 mm box to get that look (fillets, chamfers, draft, recess depths, panel lines).
3. Matching small details for the arm pods so the whole set reads as one product family.
4. 5-8 real products or design references (with names) I can look at for this visual language.
5. For each concept, a ready-to-use image-generation prompt for a clean studio render (front 3/4 view,
   worn on a person, neutral background).

Keep answers concise and practical; no exaggeration of what an FDM print can do.
