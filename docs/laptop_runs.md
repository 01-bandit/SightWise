# Laptop end-to-end runs (perception thread + alert sink + router), 2026-12-04

Real output, copied by a script from the run logs (`cache/runs/indoor.log`, `cache/runs/outdoor.log`,
gitignored). Lines are filtered (hazard events, alerts, commands, replies, per-10 s perception stats);
nothing is edited or added. Code: working tree on top of commit 9cea135 (uncommitted at the time of the run).

**Machine:** Fedora laptop CPU (no Pi, no reflex, no range sensors). Audio played through the laptop's
default output with `aplay` (LocalSink). Alerts and system messages played Piper clips from `data/clips/`; free-text answers in these two runs were still spoken with espeak-ng (changed to Piper afterwards, see the TTS section). Hazard score: the real `hazard_score()` in
`modules/perception/hazard.py` (the provisional stand-in was not used in these runs).

**Videos** (Wikimedia Commons, 480p transcodes, kept in `cache/videos/`, not in git; check each file
page for the exact licence and attribution before citing):
- Indoor: "Eyetracker Walk through CITEC Bielefeld.ogv" (Rüdiger Müller, 2015), 100 s, 600x480 @ 25 fps,
  head-mounted camera. https://commons.wikimedia.org/wiki/File:Eyetracker_Walk_through_CITEC_Bielefeld.ogv
- Outdoor: first 150 s of "Walking in City Centre of Tehran - Valiasr Crossroads to College Bridge.webm",
  854x480 @ ~30 fps, night pedestrian walk.
  https://commons.wikimedia.org/wiki/File:Walking_in_City_Centre_of_Tehran_-_Valiasr_Crossroads_to_College_Bridge.webm

**Camera geometry is ESTIMATED from the footage, not measured** (indoor: height 1.7 m, tilt 20 deg down;
outdoor: height 1.5 m, tilt 0). The vertical FOV of these cameras is unknown, so config's 41 deg was used.
Distances in these logs are therefore approximate; see "Observations".

Commands were typed (piped into stdin with fixed delays) using `--text-commands`; the video plays in real
time and only the newest frame is processed.

## Run 1: indoor video

```
(sleep 20; echo "what is in front of me"; sleep 12; echo "goodbye"; sleep 20; echo "what is in front of me"; \
 sleep 8; echo "take me to the library"; sleep 2; echo "scan"; sleep 12; echo "switch to outdoor"; sleep 10; \
 echo "what is in front of me"; sleep 30) | timeout -s TERM 125 ~/.venvs/sw/bin/python -u main.py \
 --source cache/videos/indoor_citec_480p.webm --height 1.7 --tilt 20 --mode indoor --no-reflex \
 --text-commands --exit-at-end > cache/runs/indoor.log 2>&1
```

