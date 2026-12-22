"""BPM and key of a track, computed the way Mixxx 2.5 does it. No Qt in here.

`python3 -m ytcrate.analyse FILE` or `… analyse COMMAND ARGS` (`ytcrate --analyse …` in the app) (a command that writes the audio
to its output, e.g. yt-dlp) prints {"bpm": …, "key": …}. The window runs it as a process of its
own, so only this module needs numpy.

A port of what Mixxx runs with its default settings, so that a track shows the same values
before its download as in Mixxx afterwards:
- qm-dsp (DetectionFunction, TempoTrackV2, GetKeyMode, Chromagram, ConstantQ),
  (c) 2005-2009 Centre for Digital Music, Queen Mary, University of London
- beatutils.cpp, keyutils.cpp, (c) the Mixxx development team
Both are GPL v2 or later, and so is this file.
"""

import json
import os
import subprocess
import sys

import numpy as np

from .system import no_window, utf8_output

RATE = 48000  # YouTube's Opus audio; Mixxx analyses at the rate of the file
KEYS = "C Db D Eb E F F# G Ab A Bb B Cm C#m Dm Ebm Em Fm F#m Gm G#m Am Bbm Bm".split()


def decode(source: list[str]) -> np.ndarray:
    """Mono samples of a file, or of what a command writes to its output."""
    fetch = None if len(source) == 1 else subprocess.Popen(source, stdout=subprocess.PIPE, **no_window())
    name = "pipe:0" if fetch else os.path.abspath(source[0])
    result = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", name, "-vn", "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"],
        stdin=fetch.stdout if fetch else subprocess.DEVNULL, stdout=subprocess.PIPE, **no_window(),
    )
    if fetch:
        fetch.stdout.close()
    if (fetch and fetch.wait()) or result.returncode or not result.stdout:
        sys.exit(1)  # the reason is on stderr already
    return np.frombuffer(result.stdout, np.float32)


