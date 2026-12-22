"""Which tracks mix with which: neighbours on the Camelot wheel at about the same tempo. No Qt in here."""

import re

TEMPO = 0.06  # BPM may differ this much (also from half or double the tempo)
NOTES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def camelot(key: str) -> tuple[int, str] | None:
    """(1-12, "A" for minor or "B" for major) of a key in Mixxx's spelling (C#m, Db, Bbm …)
    or a Camelot code (8A). None if it is neither."""
    text = (key or "").strip().replace("♯", "#").replace("♭", "b")
    if code := re.fullmatch(r"(1[0-2]|[1-9])\s*([ABab])", text):
        return int(code[1]), code[2].upper()
    name = re.fullmatch(r"([A-G])([#b]?)\s*(m|min|minor|maj|major)?", text)
    if not name:
        return None
    pitch = NOTES[name[1]] + {"#": 1, "b": -1, "": 0}[name[2]]
    minor = name[3] in ("m", "min", "minor")
    major = pitch + 3 if minor else pitch  # a minor key sits with its relative major
    return (7 * major + 7) % 12 + 1, "A" if minor else "B"  # C major is 8B, a fifth up is one more


def format_key(key: str) -> str:
    """ "8A Am": the Camelot code before the key, if it is one."""
    code = camelot(key)
    if code is None or re.fullmatch(r"\d+\s*[ABab]", key.strip()):
        return key or ""
    return f"{code[0]}{code[1]} {key.strip()}"


def key_fits(a: str, b: str) -> bool:
    """Same key, relative major/minor, or one step around the wheel (12 is next to 1)."""
    first, second = camelot(a), camelot(b)
    if first is None or second is None:
        return False
    if first[1] != second[1]:
        return first[0] == second[0]
    return (first[0] - second[0]) % 12 in (0, 1, 11)


def bpm_fits(a: float, b: float) -> bool:
    """b within ±6 % of a, of half a or of double a."""
    return bool(a and b) and any(abs(b * f / a - 1) <= TEMPO + 1e-9 for f in (1, 2, 0.5))


def fits(seed: tuple[float | None, str], other: tuple[float | None, str] | None) -> bool | None:
    """Whether two (BPM, key) mix; None if other has no BPM or no key (not guessed)."""
    bpm, key = other or (None, "")
    if not bpm or camelot(key) is None:
        return None
    return bpm_fits(seed[0], bpm) and key_fits(seed[1], key)


# Key names as Mixxx and ytcrate's analysis spell them, by Camelot code
KEY_NAMES = {camelot(k): k for k in "C Db D Eb E F F# G Ab A Bb B Cm C#m Dm Ebm Em Fm F#m Gm G#m Am Bbm Bm".split()}
NOTATIONS = {"name": "Am", "camelot": "8A (Camelot)"}  # how a key is written into files
DEFAULT_NOTATION = "name"


def key_text(key: str, notation: str = DEFAULT_NOTATION) -> str:
    """A key in the notation asked for ("Am" or "8A"); "" if it is no key."""
    code = camelot(key)
    if code is None:
        return ""
    return f"{code[0]}{code[1]}" if notation == "camelot" else KEY_NAMES[code]