```
[PERCEPTION] indoor model active
[ALERT P2] sys_sensors_unavailable: 'Range sensors unavailable.'
SightWise: SightWise is ready.
[ALERT P2] sys_ready: 'SightWise is ready.'
SightWise: Indoor mode.
[ALERT P2] sys_mode_indoor: 'Indoor mode.'
[PERCEPTION] 229 frames processed, 21 stale frames skipped, detect 16 ms avg, mode indoor
[COMMAND] what is in front of me
SightWise: Nothing detected in front.
[ALERT P2] sys_nothing_ahead: 'Nothing detected in front.'
[PERCEPTION] 480 frames processed, 21 stale frames skipped, detect 16 ms avg, mode indoor
[PERCEPTION] 723 frames processed, 26 stale frames skipped, detect 24 ms avg, mode indoor
[SYSTEM] Conversation ended. Hazard alerts and safety keep running.
SightWise: Goodbye. Alerts stay on.
[ALERT P2] sys_goodbye: 'Goodbye. Alerts stay on.'
[HAZARD] t=  33.60s person ahead 2.3 m closing +1.5 m/s score 0.67 -> person_ahead_near
[ALERT P1] person_ahead_near: 'Person ahead.'
[PERCEPTION] 932 frames processed, 70 stale frames skipped, detect 21 ms avg, mode indoor
[PERCEPTION] 1182 frames processed, 70 stale frames skipped, detect 22 ms avg, mode indoor
[COMMAND] what is in front of me
SightWise: Person on your right, about 2 metres. Person on your right, about 2.5 metres. Person on your right, about 3 metres.
[SPEAK P2] 'Person on your right, about 2 metres. Person on your right, about 2.5 metres. Person on your right, about 3 metres.'
[COMMAND] take me to the library
SightWise: Finding a route to the library.
[SPEAK P2] 'Finding a route to the library.'
[PERCEPTION] 1433 frames processed, 70 stale frames skipped, detect 22 ms avg, mode indoor
SightWise: I cannot start navigation without a GPS fix. Please try again outside.
[SPEAK P2] 'I cannot start navigation without a GPS fix. Please try again outside.'
[COMMAND] scan
SightWise: Nothing detected in front.
[ALERT P2] sys_nothing_ahead: 'Nothing detected in front.'
[PERCEPTION] 1683 frames processed, 70 stale frames skipped, detect 21 ms avg, mode indoor
[COMMAND] switch to outdoor
SightWise: Outdoor mode.
[ALERT P2] sys_mode_outdoor: 'Outdoor mode.'
[PERCEPTION] outdoor model active
[HAZARD] t=  78.72s door ahead 4.2 m closing +4.4 m/s score 0.75 -> door_ahead_near
[ALERT P1] door_ahead_near: 'Door ahead.'
[PERCEPTION] 1933 frames processed, 70 stale frames skipped, detect 28 ms avg, mode outdoor
[COMMAND] what is in front of me
SightWise: Bicycle ahead, about 2 metres.
[SPEAK P2] 'Bicycle ahead, about 2 metres.'
[HAZARD] t=  87.24s car ahead 2.0 m closing +0.0 m/s score 0.60 -> car_ahead_close
[ALERT P1] car_ahead_close: 'Car close, ahead.'
[PERCEPTION] 2183 frames processed, 70 stale frames skipped, detect 30 ms avg, mode outdoor
[PERCEPTION] 2429 frames processed, 70 stale frames skipped, detect 28 ms avg, mode outdoor
[SYSTEM] Video finished.
```

## Run 2: outdoor video

```
(sleep 30; echo "what is in front of me"; sleep 20; echo "goodbye"; sleep 30; echo "what is in front of me"; \
 sleep 20; echo "switch to indoor"; sleep 10; echo "what is in front of me"; sleep 5; echo "switch to outdoor"; \
 sleep 50) | timeout -s TERM 175 ~/.venvs/sw/bin/python -u main.py --source cache/videos/outdoor_tehran_150s.webm \
 --height 1.5 --tilt 0 --mode outdoor --no-reflex --text-commands --exit-at-end > cache/runs/outdoor.log 2>&1
```

