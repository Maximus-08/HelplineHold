"""API-4 / API-6 streaming analyzer: synthetic signals + the sandbox's rendered audio."""
from __future__ import annotations

import glob
import time

import numpy as np
import pytest

from test_core_helpers import SAMPLES, SANDBOX_AUDIO, frames, hold_music, labels, read_wav, ulaw_roundtrip
from app.detectors.analyzer import (END_SILENCE_S, AudioAnalyzer, LongSilence, MusicEnd, MusicStart,
                                    SpeechEnd, SpeechHead, SpeechStart)
from app.detectors.vad import SpeechProb
from app.dtmf import tone_frames
from app.g711 import silence_frame, ulaw_decode

HAVE_CALL = (SAMPLES / "airline_call.wav").exists() and (SAMPLES / "airline_call.labels.json").exists()
needs_call = pytest.mark.skipif(not HAVE_CALL, reason="sandbox _samples not generated")


def run(pcm: np.ndarray, analyzer: AudioAnalyzer | None = None) -> list:
    a = analyzer or AudioAnalyzer()
    return [e for f in frames(pcm) for e in a.push(f)]


def of(evs, cls):
    return [e for e in evs if isinstance(e, cls)]


# ---------------------------------------------------------------- synthetic
def test_pure_ulaw_silence_no_events():
    a = AudioAnalyzer()
    frame = ulaw_decode(silence_frame())
    evs = [e for _ in range(500) for e in a.push(frame)]
    assert evs == [] and not a.in_speech and not a.in_music
    assert a.t == pytest.approx(10.0)


def test_dtmf_tones_are_not_speech():
    pcm = np.concatenate([np.zeros(4000, np.int16), *tone_frames("1234567890*#" * 2), np.zeros(8000, np.int16)])
    for mode in (False, True):
        evs = run(pcm, AudioAnalyzer(vad=SpeechProb(force_heuristic=mode)))
        assert not of(evs, SpeechStart) and not of(evs, MusicStart), mode


def test_hold_music_detected_5_to_7s_and_ends_on_silence():
    m = hold_music(20)
    if m is None:
        pytest.skip("no hold music source")
    pcm = np.concatenate([np.zeros(16000, np.int16), m, np.zeros(40000, np.int16)])
    evs = run(pcm)
    ms = of(evs, MusicStart)
    assert len(ms) == 1 and 2.0 + 5.0 <= ms[0].t <= 2.0 + 7.0
    assert not of(evs, SpeechStart)
    me = of(evs, MusicEnd)
    assert len(me) == 1 and me[0].t > 22.0


# ---------------------------------------------------------------- sandbox audio
def _check_call(evs, lab, start_tol=0.15):
    segs = [s for s in lab["segments"] if s["kind"] == "speech"]
    music = [s for s in lab["segments"] if s["kind"] == "music"]
    starts, ends, heads = of(evs, SpeechStart), of(evs, SpeechEnd), of(evs, SpeechHead)
    assert len(starts) == len(ends) == len(heads) == len(segs)
    for s, st, en, hd in zip(segs, starts, ends, heads):
        assert s["start_s"] - 0.05 <= st.t <= s["start_s"] + start_tol, (s["clip"], st)
        lat = en.t - s["end_s"]
        assert 0.7 <= lat <= 0.9, (s["clip"], lat)
        assert en.t_start == st.t and en.t_speech_end <= s["end_s"] + 0.05
        assert hd.t_start == st.t and len(hd.pcm) > 0
        assert hd.t == pytest.approx(min(st.t + 1.5, en.t), abs=0.021)
    # MusicStart 5-7 s after each music run starts, and only inside music
    ms = of(evs, MusicStart)
    assert len(ms) == len(music)
    for mseg, e in zip(music, ms):
        assert 5.0 <= e.t - mseg["start_s"] <= 7.0, (mseg, e)
        assert e.t <= mseg["end_s"]
    # LongSilence once after each segment that is followed by >= 1.5 s of non-speech
    assert len(of(evs, LongSilence)) >= len(segs) - 1


@needs_call
@pytest.mark.parametrize("ulaw", [False, True])
def test_airline_call_events_and_timing(ulaw):
    pcm = read_wav(SAMPLES / "airline_call.wav")
    if ulaw:
        pcm = ulaw_roundtrip(pcm)
    a = AudioAnalyzer()
    cost = []
    evs = []
    for f in frames(pcm):
        t0 = time.perf_counter()
        evs += a.push(f)
        cost.append(time.perf_counter() - t0)
    _check_call(evs, labels())
    assert np.mean(cost) * 1000 < 2.0, np.mean(cost) * 1000
    assert np.percentile(cost, 99) * 1000 < 20.0


@needs_call
def test_airline_call_heuristic_fallback():
    pcm = read_wav(SAMPLES / "airline_call.wav")
    evs = run(pcm, AudioAnalyzer(vad=SpeechProb(force_heuristic=True)))
    _check_call(evs, labels(), start_tol=0.2)   # heuristic start is back-dated to the onset


def _clip_files():
    return [p for p in sorted(glob.glob(str(SANDBOX_AUDIO / "*" / "*.wav"))) if "_samples" not in p]


@pytest.mark.skipif(not _clip_files(), reason="sandbox audio not generated")
def test_every_clip_one_segment_no_music():
    """Inner sentence pauses (< 500 ms) must not split a clip; prompts never look like music."""
    worst = []
    for p in _clip_files():
        c = read_wav(p)
        pcm = np.concatenate([np.zeros(8000, np.int16), c, np.zeros(16000, np.int16)])
        evs = run(pcm)
        assert len(of(evs, SpeechStart)) == 1 and len(of(evs, SpeechEnd)) == 1, p
        assert not of(evs, MusicStart), p
        loud = np.nonzero(np.abs(c) > 100)[0]
        lat = of(evs, SpeechEnd)[0].t - (1.0 + loud[-1] / 8000)
        worst.append(lat)
        assert 0.7 <= lat <= 0.9, (p, lat)
    assert min(worst) >= END_SILENCE_S - 0.05


@needs_call
def test_prompts_with_dtmf_between_them():
    """The listen-in path mixes our own tones in: tones between prompts add no segments."""
    lab = labels()
    pcm = read_wav(SAMPLES / "airline_call.wav").copy()
    tones = np.concatenate(tone_frames("13"))
    segs = [s for s in lab["segments"] if s["kind"] == "speech"][:3]
    for s in segs:
        i = int((s["end_s"] + 0.75) * 8000)
        pcm[i:i + len(tones)] = tones
    evs = run(pcm[: int(37.0 * 8000)])
    assert len(of(evs, SpeechStart)) == 3


@needs_call
def test_speech_head_feeds_repeat_filter():
    from app.detectors.fingerprint import FingerprintStore
    pcm = read_wav(SAMPLES / "airline_call.wav")
    st = FingerprintStore()
    for h in of(run(pcm), SpeechHead):
        assert not st.match(h.pcm).matched
        st.add(h.pcm)
    replay = ulaw_roundtrip(np.concatenate([np.zeros(237, np.int16), pcm]))
    assert all(st.match(h.pcm).matched for h in of(run(replay), SpeechHead))
