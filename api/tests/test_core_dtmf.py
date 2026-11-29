"""API-4 DTMF tone generation."""
from __future__ import annotations

import numpy as np
import pytest

import test_core_helpers  # noqa: F401  (puts api/ on sys.path)
from app.dtmf import DTMF_FREQS, tone_frames


def _goertzel_power(x: np.ndarray, f: float, sr: int = 8000) -> float:
    k = np.arange(len(x))
    return float(np.abs(np.dot(x, np.exp(-2j * np.pi * f * k / sr))) ** 2)


def test_frames_shape_and_timing():
    fr = tone_frames("12")
    assert all(f.dtype == np.int16 and f.shape == (160,) for f in fr)
    assert len(fr) == 4 * 5          # 2 x (100 ms on + 100 ms off) = 400 ms = 20 frames
    pcm = np.concatenate(fr)
    on1, off1 = pcm[:800], pcm[800:1600]
    assert np.abs(on1).max() > 5000 and np.all(off1 == 0)


@pytest.mark.parametrize("digit", list(DTMF_FREQS))
def test_each_digit_has_its_pair(digit):
    pcm = np.concatenate(tone_frames(digit)).astype(np.float64)[:800]
    lo, hi = DTMF_FREQS[digit]
    powers = {f: _goertzel_power(pcm, f) for f in (697, 770, 852, 941, 1209, 1336, 1477)}
    assert max((697, 770, 852, 941), key=powers.get) == lo
    assert max((1209, 1336, 1477), key=powers.get) == hi


def test_fade_avoids_clicks():
    pcm = np.concatenate(tone_frames("5")).astype(np.int32)
    peak = np.abs(pcm).max()
    assert abs(pcm[0]) < 0.02 * peak and abs(pcm[799]) < 0.02 * peak      # edges start/end at ~0
    assert np.abs(pcm[:8]).max() < 0.2 * peak                             # 5 ms ramp, not a step
    assert np.abs(pcm[792:800]).max() < 0.2 * peak


def test_bad_chars_raise_without_echo():
    with pytest.raises(ValueError) as e:
        tone_frames("12a")
    assert "a" not in str(e.value).replace("unsupported", "").replace("character", "")
    assert tone_frames("") == []
