"""Streaming audio analyzer (API-4 end-of-prompt, API-6 hold/music). Owner: api-core.

Feed it every inbound 20 ms frame (int16, 160 samples, 8 kHz) in order. It returns the
events that frame completed. All times are *audio time* in seconds since the first frame.

Internals (SPEC API-6): Silero VAD speech probability (ONNX, vendored at
api/models/silero_vad.onnx, see vad.py) + RMS energy + spectral flatness on 1 s windows.
  - speech segment ends after >= 700 ms trailing non-speech -> SpeechEnd
  - SpeechHead fires once per segment when it reaches 1.5 s (or at SpeechEnd if shorter),
    carrying the first <= 1.5 s of PCM, for the repeat filter (API-7)
  - music = energy above floor and speech prob < 0.3 for >= 5 s -> MusicStart
  - leave music only after >= 1.5 s of continuous speech -> MusicEnd (hysteresis, P11)
  - LongSilence once per segment when silence after SpeechEnd reaches 1.5 s (API-8)
Pure silence (μ-law 0xFF) is neither speech nor music. DTMF tones are not speech.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class SpeechStart:
    t: float


@dataclass
class SpeechHead:
    t: float
    t_start: float
    pcm: np.ndarray = field(repr=False)


@dataclass
class SpeechEnd:
    t: float            # time the segment was closed (end of speech + 700 ms)
    t_start: float
    t_speech_end: float
    pcm: np.ndarray = field(repr=False)

    @property
    def duration_s(self) -> float:
        return self.t_speech_end - self.t_start


@dataclass
class LongSilence:
    t: float


@dataclass
class MusicStart:
    t: float


@dataclass
class MusicEnd:
    t: float


AudioEvent = SpeechStart | SpeechHead | SpeechEnd | LongSilence | MusicStart | MusicEnd


class AudioAnalyzer:
    def __init__(self, sample_rate: int = 8000) -> None:
        raise NotImplementedError

    @property
    def t(self) -> float:
        """Audio time of the end of the last pushed frame."""
        raise NotImplementedError

    @property
    def in_music(self) -> bool:
        raise NotImplementedError

    @property
    def in_speech(self) -> bool:
        raise NotImplementedError

    def push(self, frame: np.ndarray) -> list[AudioEvent]:
        raise NotImplementedError
