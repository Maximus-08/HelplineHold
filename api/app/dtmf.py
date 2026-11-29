"""DTMF tone generation (API-4). Owner: api-core.

In-band tones are how MockIVRProvider presses keys, so the sandbox's Goertzel decoder
does real DSP. Real providers use their out-of-band DTMF API instead (SPEC P13).
"""
from __future__ import annotations

import numpy as np

DTMF_FREQS: dict[str, tuple[int, int]] = {
    "1": (697, 1209), "2": (697, 1336), "3": (697, 1477),
    "4": (770, 1209), "5": (770, 1336), "6": (770, 1477),
    "7": (852, 1209), "8": (852, 1336), "9": (852, 1477),
    "*": (941, 1209), "0": (941, 1336), "#": (941, 1477),
}
TONE_ON_MS = 100   # ITU-T Q.24 minimum is 40 ms
TONE_OFF_MS = 100


def tone_frames(digits: str, on_ms: int = TONE_ON_MS, off_ms: int = TONE_OFF_MS,
                amplitude: float = 0.35) -> list[np.ndarray]:
    """Return int16 frames (160 samples each, 8 kHz) for `digits`: tone, gap, tone, gap...

    Raises ValueError for any character outside 0-9*#.
    """
    raise NotImplementedError
