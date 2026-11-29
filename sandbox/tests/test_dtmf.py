import glob
from pathlib import Path

import numpy as np
import pytest

from app.audio import read_wav
from app.dtmf import DTMF_FREQS, DTMFDetector, _FREQS, goertzel_power, goertzel_recurrence, tone_frames
from app.g711 import ulaw_decode, ulaw_encode
from app.hold_music import HoldPlayer

SANDBOX = Path(__file__).resolve().parent.parent
ALL = "0123456789*#"


def roundtrip(frames):
    return [ulaw_decode(ulaw_encode(f)) for f in frames]


def test_goertzel_matches_recurrence():
    x = np.random.default_rng(0).normal(0, 3000, 205)
    p = goertzel_power(x)
    for i, f in enumerate(_FREQS):
        assert p[i] == pytest.approx(goertzel_recurrence(x, f), rel=1e-6, abs=1e-6)


@pytest.mark.parametrize("digit", list(ALL))
def test_every_digit_through_ulaw(digit):
    pcm = np.concatenate(roundtrip(tone_frames(digit)))
    assert DTMFDetector().feed(pcm) == [digit]


def test_sequence_and_repeats():
    pcm = np.concatenate(roundtrip(tone_frames("1123581321*#00")))
    assert DTMFDetector().feed(pcm) == list("1123581321*#00")


def test_bursty_arrival_any_chunking():
    pcm = np.concatenate(roundtrip(tone_frames(ALL + ALL[::-1])))
    rng = np.random.default_rng(1)
    det, out, i = DTMFDetector(), [], 0
    while i < len(pcm):
        n = int(rng.integers(1, 2000))
        out += det.feed(pcm[i:i + n])
        i += n
    assert "".join(out) == ALL + ALL[::-1]


def test_duration_limits():
    short = np.concatenate(roundtrip(tone_frames("55", on_ms=23, off_ms=60)))
    assert DTMFDetector().feed(short) == []
    q24 = np.concatenate(roundtrip(tone_frames("55", on_ms=40, off_ms=40)))
    assert DTMFDetector().feed(q24) == ["5", "5"]


def test_robust_to_noise_and_level():
    rng = np.random.default_rng(2)
    pcm = np.concatenate(tone_frames(ALL, amplitude=0.1)).astype(float)
    pcm += rng.normal(0, 300, pcm.size)  # ~ -40 dBFS noise
    pcm = ulaw_decode(ulaw_encode(np.clip(pcm, -32767, 32767).astype(np.int16)))
    assert "".join(DTMFDetector().feed(pcm)) == ALL


def test_tone_over_speech():
    speech = read_wav(SANDBOX / "audio/airline_refund/main.wav").astype(float)
    tones = np.concatenate(tone_frames("73")).astype(float)
    mix = speech[: tones.size] * 0.4 + tones
    pcm = ulaw_decode(ulaw_encode(np.clip(mix, -32767, 32767).astype(np.int16)))
    assert DTMFDetector().feed(pcm) == ["7", "3"]


SPEECH = sorted(glob.glob(str(SANDBOX / "audio/*/*.wav")) +
                glob.glob(str(SANDBOX.parent / "api/assets/*.wav")))


@pytest.mark.parametrize("path", SPEECH, ids=lambda p: "/".join(Path(p).parts[-2:]))
def test_no_false_digits_on_speech(path):
    pcm = ulaw_decode(ulaw_encode(read_wav(Path(path))))
    assert DTMFDetector().feed(pcm) == []


def test_no_false_digits_on_hold_music():
    pcm = ulaw_decode(ulaw_encode(HoldPlayer().render(60)))
    assert DTMFDetector().feed(pcm) == []


def test_tone_frames_contract():
    fr = tone_frames("1")
    assert all(f.shape == (160,) and f.dtype == np.int16 for f in fr)
    assert len(fr) == 10  # 100 ms on + 100 ms off
    with pytest.raises(ValueError):
        tone_frames("A")
    assert set(DTMF_FREQS) == set(ALL)


def _speech_over_codes(gain, n, seed):
    """n random 6-digit codes (api tone timing: 100 ms on / 100 ms off) over speech."""
    speech = np.concatenate([read_wav(Path(p)).astype(float)
                             for p in sorted(glob.glob(str(SANDBOX / "audio/*/*.wav")))])
    rng = np.random.default_rng(seed)
    for _ in range(n):
        digs = "".join(rng.choice(list(ALL), 6))
        tones = np.concatenate(tone_frames(digs)).astype(float)
        off = int(rng.integers(0, len(speech) - len(tones)))
        mix = speech[off:off + len(tones)] * gain + tones
        pcm = ulaw_decode(ulaw_encode(np.clip(mix, -32767, 32767).astype(np.int16)))
        yield digs, "".join(DTMFDetector().feed(pcm))


def test_speech_over_tones_never_doubles_a_digit():
    """Speech at about -26 dBFS over the tones: every code exact. At about -23 dBFS a digit
    may be masked, but a tone is never split into two digits (the old re-arm-on-any-miss
    turned "825259" into "8252559")."""
    for digs, got in _speech_over_codes(0.5, 40, seed=3):
        assert got == digs
    for digs, got in _speech_over_codes(0.75, 40, seed=4):
        assert len(got) <= len(digs), (digs, got)


def test_stall_inside_a_tone_is_one_digit():
    """Arrival timing never matters: a tone fed in two pieces (as after a stall) is one digit."""
    pcm = np.concatenate(roundtrip(tone_frames("99")))
    det = DTMFDetector()
    assert det.feed(pcm[:480]) + det.feed(pcm[480:]) == ["9", "9"]
