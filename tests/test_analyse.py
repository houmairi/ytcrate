import json
import subprocess
import sys
import wave

import numpy as np
import pytest

from ytcrate import analyse

pytestmark = pytest.mark.filterwarnings("error")


def song(bpm: float, chord: list[int], seconds=40) -> np.ndarray:
    """A chord (MIDI notes) with a click on every beat, as Mixxx would see it."""
    t = np.arange(seconds * analyse.RATE) / analyse.RATE
    tone = sum(np.sin(2 * np.pi * 440 * 2 ** ((n - 69) / 12) * t) for n in chord) / 20
    since = t % (60 / bpm)
    return (tone + 0.5 * np.exp(-since * 60) * np.sin(2 * np.pi * 1000 * since)).astype(np.float32)


def save(path, samples):
    with wave.open(str(path), "wb") as file:
        file.setparams((1, 2, analyse.RATE, 0, "NONE", ""))
        file.writeframes((samples * 32767).astype("<i2").tobytes())
    return path


@pytest.mark.parametrize("bpm, chord, key", [
    (124, [57, 60, 64, 69], "Am"), (87.5, [60, 64, 67, 72], "C"), (140, [54, 57, 61, 66], "F#m"),
])
def test_bpm_and_key(bpm, chord, key):
    samples = song(bpm, chord)
    assert analyse.find_bpm(samples) == pytest.approx(bpm, abs=0.2)
    assert analyse.find_key(samples) == key


def test_silence_and_short_audio():
    assert analyse.find_bpm(np.zeros(20 * analyse.RATE, np.float32)) is None
    assert analyse.find_bpm(song(120, [60], seconds=3)) is None
    samples = song(124, [57, 60, 64, 69])
    samples[: 5 * analyse.RATE] = 0  # a silent intro
    assert analyse.find_bpm(samples) == pytest.approx(124, abs=0.2)


def test_command(tmp_path):
    file = save(tmp_path / "a.wav", song(124, [57, 60, 64, 69]))
    cat = [sys.executable, "-c", "import shutil, sys; shutil.copyfileobj(open(sys.argv[1], 'rb'), sys.stdout.buffer)"]
    for source in ([str(file)], [*cat, str(file)]):
        out = subprocess.check_output([sys.executable, "-m", "ytcrate.analyse", *source])
        assert json.loads(out) == {"bpm": pytest.approx(124, abs=0.2), "key": "Am"}
    failed = subprocess.run(
        [sys.executable, "-m", "ytcrate.analyse", sys.executable, "-c", "raise SystemExit('ERROR: gone')"],
        capture_output=True, text=True,
    )
    assert failed.returncode == 1 and not failed.stdout and "ERROR: gone" in failed.stderr