```
[PERCEPTION] outdoor model active
[ALERT P2] sys_sensors_unavailable: 'Range sensors unavailable.'
SightWise: SightWise is ready.
[ALERT P2] sys_ready: 'SightWise is ready.'
SightWise: Outdoor mode.
[ALERT P2] sys_mode_outdoor: 'Outdoor mode.'
[HAZARD] t=   4.91s person ahead 73.3 m closing +102.0 m/s score 0.80 -> person_ahead_near
[ALERT P1] person_ahead_near: 'Person ahead.'
[SINK] interrupted: sys_mode_outdoor: 'Outdoor mode.'
[HAZARD] t=   5.14s trash_bin ahead 53.6 m closing +148.0 m/s score 0.75 -> trash_bin_ahead_near
[ALERT P1] trash_bin_ahead_near: 'Trash bin ahead.'
[HAZARD] t=   5.81s car left 77.9 m closing +64.5 m/s score 0.60 -> car_left_near
[ALERT P1] car_left_near: 'Car on your left.'
[PERCEPTION] 238 frames processed, 62 stale frames skipped, detect 24 ms avg, mode outdoor
[HAZARD] t=  14.56s person ahead 37.4 m closing +30.4 m/s score 0.74 -> person_ahead_near
[ALERT P1] person_ahead_near: 'Person ahead.'
[HAZARD] t=  18.30s motorcycle left 5.5 m closing +4.7 m/s score 0.61 -> motorcycle_left_near
[ALERT P1] motorcycle_left_near: 'Motorcycle on your left.'
[PERCEPTION] 538 frames processed, 62 stale frames skipped, detect 24 ms avg, mode outdoor
[HAZARD] t=  21.64s car left 17.7 m closing +33.9 m/s score 0.65 -> car_left_near
[ALERT P1] car_left_near: 'Car on your left.'
[COMMAND] what is in front of me
SightWise: Nothing detected in front.
[ALERT P2] sys_nothing_ahead: 'Nothing detected in front.'
[PERCEPTION] 836 frames processed, 64 stale frames skipped, detect 26 ms avg, mode outdoor
[HAZARD] t=  32.85s car left 69.7 m closing +99.0 m/s score 0.65 -> car_left_near
[ALERT P1] car_left_near: 'Car on your left.'
[PERCEPTION] 1136 frames processed, 64 stale frames skipped, detect 25 ms avg, mode outdoor
[SYSTEM] Conversation ended. Hazard alerts and safety keep running.
SightWise: Goodbye. Alerts stay on.
[ALERT P2] sys_goodbye: 'Goodbye. Alerts stay on.'
[HAZARD] t=  49.65s motorcycle left 4.0 m closing +3.9 m/s score 0.64 -> motorcycle_left_near
[ALERT P1] motorcycle_left_near: 'Motorcycle on your left.'
[PERCEPTION] 1436 frames processed, 64 stale frames skipped, detect 24 ms avg, mode outdoor
[PERCEPTION] 1736 frames processed, 64 stale frames skipped, detect 23 ms avg, mode outdoor
[HAZARD] t=  65.21s person ahead 5.8 m closing +3.7 m/s score 0.65 -> person_ahead_near
[ALERT P1] person_ahead_near: 'Person ahead.'
[PERCEPTION] 2036 frames processed, 64 stale frames skipped, detect 25 ms avg, mode outdoor
[COMMAND] what is in front of me
SightWise: Nothing detected in front.
[ALERT P2] sys_nothing_ahead: 'Nothing detected in front.'
[PERCEPTION] 2336 frames processed, 64 stale frames skipped, detect 25 ms avg, mode outdoor
[HAZARD] t=  85.01s car left 30.1 m closing +34.0 m/s score 0.65 -> car_left_near
[ALERT P1] car_left_near: 'Car on your left.'
[PERCEPTION] 2636 frames processed, 64 stale frames skipped, detect 25 ms avg, mode outdoor
[HAZARD] t=  95.99s motorcycle left 13.0 m closing +11.5 m/s score 0.62 -> motorcycle_left_near
[ALERT P1] motorcycle_left_near: 'Motorcycle on your left.'
[COMMAND] switch to indoor
SightWise: Indoor mode.
[ALERT P2] sys_mode_indoor: 'Indoor mode.'
[PERCEPTION] indoor model active
[PERCEPTION] 2936 frames processed, 64 stale frames skipped, detect 22 ms avg, mode indoor
[COMMAND] what is in front of me
SightWise: Nothing detected in front.
[ALERT P2] sys_nothing_ahead: 'Nothing detected in front.'
[PERCEPTION] 3236 frames processed, 64 stale frames skipped, detect 21 ms avg, mode indoor
[COMMAND] switch to outdoor
SightWise: Outdoor mode.
[ALERT P2] sys_mode_outdoor: 'Outdoor mode.'
[PERCEPTION] outdoor model active
[HAZARD] t= 115.99s car left 4.0 m closing +3.4 m/s score 0.61 -> car_left_near
[ALERT P1] car_left_near: 'Car on your left.'
[PERCEPTION] 3535 frames processed, 64 stale frames skipped, detect 25 ms avg, mode outdoor
[HAZARD] t= 127.35s car left 10.0 m closing +8.2 m/s score 0.60 -> car_left_near
[ALERT P1] car_left_near: 'Car on your left.'
[PERCEPTION] 3835 frames processed, 64 stale frames skipped, detect 24 ms avg, mode outdoor
[PERCEPTION] 4135 frames processed, 64 stale frames skipped, detect 25 ms avg, mode outdoor
[PERCEPTION] 4429 frames processed, 64 stale frames skipped, detect 25 ms avg, mode outdoor
[SYSTEM] Video finished.
```

## Observations

- **"goodbye" does not stop safety:** in both runs hazard alerts and the per-10 s perception stats continue
  after "Goodbye. Alerts stay on." (indoor: "person ahead" at t = 33.6 s right after goodbye; outdoor:
  9 hazard events after goodbye).
