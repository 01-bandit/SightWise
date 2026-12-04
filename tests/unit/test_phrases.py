"""Phrase catalog (step 5.1): every class has its phrases, IDs unique, texts short and present."""
from modules.perception import classes
from modules.speech import phrases


def test_every_class_has_all_side_and_band_phrases():
    for cls in classes.CLASSES:
        for side in phrases.SIDES:
            for band in phrases.BANDS:
                assert f"{cls}_{side}_{band}" in phrases.PHRASES, (cls, side, band)


def test_ids_unique_and_texts_present():
    # A dict can't hold duplicate keys, so rebuild the ID list from the parts and compare lengths.
    ids = [f"{c}_{s}_{b}" for c in classes.CLASSES for s in phrases.SIDES for b in phrases.BANDS]
    ids += list(phrases.FLOOR) + list(phrases.SYSTEM)
    assert len(ids) == len(set(ids)) == len(phrases.PHRASES)
    for pid, text in phrases.PHRASES.items():
        assert text and text.strip(), pid


def test_phrases_at_most_six_words():
    for pid, text in phrases.PHRASES.items():
        assert len(text.split()) <= 6, (pid, text)


def test_hazard_id_band_and_alias():
    assert phrases.hazard_id("chair", "ahead", 1.2) == "chair_ahead_close"
    assert phrases.hazard_id("chair", "left", 3.0) == "chair_left_near"
    assert phrases.hazard_id("chair", "right", None) == "chair_right_near"     # unknown = near
    assert phrases.hazard_id("Speed Breaker", "ahead", 5) == "speed_breaker_ahead_near"  # raw label
    assert phrases.text("chair_ahead_close") == "Chair close, ahead."


def test_required_system_and_floor_messages():
    for pid in ("sys_ready", "sys_mode_indoor", "sys_mode_outdoor", "sys_goodbye", "sys_nav_started",
                "sys_nav_stopped", "sys_sensors_unavailable", "floor_drop", "floor_obstacle"):
        assert pid in phrases.PHRASES
    assert phrases.id_for_text(phrases.text("sys_goodbye")) == "sys_goodbye"
