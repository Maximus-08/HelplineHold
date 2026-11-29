"""Silero VAD wrapper + heuristic fallback."""
from __future__ import annotations

import hashlib

import numpy as np
import pytest

from test_core_helpers import API_DIR, clip, frames, hold_music
from app.detectors.vad import MODEL_PATH, SpeechProb
from app.dtmf import tone_frames

MODEL_SHA256 = "2623a2953f6ff3d2c1e61740c6cdb7168133479b267dfef114a4a3cc5bdd788f"


def test_model_vendored_and_pinned():
    assert MODEL_PATH == API_DIR / "models" / "silero_vad.onnx"
    assert hashlib.sha256(MODEL_PATH.read_bytes()).hexdigest() == MODEL_SHA256
    assert MODEL_SHA256 in (API_DIR / "models" / "README.md").read_text()


def test_silero_mode():
    assert SpeechProb().mode == "silero"


def test_missing_model_falls_back(tmp_path):
    v = SpeechProb(model_path=tmp_path / "nope.onnx")
    assert v.mode == "heuristic"
    assert 0.0 <= v.prob(np.zeros(160, np.int16)) <= 1.0


def test_buffers_any_chunk_length_and_reset():
    v = SpeechProb()
    assert v.prob(np.zeros(100, np.int16)) == 0.0          # not a full window yet
    for n in (100, 57, 333, 160):
        p = v.prob(np.zeros(n, np.int16))
        assert 0.0 <= p <= 1.0
    v.reset()
    assert v.last == 0.0


def test_silence_music_and_dtmf_are_not_speech():
    v = SpeechProb()
    assert max(v.prob(np.zeros(160, np.int16)) for _ in range(50)) < 0.1
    m = hold_music(16)
    if m is not None:
        v.reset()
        ps = [v.prob(f) for f in frames(m)]
        assert np.percentile(ps, 99) < 0.3
    v.reset()
    assert max(v.prob(f) for f in tone_frames("1234567890*#")) < 0.5


@pytest.mark.skipif(clip("airline_refund", "main") is None, reason="sandbox audio not generated")
def test_tts_prompts_score_as_speech():
    """The pre-rendered TTS prompts (Kokoro-82M) must score as speech in Silero."""
    for cid in ("main", "hold_busy_en", "agent_greeting"):
        v = SpeechProb()
        pcm = clip("airline_refund", cid)
        ps = np.array([v.prob(f) for f in frames(pcm)])
        loud = np.array([np.sqrt(np.mean(f.astype(float) ** 2)) > 300 for f in frames(pcm)])
        assert np.mean(ps[loud] > 0.5) > 0.85, cid


@pytest.mark.skipif(clip("airline_refund", "main") is None, reason="sandbox audio not generated")
def test_shared_session_keeps_per_call_state():
    a_pcm, b_pcm = clip("airline_refund", "main"), clip("airline_refund", "hold_busy_en")
    va = SpeechProb()
    ref_a = [va.prob(f) for f in frames(a_pcm)]
    x, y = SpeechProb(), SpeechProb()
    inter_a = []
    for fa, fb in zip(frames(a_pcm), frames(np.tile(b_pcm, 3))):
        inter_a.append(x.prob(fa))
        y.prob(fb)
    assert np.allclose(ref_a[:len(inter_a)], inter_a)