- **Navigation does not block:** "take me to the library" answered at once ("Finding a route ..."); the
  background planner then reported "no GPS fix" (no GPS on the laptop) and "scan" still worked.
- **Mode switch** swaps the perception thread's model between frames ("outdoor model active"); detection
  time 16-24 ms (indoor 416 FP16) and 23-30 ms (outdoor 512 FP32) per frame on the laptop CPU.
- **Priority:** in run 2 the first P1 hazard interrupted the P2 "Outdoor mode." announcement
  (`[SINK] interrupted`).
- **Stale frames:** 70 (indoor, 2.8 %) and 64 (outdoor, 1.4 %) frames were skipped because a newer frame
  had arrived; on the Pi (~180 ms per detection at 30 fps) most frames will be skipped by design.
- **Distance/speed limits seen in run 2:** with the guessed tilt of 0 deg, objects whose box bottom is
  near the horizon get very large and unstable distances (e.g. "person ahead 73.3 m closing +102.0 m/s"),
  and the time-to-contact term then fires alerts for far objects. The footage's horizon sits below the
  image centre (the camera points slightly up), so the geometry assumption is wrong for this clip; on the
  glasses the tilt is fixed (13 deg) and will be measured at bring-up. Clamping closing speed or ignoring
  distances beyond ~10 m in the score would also remove these.
- **Classifier errors:** the outdoor model run on the indoor video reports "bicycle", "door", "car" in a
  hall: expected for the wrong model, shown only to prove the mode swap.

## Runtime TTS timing (laptop, AMD Ryzen 7 5800H, 2026-12-04)

Piper `en_US-lessac-medium`, `length_scale` 1.1, voice loaded once (0.73 s). Answer: "Chair ahead, about 2
metres. Person on your left, about 3.5 metres." synthesised sentence by sentence, 3 runs after a warm-up:

| run | first sentence ready | total synthesis | audio length | real-time factor |
|---|---|---|---|---|
| 0 | 93 ms | 243 ms | 5.20 s | 0.047 |
| 1 | 88 ms | 232 ms | 5.05 s | 0.046 |
| 2 | 92 ms | 233 ms | 5.31 s | 0.044 |

(espeak-ng, now only the last resort: 25 ms for the whole text.) The Pi 4 will be several times slower
(not measured yet); if medium is too slow there, `en_US-lessac-low` is the fallback voice.
A muted smoke run afterwards (`--mute`, `SW_AUDIO_DEVICE=null`) confirmed the Piper path in the app:
`[TTS] Piper voice loaded ...` then `[SPEAK P2] 'Table ahead, about 2 metres.'`.


## Runs 3-4: after the far-object fix (commit c4bc76f), muted

Same videos and geometry as runs 1-2, after two fixes in `hazard.py`: distances over 10 m count as "far"
(unknown) and closing speeds are capped at 15 m/s, and info classes respect the per-(class, side) cooldown.
Audio muted (`--mute`, `SW_AUDIO_DEVICE=null`), free text through Piper. **Both runs ran at the same time on
the laptop**, so detection was slower (40-68 ms) and more frames were skipped as stale than in runs 1-2.

```
bash  # outdoor
(sleep 30; echo "what is in front of me"; sleep 20; echo goodbye; sleep 30; echo "what is in front of me"; sleep 80) \
 | SW_AUDIO_DEVICE=null timeout -s TERM 175 ~/.venvs/sw/bin/python -u main.py --source cache/videos/outdoor_tehran_150s.webm \
 --height 1.5 --tilt 0 --mode outdoor --no-reflex --text-commands --mute --exit-at-end
bash  # indoor
(sleep 20; echo "what is in front of me"; sleep 12; echo goodbye; sleep 20; echo "what is in front of me"; sleep 60) \
 | SW_AUDIO_DEVICE=null timeout -s TERM 125 ~/.venvs/sw/bin/python -u main.py --source cache/videos/indoor_citec_480p.webm \
 --height 1.7 --tilt 20 --mode indoor --no-reflex --text-commands --mute --exit-at-end
```

