"""Tests for modules/alerts/tts.split_sentences: how free text is cut into chunks for streaming speech.

Why it matters: Piper returns audio only after a whole chunk is synthesised (~0.35 s per second of
speech on the Pi 4), so long chunks delay the first sound. Chunks must still be natural phrases.
"""
from modules.alerts.tts import MAX_CHUNK_CHARS, MIN_CHUNK_CHARS, split_sentences


def test_short_sentences_split_at_full_stops():
    assert split_sentences("Chair ahead. Person on your left.") == ["Chair ahead.", "Person on your left."]


def test_long_sentence_is_cut_at_its_comma():
    text = "The label says paracetamol five hundred milligrams, take one tablet twice a day after meals."
    assert split_sentences(text) == [
        "The label says paracetamol five hundred milligrams,",
        "take one tablet twice a day after meals.",
    ]


def test_short_sentence_with_comma_stays_whole():
    # under MAX_CHUNK_CHARS: no reason to cut, cutting would only add a pause
    assert split_sentences("Door on your right, about 3 metres.") == ["Door on your right, about 3 metres."]


def test_tiny_pieces_are_glued_to_a_neighbour():
    text = "Yes, the bus stop is about forty metres ahead on the left side of this road, near a shop."
    chunks = split_sentences(text)
    assert chunks[0].startswith("Yes, the bus stop")          # "Yes," is never spoken on its own
    assert all(len(c) >= MIN_CHUNK_CHARS for c in chunks)
    assert " ".join(chunks) == text                           # nothing lost or reordered


def test_long_sentence_without_commas_is_left_whole():
    text = "Please hold the medicine box a little closer to the camera and keep it still for a moment."
    assert len(text) > MAX_CHUNK_CHARS
    assert split_sentences(text) == [text]


def test_numbers_with_thousand_separators_are_not_cut():
    text = "The total on this receipt is 1,250 rupees and the date printed below it is the fifth of May."
    assert split_sentences(text) == [text]


def test_empty_and_whitespace():
    assert split_sentences("") == []
    assert split_sentences("   ") == []
