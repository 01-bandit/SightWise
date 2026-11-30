"""Every part dimension the SightWise frame depends on, in one place (millimetres).

No calipers were available, so each number comes from a datasheet or a seller listing.
`src` says where it came from and `sure` says how much to trust it:
  "drawing"  official mechanical drawing (exact)
  "listing"  seller/product page (usually within ±0.5 mm)
  "guess"    typical value for clones of this part; the CAD gives it extra room
When a part arrives and differs, change the number here and re-run the CAD scripts:
every pocket, hole and wall is computed from this table.

Rule (user, 2026-11-30): never undersize. Where sources disagree, the LARGER value is used.
Research 2026-11-30: Camera Module 3 product brief (RP-008151-DS-1, official drawing); HC-SR04
datasheet 45 x 20 x 15 mm; VL53L0X purple boards listed as 25 x 10.7 and 25 x 13.3 mm (larger used).
"""
from dataclasses import dataclass, field

# --- printing tolerances (PLA on a typical FDM printer) ---
FIT = 0.4          # gap added around a board in a pocket (per side)
SLOT = 1.5         # extra length on mounting slots, so holes still line up if a board is off
M3_CLEAR = 3.4     # hole an M3 screw passes through freely
M3_TAP = 2.8       # hole an M3 screw cuts its own thread into (self-tapping in PLA)
M25_TAP = 2.3      # same for M2.5 (Pi mounting screws)
M2_TAP = 1.8       # same for M2 (camera mounting screws)
FOAM = 3.0         # EVA foam between the frame and the head


@dataclass
class Board:
    name: str
    w: float                 # width  (X when mounted)
    h: float                 # height (Z when mounted)
    t: float                 # PCB thickness
    top: float               # tallest part above the PCB's top face
    holes: list = field(default_factory=list)   # (x, y) hole centres from the board's lower-left corner
    hole_d: float = 0.0
    src: str = ""
    sure: str = "listing"


PI4 = Board("Raspberry Pi 4B", 85.0, 56.0, 1.4, 16.0,
            holes=[(3.5, 3.5), (61.5, 3.5), (3.5, 52.5), (61.5, 52.5)], hole_d=2.7,
            src="Raspberry Pi mechanical drawing: 58 x 49 mm hole pattern, Ø2.7, 3.5 mm from the edges", sure="drawing")
PI4_PORT_OVERHANG = 3.0     # USB/Ethernet stick out past the PCB edge

CAM3 = Board("Camera Module 3", 25.0, 23.862, 1.0, 10.5,
             # official drawing: Ø2.2 holes 2.0 mm in from the side edges (21 apart), top row 2.0 mm
             # below the top edge, rows 12.5 mm apart; 25 x 23.862 x 11.5 mm overall
             holes=[(2.0, 21.862), (23.0, 21.862), (2.0, 9.362), (23.0, 9.362)], hole_d=2.2,
             src="Camera Module 3 product brief RP-008151-DS-1 (drawing, ±0.2 mm)", sure="drawing")
CAM3_LENS_XY = (12.5, 14.0)   # lens centre from the lower-left corner; the brief's drawing puts it 9.4-10.8 mm
                              # below the top edge, so the window is sized to cover 13.0-14.5 mm from the bottom
CAM3_LENS_BLOCK = 10.8        # lens + focus housing, square (drawing: 10.8; earlier 8.5 was too small)
CAM3_FOV = (66.0, 41.0)       # standard lens, horizontal x vertical (product brief)

TOF = Board("CJVL53L0XV2 / GY-530 VL53L0X (purple)", 25.5, 13.3, 1.6, 2.0,
            src="listings: 25.0 x 10.7, 25 x 12.5, 25 x 13.3 mm (user's board has 2 mounting ears); larger used", sure="listing")
TOF_HEADER_BACK = 24.0   # straight header + Dupont housing + wire bend behind the board

HCSR04 = Board("HC-SR04", 45.5, 21.0, 1.6, 12.0,
               src="datasheet 45 x 20 x 15 mm overall; ProtoSupplies PCB 45 x 21, transducers Ø16 x 12", sure="listing")
