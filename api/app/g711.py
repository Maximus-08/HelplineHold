"""G.711 mu-law codec in numpy (audioop is deprecated and removed in Python 3.13).

Shared contract: a byte-identical copy lives at sandbox/app/g711.py.
8 kHz mono; one byte per sample; 0xFF is mu-law silence.
"""
from __future__ import annotations

import numpy as np

SAMPLE_RATE = 8000
FRAME_SAMPLES = 160  # 20 ms
FRAME_MS = 20
ULAW_SILENCE = 0xFF

_BIAS = 0x84
_CLIP = 32635


def _build_decode_table() -> np.ndarray:
    table = np.zeros(256, dtype=np.int16)
    for i in range(256):
        u = ~i & 0xFF
        sign = u & 0x80
        exponent = (u >> 4) & 0x07
        mantissa = u & 0x0F
        magnitude = ((mantissa << 3) + _BIAS) << exponent
        sample = magnitude - _BIAS
        table[i] = -sample if sign else sample
    return table


_DECODE = _build_decode_table()


def ulaw_decode(data: bytes) -> np.ndarray:
    """mu-law bytes -> int16 PCM samples."""
    return _DECODE[np.frombuffer(data, dtype=np.uint8)]


def ulaw_encode(pcm: np.ndarray) -> bytes:
    """int16 PCM samples -> mu-law bytes."""
    x = np.asarray(pcm, dtype=np.int32)
    sign = np.where(x < 0, 0x80, 0)
    mag = np.minimum(np.abs(x), _CLIP) + _BIAS
    exponent = np.floor(np.log2(np.maximum(mag, 1))).astype(np.int32) - 7
    exponent = np.clip(exponent, 0, 7)
    mantissa = (mag >> (exponent + 3)) & 0x0F
    u = ~(sign | (exponent << 4) | mantissa) & 0xFF
    return u.astype(np.uint8).tobytes()


def silence_frame() -> bytes:
    return bytes([ULAW_SILENCE]) * FRAME_SAMPLES


def pcm16_bytes_to_array(b: bytes) -> np.ndarray:
    return np.frombuffer(b, dtype="<i2")


def array_to_pcm16_bytes(a: np.ndarray) -> bytes:
    return np.asarray(a, dtype="<i2").tobytes()
