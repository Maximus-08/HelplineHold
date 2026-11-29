"""API-7 audio fingerprint + repeat filter."""
from __future__ import annotations

import numpy as np
import pytest

from test_core_helpers import SANDBOX_AUDIO, clip, ulaw_roundtrip
from app.detectors.fingerprint import FingerprintStore, fingerprint, similarity

HAVE_AUDIO = (SANDBOX_AUDIO / "airline_refund" / "hold_busy_hi.wav").exists()
needs_audio = pytest.mark.skipif(not HAVE_AUDIO, reason="sandbox audio not generated")


def _shift(pcm: np.ndarray, offset_samples: int, lead: int = 800) -> np.ndarray:
    """Re-play with different leading silence (offset may be negative = less silence)."""
    return np.concatenate([np.zeros(lead + offset_samples, np.int16), pcm])


def _synthetic_utterance(seed: int, seconds: float = 2.0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * 8000)) / 8000
    f0 = 120 + 60 * np.sin(2 * np.pi * rng.uniform(0.5, 2) * t)
    phase = 2 * np.pi * np.cumsum(f0) / 8000
    sig = sum(np.sin(k * phase) * np.exp(-((k * f0 - rng.uniform(300, 2500)) / 600) ** 2) for k in range(1, 25))
    env = 0.5 + 0.5 * np.sin(2 * np.pi * rng.uniform(3, 6) * t) ** 2
    return (sig * env / np.abs(sig * env).max() * 12000).astype(np.int16)


def test_shape_and_silence():
    fp = fingerprint(_synthetic_utterance(1))
    assert fp.shape == (148, 40)
    assert fingerprint(np.zeros(16000, np.int16)).shape[0] == 0
    assert similarity(fingerprint(np.zeros(8000, np.int16)), fp) == 0.0


def test_synthetic_repeat_and_distinct():
    a, b = _synthetic_utterance(1), _synthetic_utterance(2)
    st = FingerprintStore()
    k = st.add(a, "a")
    m = st.match(ulaw_roundtrip(_shift(a, 320)))
    assert m.matched and m.key == k and m.label == "a"
    assert not st.match(b).matched


@needs_audio
@pytest.mark.parametrize("cid", ["hold_busy_hi", "hold_busy_en", "queue_msg", "main", "agent_greeting"])
@pytest.mark.parametrize("offset_ms", [-40, -20, 0, 20, 40])
def test_replayed_clip_matches(cid, offset_ms):
    pcm = clip("airline_refund", cid)
    ref = fingerprint(_shift(pcm, 0))
    again = fingerprint(ulaw_roundtrip(_shift(pcm, offset_ms * 8)))
    assert similarity(again, ref) >= 0.9


@needs_audio
def test_different_prompts_do_not_match():
    names = ["hold_busy_hi", "hold_busy_en", "main", "queue_msg", "refund_menu", "welcome", "agent_greeting"]
    fps = {n: fingerprint(clip("airline_refund", n)) for n in names}
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            assert similarity(fps[a], fps[b]) < 0.9, (a, b)


@needs_audio
def test_store_repeat_filter_over_a_hold_loop():
    st = FingerprintStore()
    anns = [clip("airline_refund", "hold_busy_hi"), clip("airline_refund", "hold_busy_en")]
    results = []
    for i in range(6):
        pcm = ulaw_roundtrip(_shift(anns[i % 2], (i * 37) % 300 - 150))
        m = st.match(pcm)
        results.append(m.matched)
        if not m.matched:
            st.add(pcm, f"ann{i % 2}")
    assert results == [False, False, True, True, True, True]
    assert len(st) == 2