HCSR04_CAN_D = 16.0
HCSR04_CAN_PITCH = 26.0  # centre-to-centre of the two transducers (25-27 between clones; holes cover both ends)
HCSR04_CRYSTAL = 4.0     # oscillator can between the transducers, height above the PCB front
HCSR04_BACK = 3.0        # chips on the back of the PCB

GPS = Board("GY-GPSV3-NEO-M8N", 36.0, 25.0, 1.6, 4.0, hole_d=3.0,
            src="TinyTronics: 36 x 25 mm, Ø3 holes", sure="listing")
GPS_ANT = (25.0, 25.0, 8.0)   # ceramic patch antenna incl. its own PCB (guess on height)

MIC = Board("SPH0645 breakout (Adafruit 3421)", 16.7, 12.7, 1.6, 1.0,
            src="Adafruit: 16.7 x 12.7 x 1.8 mm, bottom-ported", sure="listing")

PAM8403 = Board("PAM8403 mini (no knob)", 21.0, 18.0, 1.0, 3.4,
                src="seller listings: 21 x 18 x 3.4 mm", sure="listing")
XL4015 = Board("XL4015 5A buck (plain)", 54.0, 23.0, 1.6, 15.0,
               src="Banggood/XL4015E1 sheet: 54 x 23 x 15 mm, two Ø3 holes", sure="listing")
INA219 = Board("INA219 CJMCU-219", 26.0, 23.0, 1.6, 10.0,
               src="clone boards 25-26 x 22-23 mm; terminal block ~10 mm tall", sure="guess")
BMS = Board("HW-391 2S BMS (balanced)", 48.0, 20.0, 3.4, 0.0,
            src="listing: 48 x 20 x 3.4 mm balanced version", sure="listing")
CHARGER = Board("2S Type-C 8.4V 2A charger", 28.0, 18.0, 1.6, 4.5,
                src="robu.in R175189: 25 x 18 x 6 mm; other listings 28 x 16.5 (larger of each used)", sure="listing")
CHARGER_USBC = (9.5, 3.6)    # USB-C receptacle face; plug overmould needs ~13 x 7

PACK = (70.0, 39.0, 20.0)    # 2x 18650 side by side + nickel strip + shrink wrap (L x W x T)

FAN = (30.0, 30.0, 7.0)
FAN_HOLES = 24.0             # hole pitch, square pattern
FAN_HOLE_D = 3.0

SPEAKER = (20.0, 4.5)        # diameter x thickness (20 mm 8 Ω 1 W: 3.6-5 mm depending on maker)

KCD1_CUT = (19.8, 13.0)      # panel cut-out for a 2-3 mm wall (Würth WS-RSTV / KCD1 data)
KCD1_DEPTH = 19.0            # body behind the panel
BUTTON_CUT = 12.2            # 12 mm panel push button
BUTTON_DEPTH = 22.0

STRAP_W = 30.0               # headlamp elastic band (25-30 mm); slots fit up to 30
HEAD_CIRC = 570.0            # adult male average 57 cm; replace with the user's tape measurement
HEAD_LEN, HEAD_BREADTH = 186.0, 158.0   # front-back and left-right head size (mean adult male)


def head_front_radius() -> float:
    """Radius of the head's curve at the forehead / back of the head.

    The head seen from above is close to an ellipse with half-axes a (front-back) and
    b (left-right). At the end of the long axis the curvature radius is b² / a.
    """
    a, b = HEAD_LEN / 2, HEAD_BREADTH / 2
    return b * b / a


if __name__ == "__main__":
    for obj in (PI4, CAM3, TOF, HCSR04, GPS, MIC, PAM8403, XL4015, INA219, BMS, CHARGER):
        print(f"{obj.name:34s} {obj.w:5.1f} x {obj.h:5.1f} x {obj.t + obj.top:5.1f}  [{obj.sure}]  {obj.src}")
    print(f"head curve radius at forehead ≈ {head_front_radius():.1f} mm")
