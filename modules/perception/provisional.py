"""TEMPORARY stand-in for hazard_score() (modules/perception/hazard.py).

hazard_score() is deliberately left as TODO(human): Hammad writes that formula himself. Until he does,
the app still has to run end to end (laptop video runs, integration tests), so the perception thread
uses provisional_hazard_score() below instead. The switch is automatic and happens in one place:
modules/perception/engine.py -> pick_score_fn(). As soon as hazard_score() returns a number instead of
raising NotImplementedError, the real formula is used and this file is no longer called.

Delete this file once hazard_score() is written.
"""


def _clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def provisional_hazard_score(weight, distance_m, closing_mps, side):
    """Temporary stand-in until hazard_score() in hazard.py is written. Returns 0..1.

    closeness   1 at <= 0.5 m, falling linearly to 0 at 4 m: (4.0 - d) / 3.5.
                Unknown distance (None, e.g. far away / above the horizon) gives a small 0.2.
    centrality  1.0 straight ahead, 0.7 on the sides (we walk into what is ahead).
    speed       normal walking closes at about 1.4 m/s; anything faster (a car or a person coming at
                us) raises the score by up to 50 %: 1 + min(max(closing - 1.4, 0) / 3, 0.5).
    score       weight * closeness * centrality * speed, clamped to 0..1.
    """
    closeness = 0.2 if distance_m is None else _clamp((4.0 - distance_m) / 3.5)
    centrality = 1.0 if side == "ahead" else 0.7
    speed_factor = 1.0 + min(max(closing_mps - 1.4, 0.0) / 3.0, 0.5)
    return _clamp(weight * closeness * centrality * speed_factor)
