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
SAMPLE_RATE = 8000
FRAME_SAMPLES = 160
FADE_MS = 5


def tone_frames(digits: str, on_ms: int = TONE_ON_MS, off_ms: int = TONE_OFF_MS,
                amplitude: float = 0.35) -> list[np.ndarray]:
    """Return int16 frames (160 samples each, 8 kHz) for `digits`: tone, gap, tone, gap...

    Raises ValueError for any character outside 0-9*#.
    A 5 ms raised-cosine fade on each tone edge avoids clicks (which a decoder could
    otherwise read as broadband energy). Output length is padded up to whole frames.
    """
    bad = [c for c in digits if c not in DTMF_FREQS]
    if bad:
        raise ValueError("unsupported DTMF character(s)")  # never echo digits
    if not digits:
        return []
    n_on = SAMPLE_RATE * on_ms // 1000
    n_off = SAMPLE_RATE * off_ms // 1000
    t = np.arange(n_on) / SAMPLE_RATE
    n_fade = min(SAMPLE_RATE * FADE_MS // 1000, n_on // 2)
    env = np.ones(n_on)
    if n_fade > 0:
        ramp = 0.5 - 0.5 * np.cos(np.pi * np.arange(n_fade) / n_fade)
        env[:n_fade] = ramp
        env[-n_fade:] = ramp[::-1]
    peak = 32767 * float(np.clip(amplitude, 0.0, 1.0)) / 2  # two tones summed
    parts: list[np.ndarray] = []
    for c in digits:
        lo, hi = DTMF_FREQS[c]
        tone = (np.sin(2 * np.pi * lo * t) + np.sin(2 * np.pi * hi * t)) * env * peak
        parts.append(tone)
        parts.append(np.zeros(n_off))
    pcm = np.concatenate(parts)
    pad = (-len(pcm)) % FRAME_SAMPLES
    if pad:
        pcm = np.concatenate([pcm, np.zeros(pad)])
    pcm16 = np.clip(np.round(pcm), -32768, 32767).astype(np.int16)
    return [pcm16[i:i + FRAME_SAMPLES].copy() for i in range(0, len(pcm16), FRAME_SAMPLES)]
