"""In-band DTMF decoder (SBX-3): streaming Goertzel over inbound PCM.

Works on the *sample stream*, not on wall-clock time, so bursty arrival does not matter.
Analysis windows of N=205 samples (25.6 ms, the classic 8 kHz Goertzel length) with a hop
of 80 samples (10 ms). The Goertzel power at the 7 DTMF frequencies (+ 2nd harmonics) is
evaluated at the *exact* frequencies; `goertzel_power` computes it as one matrix product,
which gives the same number as the Goertzel recurrence (`goertzel_recurrence`, kept as the
reference and checked in the tests) but runs as a single numpy op.

A window holds a digit under the *strict* test only if all of these hold:
- window energy above a floor (about -40 dBFS);
- one row and one column tone stand out: each >= 8 dB above the rest of its group;
- twist (row/col power ratio) within +-8 dB;
- the two tones carry >= 70 % of the window energy (speech and music spread their energy);
- 2nd harmonics are weak (speech is harmonic, DTMF is not); a harmonic bin that sits within
  100 Hz of the partner tone is skipped (it would only measure that tone's leakage).
The *relaxed* test is the same with a 4 dB margin and 45 % of the energy: it lets loud
speech sit on top of a tone, and never confirms a digit on a single window.

Duration: a digit is emitted when consecutive windows hold it in one of these patterns:
two strict windows (the tone covered >= 285 samples, 35.6 ms, at full power; 40 ms tones
pass); a strict and a relaxed window whose bin powers agree within 1.5 dB; or three relaxed
windows whose bin powers stay within 2.5 dB (speech over the whole tone). A burst shorter than the window
loses power in the edge windows, so 23 ms bursts do not qualify.

Debounce: one digit per tone. After a digit is emitted the same digit re-arms only once the
tone has genuinely stopped: REARM (3) consecutive windows in which *both* the emitted row
and column bin powers sit >= 10 dB below their level during the tone (a 40 ms gap is enough;
the api leaves 100 ms). A window that merely fails classification (speech over the tone)
does not re-arm, so speech cannot split one tone into two digits. A *different* digit needs
no re-arm. The decoder keeps no wall-clock state: a stall in arrival continues the same
sample stream.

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
_BINS: dict[str, tuple[int, int]] = {KEYS[r][c]: (r, c) for r in range(4) for c in range(3)}

N = 205
HOP = 80
MIN_RMS = 32768 * 10 ** (-40 / 20)
PEAK_MARGIN = 10 ** (8 / 10)
MAX_TWIST = 10 ** (8 / 10)
MIN_TONE_FRACTION = 0.70
RELAXED_MARGIN = 10 ** (4 / 10)       # relaxed test, see the module docstring
RELAXED_FRACTION = 0.45
PAIR_RATIO = 10 ** (-1.5 / 10)        # strict + relaxed pair: each bin within 1.5 dB
SUSTAIN_RATIO = 10 ** (-2.5 / 10)     # RUN_N relaxed windows: each bin within 2.5 dB
RUN_N = 3                             # relaxed windows in a row that confirm on their own
MAX_HARMONIC_RATIO = 10 ** (-15 / 10)
REARM = 3                    # consecutive "tone gone" windows before the decoder re-arms
REARM_DROP = 10 ** (-10 / 10)  # "gone" = both emitted bins >= 10 dB below the tone's level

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


def _classify(block: np.ndarray) -> tuple[str | None, bool, np.ndarray | None]:
    """(digit, passed the strict test, Goertzel powers). The digit is set when the window
    passes at least the relaxed test; powers are None below the energy floor."""
    x = np.asarray(block, dtype=np.float64)
    x = x - x.mean()
    energy = float(np.mean(x * x))  # = A^2/2 for a sine
    if energy < MIN_RMS ** 2:
        return None, False, None
    p = goertzel_power(x)
    rows, cols = p[0:4], p[4:7]
    r = int(np.argmax(rows))
    c = int(np.argmax(cols))
    pr, pc = rows[r], cols[c]
    if pr > MAX_TWIST * pc or pc > MAX_TWIST * pr:
        return None, False, p
    if abs(2 * ROWS[r] - COLS[c]) > 100 and p[7 + r] > MAX_HARMONIC_RATIO * pr:
        return None, False, p
    if p[11 + c] > MAX_HARMONIC_RATIO * pc:
        return None, False, p
    margin = min(pr / max(np.max(np.delete(rows, r)), 1e-9), pc / max(np.max(np.delete(cols, c)), 1e-9))
    fraction = (pr + pc) / energy
    if margin >= PEAK_MARGIN and fraction >= MIN_TONE_FRACTION:
        return KEYS[r][c], True, p
    if margin >= RELAXED_MARGIN and fraction >= RELAXED_FRACTION:
        return KEYS[r][c], False, p
    return None, False, p


class DTMFDetector:
    def __init__(self):
        self.reset()

    def reset(self) -> None:
        self._buf = np.zeros(0, dtype=np.float64)
        self._run: list[tuple[str, bool, float, float]] = []  # recent windows: digit, strict, bins
        self._emitted: str | None = None
        self._ref = (0.0, 0.0)   # emitted digit's row / column bin power during the tone
        self._gone = 0           # consecutive windows with that tone genuinely gone

    def _tone_gone(self, p: np.ndarray | None) -> tuple[bool, bool]:
        """(both, either) of the emitted digit's bins are >= 10 dB below their level during
        the tone; a window below the energy floor counts as gone. Tracks that level while
        the tone lasts."""
        if p is None:
            return True, True
        r, c = _BINS[self._emitted]
        pr, pc = float(p[r]), float(p[4 + c])
        ref_r, ref_c = self._ref
        lo_r, lo_c = pr < REARM_DROP * ref_r, pc < REARM_DROP * ref_c
        if not (lo_r or lo_c):
            self._ref = (max(ref_r, pr), max(ref_c, pc))
        return lo_r and lo_c, lo_r or lo_c

    @staticmethod
    def _confirms(w: list[tuple[str, bool, float, float]]) -> bool:
        """`w`: the newest consecutive windows holding one digit (oldest first, up to 3).

        - two windows, both strict: the classic rule;
        - two windows, one strict, and the relaxed one carries the tone at the strict one's
          power (PAIR_RATIO): speech on top of a full-length tone, not the edge of a burst;
        - RUN_N relaxed windows (45.6 ms of stream) with steady bin power (SUSTAIN_RATIO):
          speech over the whole tone. Steady power over three windows needs the tone to
          cover all three, so short bursts still fail.
        """
        def steady(ws: list[tuple[str, bool, float, float]], ratio: float) -> bool:
            rs, cs = [x[2] for x in ws], [x[3] for x in ws]
            return min(rs) >= ratio * max(rs) and min(cs) >= ratio * max(cs)

        a, b = w[-2], w[-1]
        if a[1] and b[1]:
            return True
        if (a[1] or b[1]) and steady([a, b], PAIR_RATIO):
            return True
        return len(w) >= RUN_N and steady(w[-RUN_N:], SUSTAIN_RATIO)

    def feed(self, pcm: np.ndarray) -> list[str]:
        """Feed int16 samples (any length); returns digits completed in this chunk."""
        self._buf = np.concatenate([self._buf, np.asarray(pcm, dtype=np.float64)])
        out: list[str] = []
        i = 0
        while i + N <= len(self._buf):
            d, strict, p = _classify(self._buf[i:i + N])
            i += HOP
            changed = True  # the emitted tone has lost at least one of its bins
            if self._emitted is not None:
                gone, changed = self._tone_gone(p)
                self._gone = self._gone + 1 if gone else 0
                if self._gone >= REARM:
                    self._emitted = None
            if d is None:
                self._run = []
                continue
            r, c = _BINS[d]
            cur = (d, strict, float(p[r]), float(p[4 + c]))
            if self._run and self._run[-1][0] != d:
                self._run = []
            self._run = (self._run + [cur])[-RUN_N:]
            if len(self._run) < 2 or d == self._emitted or not changed or not self._confirms(self._run):
                continue
            # A different digit may follow without a re-arm once a bin of the old tone is gone.
            self._emitted = d
            self._ref = (max(x[2] for x in self._run), max(x[3] for x in self._run))
            self._gone = 0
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
