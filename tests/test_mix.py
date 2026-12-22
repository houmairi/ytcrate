import pytest

from ytcrate.analyse import KEYS
from ytcrate.mix import bpm_fits, camelot, fits, format_key, key_fits

WHEEL = {  # Camelot code -> the key in Mixxx's spelling
    "1A": "G#m", "2A": "Ebm", "3A": "Bbm", "4A": "Fm", "5A": "Cm", "6A": "Gm",
    "7A": "Dm", "8A": "Am", "9A": "Em", "10A": "Bm", "11A": "F#m", "12A": "C#m",
    "1B": "B", "2B": "F#", "3B": "Db", "4B": "Ab", "5B": "Eb", "6B": "Bb",
    "7B": "F", "8B": "C", "9B": "G", "10B": "D", "11B": "A", "12B": "E",
}


def test_camelot_of_every_key():
    for code, key in WHEEL.items():
        assert camelot(key) == (int(code[:-1]), code[-1]), key
        assert camelot(code) == camelot(key)
    assert {f"{n}{l}" for n, l in map(camelot, KEYS)} == set(WHEEL)  # all 24 analyse.py names


def test_sharps_and_flats_are_the_same_key():
    for a, b in (("C#m", "Dbm"), ("G#m", "Abm"), ("Db", "C#"), ("Ab", "G#"), ("F#", "Gb"), ("Ebm", "D#m")):
        assert camelot(a) == camelot(b)
    assert camelot("C♯m") == camelot("C#m") and camelot("B♭") == camelot("Bb")
    assert camelot("Cb") == camelot("B") and camelot("E#") == camelot("F")
    assert camelot("A minor") == camelot("Am") and camelot("C major") == camelot("C")
    assert camelot("") is None and camelot("o") is None and camelot("13A") is None


def test_keys_that_fit():
    assert key_fits("Am", "Am")
    assert key_fits("Am", "C") and key_fits("C", "Am")  # relative major / minor
    assert key_fits("Am", "Em") and key_fits("Am", "Dm")  # one step around the wheel
    assert not key_fits("Am", "Bm")  # two steps
    assert not key_fits("Am", "G") and not key_fits("Am", "F")  # other letter, other number
    assert not key_fits("Am", "A")  # same name, not related
    assert not key_fits("Am", "") and not key_fits("", "")


@pytest.mark.parametrize("a, b", [("12A", "1A"), ("1A", "12A"), ("12B", "1B"), ("1B", "12B")])
def test_wheel_wraps_from_12_to_1(a, b):
    assert key_fits(a, b)
    assert key_fits(WHEEL[a], WHEEL[b])  # C#m and G#m, E and B


def test_wheel_edges_do_not_reach_further():
    assert not key_fits("12A", "2A") and not key_fits("11A", "1A")
    assert not key_fits("12A", "1B") and not key_fits("1B", "12A")


def test_bpm_within_six_percent():
    assert bpm_fits(120, 120) and bpm_fits(120, 127.2) and bpm_fits(120, 112.8)
    assert not bpm_fits(120, 127.3) and not bpm_fits(120, 112.7)
    assert not bpm_fits(120, 0) and not bpm_fits(0, 120)


def test_bpm_at_half_and_double_tempo():
    assert bpm_fits(174, 87) and bpm_fits(87, 174)
    assert bpm_fits(174, 85) and bpm_fits(85, 174)  # 170 is within 6 % of 174
    assert bpm_fits(124, 63) and bpm_fits(62, 128)
    assert not bpm_fits(174, 80) and not bpm_fits(120, 180) and not bpm_fits(120, 60 * 0.9)


def test_fits_needs_bpm_and_key():
    seed = (124.0, "Am")
    assert fits(seed, (126.0, "C")) is True
    assert fits(seed, (62.0, "Em")) is True
    assert fits(seed, (140.0, "Am")) is False
    assert fits(seed, (124.0, "F#")) is False
    assert fits(seed, None) is None
    assert fits(seed, (None, "Am")) is None and fits(seed, (124.0, "")) is None


def test_format_key():
    assert format_key("Am") == "8A Am" and format_key("C#m") == "12A C#m" and format_key("Db") == "3B Db"
    assert format_key("8A") == "8A" and format_key("") == "" and format_key("?") == "?"


def test_key_text():
    from ytcrate.mix import key_text
    assert [key_text(k) for k in ("Am", "A minor", "8A", "C#m", "Db", "x", "")] == ["Am", "Am", "Am", "C#m", "Db", "", ""]
    assert [key_text(k, "camelot") for k in ("Am", "C", "F#m", "12A")] == ["8A", "8B", "11A", "12A"]
    assert all(key_text(k) == k for k in KEYS)  # the analysis' spelling stays