### Run 3: indoor (100 s)
```
SightWise: SightWise is ready.
SightWise: Indoor mode.[SINK] logged: sys_ready: 'SightWise is ready.'
[PERCEPTION] 162 frames processed, 88 stale frames skipped, detect 54 ms avg, mode indoor
[COMMAND] what is in front of me
SightWise: Nothing detected in front.
[PERCEPTION] 385 frames processed, 117 stale frames skipped, detect 40 ms avg, mode indoor
SightWise: Goodbye. Alerts stay on.
[PERCEPTION] 567 frames processed, 182 stale frames skipped, detect 68 ms avg, mode indoor
[HAZARD] t=  33.60s person ahead 2.3 m closing +1.5 m/s score 0.67 -> person_ahead_near
[PERCEPTION] 769 frames processed, 232 stale frames skipped, detect 48 ms avg, mode indoor
[COMMAND] what is in front of me
SightWise: Person on your right, about 2 metres.
[PERCEPTION] 951 frames processed, 301 stale frames skipped, detect 58 ms avg, mode indoor
[PERCEPTION] 1151 frames processed, 352 stale frames skipped, detect 47 ms avg, mode indoor
[PERCEPTION] 1364 frames processed, 390 stale frames skipped, detect 52 ms avg, mode indoor
[PERCEPTION] 1573 frames processed, 432 stale frames skipped, detect 47 ms avg, mode indoor
[HAZARD] t=  85.52s person ahead 3.0 m closing +2.1 m/s score 0.69 -> person_ahead_near
[PERCEPTION] 1769 frames processed, 487 stale frames skipped, detect 40 ms avg, mode indoor
[PERCEPTION] 1979 frames processed, 520 stale frames skipped, detect 46 ms avg, mode indoor
[SYSTEM] Video finished.
```

### Run 4: outdoor (150 s)
```
SightWise: SightWise is ready.
SightWise: Outdoor mode.
[HAZARD] t=   8.55s person ahead 5.8 m closing +4.0 m/s score 0.68 -> person_ahead_near
[PERCEPTION] 179 frames processed, 120 stale frames skipped, detect 43 ms avg, mode outdoor
[PERCEPTION] 404 frames processed, 195 stale frames skipped, detect 42 ms avg, mode outdoor
[COMMAND] what is in front of me
SightWise: Motorcycle on your right, about 5 metres.
[PERCEPTION] 629 frames processed, 270 stale frames skipped, detect 42 ms avg, mode outdoor
[PERCEPTION] 848 frames processed, 351 stale frames skipped, detect 43 ms avg, mode outdoor
SightWise: Goodbye. Alerts stay on.
[PERCEPTION] 1051 frames processed, 448 stale frames skipped, detect 55 ms avg, mode outdoor
[PERCEPTION] 1267 frames processed, 533 stale frames skipped, detect 47 ms avg, mode outdoor
[HAZARD] t=  65.28s person ahead 5.5 m closing +3.7 m/s score 0.67 -> person_ahead_near
[PERCEPTION] 1473 frames processed, 627 stale frames skipped, detect 42 ms avg, mode outdoor
[COMMAND] what is in front of me
SightWise: Nothing detected in front.
[PERCEPTION] 1701 frames processed, 700 stale frames skipped, detect 44 ms avg, mode outdoor
[PERCEPTION] 1921 frames processed, 779 stale frames skipped, detect 44 ms avg, mode outdoor
[HAZARD] t=  96.43s motorcycle left 4.9 m closing +5.7 m/s score 0.65 -> motorcycle_left_near
[PERCEPTION] 2146 frames processed, 855 stale frames skipped, detect 40 ms avg, mode outdoor
[PERCEPTION] 2446 frames processed, 855 stale frames skipped, detect 24 ms avg, mode outdoor
[HAZARD] t= 115.99s car left 4.0 m closing +3.4 m/s score 0.61 -> car_left_near
[PERCEPTION] 2746 frames processed, 855 stale frames skipped, detect 25 ms avg, mode outdoor
[PERCEPTION] 3046 frames processed, 855 stale frames skipped, detect 25 ms avg, mode outdoor
[PERCEPTION] 3346 frames processed, 855 stale frames skipped, detect 24 ms avg, mode outdoor
[PERCEPTION] 3638 frames processed, 855 stale frames skipped, detect 25 ms avg, mode outdoor
[SYSTEM] Video finished.
```

Summary: outdoor 4 hazard announcements in 150 s (1.6/min; run 2 before the fix had 14, several of them
for objects 37-78 m away), all for objects 4-6 m away; indoor 2 in 100 s (1.2/min). Every announcement after "goodbye" shows that the safety
path keeps running when the conversation ends.
