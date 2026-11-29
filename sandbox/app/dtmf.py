"""In-band DTMF decoder (SBX-3): streaming Goertzel over inbound PCM.

Works on the *sample stream*, not on wall-clock time, so bursty arrival does not matter.
Analysis windows of N=205 samples (25.6 ms, the classic 8 kHz Goertzel length) with a hop
of 80 samples (10 ms). The Goertzel power at the 7 DTMF frequencies (+ 2nd harmonics) is
evaluated at the *exact* frequencies; `goertzel_power` computes it as one matrix product,
which gives the same number as the Goertzel recurrence (`goertzel_recurrence`, kept as the
reference and checked in the tests) but runs as a single numpy op.

A window holds a digit only if all of these hold:
- window energy above a floor (about -40 dBFS);
- one row and one column tone stand out: each >= 8 dB above the rest of its group;
- twist (row/col power ratio) within +-8 dB;
- the two tones carry >= 70 % of the window energy (speech and music spread their energy);
- 2nd harmonics are weak (speech is harmonic, DTMF is not); a harmonic bin that sits within
  100 Hz of the partner tone is skipped (it would only measure that tone's leakage).

Duration: a digit is emitted after it is present in 2 consecutive windows, i.e. the tone
covered >= 285 samples (35.6 ms) at full power; 23 ms bursts never qualify; 40 ms tones do.
Debounce: one digit per tone; the same digit re-arms only after 2 consecutive windows
without it. `reset()` on stream discontinuities.

Never logs digits: callers decide what is sensitive.
"""
from __future__ import annotations

import numpy as np

from .g711 import FRAME_SAMPLES, SAMPLE_RATE

ROWS = (697, 770, 852, 941)
COLS = (1209, 1336, 1477)
KEYS = ("123", "456", "789", "*0#")
DTMF_FREQS: dict[str, tuple[int, int]] = {
    KEYS[r][c]: (ROWS[r], COLS[c]) for r in range(4) for c in range(3)
}

N = 205
HOP = 80
MIN_RMS = 32768 * 10 ** (-40 / 20)
PEAK_MARGIN = 10 ** (8 / 10)
MAX_TWIST = 10 ** (8 / 10)
MIN_TONE_FRACTION = 0.70
MAX_HARMONIC_RATIO = 10 ** (-15 / 10)
CONFIRM = 2
REARM = 2

_FREQS = np.array(ROWS + COLS + tuple(2 * f for f in ROWS) + tuple(2 * f for f in COLS),
                  dtype=np.float64)
_PH = np.exp(-2j * np.pi * np.outer(_FREQS, np.arange(N)) / SAMPLE_RATE)


def goertzel_power(block: np.ndarray) -> np.ndarray:
    """Normalised power at each of _FREQS: ~A^2/2 for a sine of amplitude A."""
    X = _PH[:, : len(block)] @ block
    return (np.abs(X) ** 2) * 2.0 / (len(block) ** 2)


def goertzel_recurrence(block: np.ndarray, freq: float) -> float:
    """Textbook Goertzel (reference implementation), same normalisation."""
    w = 2 * np.pi * freq / SAMPLE_RATE
    coef = 2 * np.cos(w)
    s1 = s2 = 0.0
    for x in block:
        s1, s2 = float(x) + coef * s1 - s2, s1
    p = s1 * s1 + s2 * s2 - coef * s1 * s2
    return p * 2.0 / (len(block) ** 2)


def classify_block(block: np.ndarray) -> str | None:
    x = np.asarray(block, dtype=np.float64)
    x = x - x.mean()
    energy = float(np.mean(x * x))  # = A^2/2 for a sine
    if energy < MIN_RMS ** 2:
        return None
    p = goertzel_power(x)
    rows, cols = p[0:4], p[4:7]
    r = int(np.argmax(rows))
    c = int(np.argmax(cols))
    pr, pc = rows[r], cols[c]
    if pr < PEAK_MARGIN * np.max(np.delete(rows, r)):
        return None
    if pc < PEAK_MARGIN * np.max(np.delete(cols, c)):
        return None
    if pr > MAX_TWIST * pc or pc > MAX_TWIST * pr:
        return None
    if (pr + pc) < MIN_TONE_FRACTION * energy:
        return None
    if abs(2 * ROWS[r] - COLS[c]) > 100 and p[7 + r] > MAX_HARMONIC_RATIO * pr:
        return None
    if p[11 + c] > MAX_HARMONIC_RATIO * pc:
        return None
    return KEYS[r][c]


class DTMFDetector:
    def __init__(self):
        self.reset()

    def reset(self) -> None:
        self._buf = np.zeros(0, dtype=np.float64)
        self._cand: str | None = None
        self._count = 0
        self._emitted: str | None = None
        self._absent = 0

    def feed(self, pcm: np.ndarray) -> list[str]:
        """Feed int16 samples (any length); returns digits completed in this chunk."""
        self._buf = np.concatenate([self._buf, np.asarray(pcm, dtype=np.float64)])
        out: list[str] = []
        i = 0
        while i + N <= len(self._buf):
            d = classify_block(self._buf[i:i + N])
            i += HOP
            if d != self._emitted:
                self._absent += 1
                if self._absent >= REARM:
                    self._emitted = None
            else:
                self._absent = 0
            if d is None:
                self._cand, self._count = None, 0
                continue
            if d == self._cand:
                self._count += 1
            else:
                self._cand, self._count = d, 1
            if self._count >= CONFIRM and self._emitted is None:
                self._emitted = d
                self._absent = 0
                out.append(d)
        self._buf = self._buf[i:]
        return out


def tone_frames(digits: str, on_ms: int = 100, off_ms: int = 100,
                amplitude: float = 0.35) -> list[np.ndarray]:
    """int16 160-sample frames: tone, gap, tone, gap ... (same convention as api/app/dtmf.py).
    `amplitude` is per tone, as a fraction of full scale."""
    out: list[np.ndarray] = []
    for d in digits:
        if d not in DTMF_FREQS:
            raise ValueError(f"not a DTMF digit: {d!r}")
        lo, hi = DTMF_FREQS[d]
        n_on = int(SAMPLE_RATE * on_ms / 1000)
        t = np.arange(n_on) / SAMPLE_RATE
        sig = amplitude * 32767 * (np.sin(2 * np.pi * lo * t) + np.sin(2 * np.pi * hi * t))
        n_off = int(SAMPLE_RATE * off_ms / 1000)
        pcm = np.concatenate([np.clip(sig, -32767, 32767), np.zeros(n_off)]).astype(np.int16)
        pcm = np.concatenate([pcm, np.zeros((-len(pcm)) % FRAME_SAMPLES, np.int16)])
        out.extend(pcm.reshape(-1, FRAME_SAMPLES))
    return out