def _frames(x: np.ndarray, window: int, hop: int) -> np.ndarray:
    """Overlapping windows; the first one is centred on the first sample, silence fills the last."""
    length = window // 2 + len(x)
    full = max(0, (length - window) // hop + 1)
    tail = max(window - (length - full * hop), window // 2 - 1)
    padded = np.concatenate([np.zeros(window // 2, x.dtype), x, np.zeros(tail, x.dtype)])
    return np.lib.stride_tricks.sliding_window_view(padded, window)[::hop]


# --- Tempo ---------------------------------------------------------------------------------

LAGS = 128  # beat periods looked at, in onset steps
ACF = 512  # onset steps per tempo estimate (6 s) ...
ACF_HOP = 128  # ... and between two of them
EPS = 8e-7


def _onsets(x: np.ndarray, rate: int, step: int) -> np.ndarray:
    """How much the spectrum differs from its prediction, per step (complex spectral difference)."""
    window = 1 << int(rate / 50).bit_length()
    hann = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(window) / window)).astype(np.float32)
    frames = _frames(x, window, step)
    result = []
    for start in range(0, len(frames), 2048):  # in blocks: less memory
        first = max(0, start - 2)
        spectrum = np.fft.rfft(frames[first : start + 2048] * hann)
        size = np.abs(spectrum)
        sound = size > 1e-15  # digital silence has no phase
        phase = np.where(sound, spectrum / np.where(sound, size, 1), 1)
        if start == 0:  # nothing before the first frame
            size = np.pad(size, ((2, 0), (0, 0)))
            phase = np.pad(phase, ((2, 0), (0, 0)), constant_values=1)
        turned = size[2:] * phase[2:] * np.conj(phase[1:-1]) ** 2 * phase[:-2]
        result.append(np.abs(size[1:-1] - turned).sum(axis=1, dtype=float))
    onsets = np.concatenate(result)
    return np.trim_zeros(onsets, "b")[2:]


def _above_mean(rows: np.ndarray) -> np.ndarray:
    """Each value minus the mean around it, not below 0."""
    n = rows.shape[1]
    total = np.pad(np.cumsum(rows, axis=1), ((0, 0), (1, 0)))
    low, high = np.maximum(np.arange(n) - 8, 0), np.minimum(np.arange(n) + 8, n)
    return np.maximum(rows - (total[:, high] - total[:, low]) / (high - low), 0)


def _beat_periods(onsets: np.ndarray) -> np.ndarray:
    """The most likely path of beat periods (in steps), one per ACF_HOP steps."""
    lag = np.arange(LAGS)
    peak = (60 * 44100 // 512) / 120
    weight = lag / peak**2 * np.exp(-(lag**2) / (2 * peak**2))
    comb = np.zeros((LAGS, ACF))
    for period in range(2, LAGS):
        for a in range(1, 5):
            comb[period - 1, a * period - a : a * period + a - 1] += weight[period - 1] / (2 * a - 1)

    starts = np.arange(0, len(onsets) - ACF, ACF_HOP)
    rows = _above_mean(np.lib.stride_tricks.sliding_window_view(onsets, ACF)[starts])
    acf = np.fft.irfft(np.abs(np.fft.rfft(rows, 2 * ACF)) ** 2)[:, :ACF] / (ACF - np.arange(ACF))
    likely = _above_mean(acf @ comb.T) + EPS
    likely /= likely.sum(axis=1, keepdims=True) + EPS

    change = np.exp(-((lag[:, None] - lag) ** 2) / (2 * 8.0**2))
    allowed = (lag >= 20) & (lag < LAGS - 20)
    change *= allowed[:, None] & allowed
    score = weight * likely[0]
    score /= score.sum() + EPS
    back = []
    for row in likely[1:]:
        options = score * change
        back.append(options.argmax(axis=1))
        score = options.max(axis=1) * row
        score /= score.sum() + EPS
    path = [int(score.argmax())]
    for best in reversed(back):
        path.append(int(best[path[-1]]))
    return np.array(path[::-1])


def _beats(onsets: np.ndarray, periods: np.ndarray) -> np.ndarray:
    """Beat positions in steps: strong onsets about one beat period apart."""
    n = len(onsets)
    period = periods[np.minimum(np.arange(n) // ACF_HOP, len(periods) - 1)].tolist()
    pad = 2 * LAGS
    score, back = np.zeros(pad + n), [0] * n
    weights = {}
    for p in set(period):
        lags = 2 * p - np.arange(2 * p - int(p / 2 + 0.5) + 1)
        weights[p] = np.exp(-0.5 * (4 * np.log(lags / p)) ** 2)
    local = (0.1 * onsets).tolist()
    for i, p in enumerate(period):
        start = i - 2 * p
        options = weights[p] * score[pad + start : pad + start + len(weights[p])]
        best = int(options.argmax())
        score[pad + i] = 0.9 * options[best] + local[i]
        back[i] = start + best
    last = n - period[-1]
    beats = [last + int(score[pad + last :].argmax())]
    while back[beats[-1]] > 0:
        beats.append(back[beats[-1]])
    return np.array(beats[::-1], float)


PHASE_ERROR = 0.025  # seconds a beat may be off a steady grid
MIN_BEATS = 16


def _steady_regions(beats: list[float]) -> list[tuple[float, float]]:
    """(first beat, beat length) of each stretch of steady tempo, ended by (last beat, 0)."""
    regions, left, right = [], 0, len(beats) - 1
    while left < len(beats) - 1:
        length = (beats[right] - beats[left]) / (right - left)
        beat, drift, outliers = beats[left], 0.0, 0
        for i in range(left + 1, right + 1):
            beat += length
            error = beat - beats[i]
            drift += error
            if abs(error) > PHASE_ERROR:
                outliers += 1
                if outliers > 1 or i == left + 1:
                    break
            if abs(drift) > 4 * PHASE_ERROR:
                break
        else:
            border = 0.0
            if right > left + 2:
                ends = beats[left + 1] - beats[left] + beats[right] - beats[right - 1]
                border = abs(ends - 2 * length)
            if border < PHASE_ERROR / 2:
                regions.append((beats[left], length))
                left, right = right, len(beats) - 1
                continue
        right -= 1
    return [*regions, (beats[-1], 0.0)]


def _steady_bpm(regions: list[tuple[float, float]]) -> float:
    """The tempo of the longest steady stretch, extended over others on the same grid."""
    starts = [start for start, _ in regions]
    spans = [b - a for a, b in zip(starts, starts[1:])]
    middle = max(range(len(spans)), key=spans.__getitem__)
    first, span, length = middle, spans[middle], regions[middle][1]
    count = int(span / length + 0.5)

    def extend(i: int, new_span: float) -> bool:
        nonlocal span, length, count
        other = regions[i][1]
        other_count = int(spans[i] / other + 0.5)
        if other_count < MIN_BEATS or abs(length - other) >= PHASE_ERROR / other_count:
            return False
        error, other_error = PHASE_ERROR / count, PHASE_ERROR / other_count
        most = int(new_span / max(length - error, other - other_error) + 0.5)
        fewest = int(new_span / min(length + error, other + other_error) + 0.5)
        if most != fewest or abs(new_span / most - length) >= error:
            return False
        span, length, count = new_span, new_span / most, most
        return True

    for i in range(middle):
        if extend(i, starts[middle + 1] - starts[i]):
            first = i
            break
    for i in range(len(spans) - 1, middle, -1):
        if extend(i, starts[i + 1] - starts[first]):
            break

    # Music made on a computer has a round tempo: take one if it is within the error
    bpm, error = 60 / length, PHASE_ERROR / count
    low, high = 60 / (length + error), 60 / (length - error) if length > error else np.inf
    for fraction in (1, *([2] if bpm < 85 else []), *([2 / 3] if bpm > 127 else []), 3, 12):
        rounded = int(bpm * fraction + 0.5) / fraction
        if low < rounded < high:
            return rounded
    return bpm


def find_bpm(x: np.ndarray, rate: int = RATE) -> float | None:
    step = int(rate * 0.01161)
    onsets = _onsets(x, rate, step)
    if len(onsets) < ACF + ACF_HOP + 1:  # under 8 s
        return None
    periods = _beat_periods(onsets)
    if periods.min() < 2:
        return None
    beats = _beats(onsets, periods) * step / rate
    return _steady_bpm(_steady_regions(beats.tolist())) if len(beats) >= MIN_BEATS else None


# --- Key -----------------------------------------------------------------------------------

DECIMATE = 8
BINS = 36  # per octave
OCTAVES = 4
AVERAGE = 10  # seconds
LOWPASS_B = [0.060111378492136, -0.257323420830598, 0.420583503165928, -0.222750785197418,
             -0.222750785197418, 0.420583503165928, -0.257323420830598, 0.060111378492136]
LOWPASS_A = [1, -5.667654878577432, 14.062452278088417, -19.737303840697738,
             16.889698874608641, -8.796600612325928, 2.577553446979888, -0.326903916815751]
MAJOR = [0.0384, 0.0629, 0.0258, 0.0121, 0.0146, 0.0106, 0.0364, 0.0610, 0.0267,
         0.0126, 0.0121, 0.0086, 0.0364, 0.0623, 0.0279, 0.0275, 0.0414, 0.0186,
         0.0173, 0.0248, 0.0145, 0.0364, 0.0631, 0.0262, 0.0129, 0.0150, 0.0098,
         0.0312, 0.0521, 0.0235, 0.0129, 0.0142, 0.0095, 0.0289, 0.0478, 0.0239]
MINOR = [0.0375, 0.0682, 0.0299, 0.0119, 0.0138, 0.0093, 0.0296, 0.0543, 0.0257,
         0.0292, 0.0519, 0.0246, 0.0159, 0.0234, 0.0135, 0.0291, 0.0544, 0.0248,
         0.0137, 0.0176, 0.0104, 0.0352, 0.0670, 0.0302, 0.0222, 0.0349, 0.0164,
         0.0174, 0.0297, 0.0166, 0.0222, 0.0401, 0.0202, 0.0175, 0.0270, 0.0146]


def _hamming(n: int) -> np.ndarray:
    return 0.54 - 0.46 * np.cos(2 * np.pi * np.arange(n) / n)


def _constant_q(rate: float) -> np.ndarray:
    """Matrix from a spectrum to 36 bins per octave, from C3 up."""
    lowest = 440 * 2 ** ((48 - 69 - 1 / 3) / 12)
    q = 1 / (2 ** (1 / BINS) - 1)
    size = 1 << int(np.ceil(q * rate / lowest)).bit_length()
    kernel = np.zeros((BINS * OCTAVES, size), complex)
    for k in range(len(kernel)):
        cycle = rate / (lowest * 2 ** (k / BINS))
        n = int(np.ceil(q * cycle))
        start = size // 2 - n // 2
        kernel[k, start : start + n] = np.exp(2j * np.pi * np.arange(n) / cycle) * _hamming(n) / n
    kernel = np.fft.fft(np.fft.fftshift(kernel, axes=1), axis=1)
    kernel[np.abs(kernel) <= 0.0054] = 0
    kernel[:, 0] = 0
    return kernel


def _decimate(frames: np.ndarray) -> np.ndarray:
    """Every 8th sample of consecutive frames after the low-pass filter (applied as a spectrum)."""
    size, block, result = frames.shape[1], 15, []
    n = (block + 1) * size
    response = (np.fft.rfft(LOWPASS_B, n) / np.fft.rfft(LOWPASS_A, n)).astype(np.complex64)
    for start in range(0, len(frames), block):
        # The frame before comes along: the filter has settled when the block begins
        part = np.zeros(n, np.float32)
        samples = frames[max(0, start - 1) : start + block].ravel()
        offset = 0 if start else size
        part[offset : offset + len(samples)] = samples
        count = min(block, len(frames) - start)
        low = np.fft.irfft(np.fft.rfft(part) * response, n)[size : (count + 1) * size : DECIMATE]
        result.append(low.reshape(count, -1))
    return np.concatenate(result)


def find_key(x: np.ndarray, rate: int = RATE) -> str:
    kernel = _constant_q(rate / DECIMATE)
    size = kernel.shape[1]
    low = _decimate(_frames(x, size * DECIMATE, size * DECIMATE))
    spectrum = np.fft.fft(np.fft.fftshift(low * _hamming(size), axes=1), axis=1)
    chroma = np.abs(spectrum @ kernel.T).reshape(-1, OCTAVES, BINS).sum(axis=1)
    chroma /= np.maximum(chroma.max(axis=1, keepdims=True), 1e-300)

    profiles = np.array([np.roll(p, k - 1) for p in (MAJOR, MINOR) for k in range(BINS)])
    profiles -= profiles.mean(axis=1, keepdims=True)
    profiles /= np.linalg.norm(profiles, axis=1, keepdims=True)
    average = int(np.ceil(AVERAGE * rate / DECIMATE / size))
    keys, seconds = [], np.zeros(len(KEYS))
    for i in range(len(chroma)):
        mean = chroma[max(0, i + 1 - average) : i + 1].mean(axis=0)
        keys.append(int((profiles @ (mean - mean.mean())).argmax()) // 3)
        recent = sorted(keys[-average:])
        seconds[recent[(len(recent) + 1) // 2 - 1]] += 1
    return KEYS[int(seconds.argmax())]


def main(argv: list[str]):
    utf8_output()
    audio = decode(argv)
    print(json.dumps({"bpm": find_bpm(audio), "key": find_key(audio)}), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
