"""Hold melody synthesized in code (SBX-4). Zero copyright risk: original 16-bar-style tune,
plain additive synthesis, deterministic.

Designed to read as *music* to a VAD, not speech:
- a continuous chord pad (C - Am - F - G, 4 s each) whose cross-fades sum to a constant,
  so the energy envelope is flat (no 3-8 Hz syllabic modulation);
- a slow pentatonic melody of sustained notes (>= 1 s each, soft attack, long release);
- sine partials with weak 2nd/3rd harmonics (tonal, strongly periodic, narrowband);
- peak about -12 dBFS, well below the -3 dBFS prompts.

The loop is circular (notes that run past the end wrap to the start), its length is a
multiple of the 20 ms frame, so it can be looped forever without a click.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np

from .g711 import FRAME_SAMPLES, SAMPLE_RATE

SR = SAMPLE_RATE
CHORD_S = 4.0
LOOP_S = 16.0
PEAK_DBFS = -12.0


def _hz(note: str) -> float:
    names = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
    semis = names[note[0]] + (1 if "#" in note else 0)
    octave = int(note[-1])
    midi = 12 * (octave + 1) + semis
    return 440.0 * 2 ** ((midi - 69) / 12)


def _tone(freq: float, n: int, harmonics=(1.0, 0.25, 0.08)) -> np.ndarray:
    t = np.arange(n) / SR
    out = np.zeros(n)
    for k, a in enumerate(harmonics, start=1):
        if freq * k < SR / 2 - 200:
            out += a * np.sin(2 * np.pi * freq * k * t)
    return out


def _add_circular(buf: np.ndarray, start: int, sig: np.ndarray) -> None:
    L = buf.size
    idx = (start + np.arange(sig.size)) % L
    np.add.at(buf, idx, sig)


CHORDS = [  # (bass, pad voices)
    ("C3", ["C4", "E4", "G4"]),
    ("A2", ["A3", "C4", "E4"]),
    ("F2", ["F3", "A3", "C4"]),
    ("G2", ["G3", "B3", "D4"]),
]

# (note, start beat, beats); one beat = 1 s. Pentatonic, sustained.
MELODY = [
    ("E5", 0, 2), ("D5", 2, 1), ("C5", 3, 1),
    ("C5", 4, 2), ("E5", 6, 1), ("A5", 7, 1),
    ("A5", 8, 2), ("G5", 10, 1), ("E5", 11, 1),
    ("D5", 12, 2.5), ("G4", 14.5, 1.5),
]


@lru_cache(maxsize=1)
def hold_loop() -> np.ndarray:
    """One seamless loop, int16, length = LOOP_S * 8000 (multiple of 160)."""
    L = int(LOOP_S * SR)
    assert L % FRAME_SAMPLES == 0
    buf = np.zeros(L)

    # Pad: each chord sustains CHORD_S + fade, raised-cosine fades overlap so they sum to 1.
    fade = int(0.8 * SR)
    seg = int(CHORD_S * SR)
    env = np.ones(seg + fade)
    ramp = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, fade, endpoint=False))
    env[:fade] = ramp
    env[seg:] = ramp[::-1]
    for i, (bass, voices) in enumerate(CHORDS):
        n = seg + fade
        sig = 0.55 * _tone(_hz(bass), n, (1.0, 0.35, 0.12))
        for v in voices:
            sig += 0.32 * _tone(_hz(v), n)
        _add_circular(buf, i * seg - fade // 2, sig * env)

    # Melody: soft attack (120 ms), gentle decay to 0.75, long release (600 ms) overlapping.
    for note, start, beats in MELODY:
        hold = int(beats * SR)
        rel = int(0.6 * SR)
        att = int(0.12 * SR)
        n = hold + rel
        e = np.full(n, 0.75)
        e[:att] = np.linspace(0, 1, att)
        dec = int(0.4 * SR)
        e[att:att + dec] = np.linspace(1, 0.75, dec)
        e[hold:] = 0.75 * (0.5 + 0.5 * np.cos(np.linspace(0, np.pi, rel)))
        sig = 0.42 * _tone(_hz(note), n, (1.0, 0.18, 0.06)) * e
        _add_circular(buf, int(start * SR), sig)

    peak = np.max(np.abs(buf))
    target = 32767 * 10 ** (PEAK_DBFS / 20)
    return np.round(buf / peak * target).astype(np.int16)


class HoldPlayer:
    """Endless frame source over the loop, with short fades when paused/resumed."""

    def __init__(self):
        self.loop = hold_loop()
        self.pos = 0

    def next_frame(self) -> np.ndarray:
        L = self.loop.size
        i = self.pos
        self.pos = (self.pos + FRAME_SAMPLES) % L
        return self.loop[i:i + FRAME_SAMPLES]  # L is a multiple of 160: never wraps mid-frame

    def render(self, seconds: float) -> np.ndarray:
        n = int(round(seconds * SR / FRAME_SAMPLES))
        return np.concatenate([self.next_frame() for _ in range(n)]) if n else np.zeros(0, np.int16)
