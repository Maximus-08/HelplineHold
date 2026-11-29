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

from collections import deque

import numpy as np

from .vad import SpeechProb

# ---- detector thresholds (audio time) --------------------------------------------------------
FRAME_SAMPLES = 160
SILENCE_DBFS = -55.0         # frame RMS below this is silence (mu-law 0xFF decodes to 0)
SPEECH_ON = 0.5              # VAD prob to count a frame as speech when idle
SPEECH_OFF = 0.35            # ... and to keep counting it inside a segment (hysteresis)
START_WINDOW = 6             # frames considered for a segment start
START_MIN = 4                # speech frames needed in that window (>= 80 ms of speech)
PREROLL_S = 0.10             # PCM kept before the detected start
END_SILENCE_S = 0.75         # trailing non-speech that closes a segment (API-4: >= 700 ms; 50 ms margin)
TAIL_DB = 45.0               # after the last VAD-speech frame, contiguous frames within this many dB
TAIL_MAX_S = 0.25            # ... of the segment peak (max 250 ms) still count as speech (soft endings)
HEAD_S = 1.5                 # SpeechHead length (API-7)
LONG_SILENCE_S = 1.5         # silence after speech end -> LongSilence (API-8)
MUSIC_P_MAX = 0.3            # music frames: energy above floor and VAD prob below this (API-6)
MUSIC_MIN_S = 5.2            # ... for at least this long -> MusicStart (spec: >= 5 s)
MUSIC_SILENCE_RESET_S = 0.4  # this much silence resets the music run (silence is not music)
MUSIC_EXIT_SPEECH_S = 1.5    # leave music only after this much continuous speech (P11)
MUSIC_EXIT_SILENCE_S = 3.0   # ... or after this much continuous silence (music stopped)
DTMF_SHARE = 0.6             # low+high DTMF Goertzel power share that marks a tone frame
HEURISTIC_MOD_DB = 4.0       # heuristic VAD only: 0.6 s envelope std (dB) below this is not speech
HEURISTIC_BACKDATE_S = 1.0   # heuristic VAD only: max back-dating of a start to the non-silent onset
HEURISTIC_MIN_ENV = 15       # heuristic VAD only: frames of envelope needed before a segment can start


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


_DTMF_LOW = (697, 770, 852, 941)
_DTMF_HIGH = (1209, 1336, 1477, 1633)


def _goertzel_coeffs(freqs: tuple[int, ...], n: int, sr: int) -> np.ndarray:
    k = np.arange(n)
    return np.exp(-2j * np.pi * np.outer(freqs, k) / sr)


class AudioAnalyzer:
    def __init__(self, sample_rate: int = 8000, vad: SpeechProb | None = None) -> None:
        self.sample_rate = sample_rate
        self.vad = vad if vad is not None else SpeechProb(sample_rate)
        self._dtmf_lo = _goertzel_coeffs(_DTMF_LOW, FRAME_SAMPLES, sample_rate)
        self._dtmf_hi = _goertzel_coeffs(_DTMF_HIGH, FRAME_SAMPLES, sample_rate)
        self._frame_s = FRAME_SAMPLES / sample_rate
        self._n = 0                      # frames pushed
        # speech segmentation
        self._recent: deque[tuple[bool, float]] = deque(maxlen=START_WINDOW)   # (speech?, frame start t)
        self._preroll: deque[np.ndarray] = deque(
            maxlen=int(round((PREROLL_S + HEURISTIC_BACKDATE_S) / self._frame_s)) + START_WINDOW)
        self._nonsilent_since: float | None = None   # start of the current non-silent run
        self._in_speech = False
        self._seg_start = 0.0
        self._seg_pcm: list[np.ndarray] = []
        self._last_speech_t = 0.0
        self._head_sent = False
        self._seg_peak_db = -120.0
        self._last_vad_t = 0.0
        self._tail_open = False
        # long silence
        self._ended_at: float | None = None   # t_speech_end of the last closed segment
        self._long_sent = True
        # music
        self._in_music = False
        self._music_run = 0.0
        self._silence_run = 0.0
        # heuristic mode envelope
        self._env_db: deque[float] = deque(maxlen=30)
        self._env_sil = 0
        # last-frame diagnostics
        self.last_prob = 0.0
        self.last_db = -120.0
        self.last_kind = "silence"

    @property
    def t(self) -> float:
        """Audio time of the end of the last pushed frame."""
        return self._n * self._frame_s

    @property
    def in_music(self) -> bool:
        return self._in_music

    @property
    def in_speech(self) -> bool:
        return self._in_speech

    @property
    def vad_mode(self) -> str:
        return self.vad.mode

    def _is_tone(self, x: np.ndarray, energy: float) -> bool:
        if energy <= 0 or len(x) != FRAME_SAMPLES:
            return False
        lo = np.abs(self._dtmf_lo @ x) ** 2
        hi = np.abs(self._dtmf_hi @ x) ** 2
        share = 2.0 * (lo.max() + hi.max()) / (FRAME_SAMPLES * energy)
        return bool(share >= DTMF_SHARE and lo.max() > 0.1 * hi.max() and hi.max() > 0.1 * lo.max())

    def push(self, frame: np.ndarray) -> list[AudioEvent]:
        pcm = np.asarray(frame, dtype=np.int16).ravel()
        x = pcm.astype(np.float64) / 32768.0
        t0 = self.t
        self._n += 1
        t1 = self.t
        events: list[AudioEvent] = []

        energy = float(np.dot(x, x))
        db = 10 * np.log10(energy / max(len(x), 1) + 1e-12)
        silent = db < SILENCE_DBFS
        tone = (not silent) and self._is_tone(x, energy)
        p = self.vad.prob(pcm)
        if self.vad.mode != "silero":
            if silent:
                self._env_sil += 1
                if self._env_sil * self._frame_s >= 0.2:
                    self._env_db.clear()
            else:
                self._env_sil = 0
                self._env_db.append(db)
                # Not enough envelope yet (onset) or a flat envelope (music/tone): not speech.
                if (not self._in_speech and len(self._env_db) < HEURISTIC_MIN_ENV) or \
                        (len(self._env_db) >= HEURISTIC_MIN_ENV and float(np.std(self._env_db)) < HEURISTIC_MOD_DB):
                    p = min(p, 0.2)
        self.last_prob, self.last_db = p, db

        thr = SPEECH_OFF if self._in_speech else SPEECH_ON
        speech = (not silent) and (not tone) and p >= thr
        self.last_kind = "silence" if silent else "tone" if tone else "speech" if speech else "other"

        # ---- speech segmentation ----
        self._preroll.append(pcm)
        if silent:
            self._nonsilent_since = None
        elif self._nonsilent_since is None:
            self._nonsilent_since = t0
        self._recent.append((speech, t0))
        if not self._in_speech:
            if speech and sum(1 for s, _ in self._recent if s) >= START_MIN:
                first_t = next(tt for s, tt in self._recent if s)
                if self.vad.mode != "silero" and self._nonsilent_since is not None:
                    # heuristic VAD starts late (needs envelope): back-date to the onset
                    first_t = max(min(first_t, self._nonsilent_since), first_t - HEURISTIC_BACKDATE_S)
                self._in_speech = True
                self._seg_start = first_t
                self._last_speech_t = t1
                self._last_vad_t = t1
                self._tail_open = True
                self._seg_peak_db = db
                self._head_sent = False
                self._long_sent = True
                self._ended_at = None
                n_pre = int(round((t1 - first_t + PREROLL_S) / self._frame_s))
                self._seg_pcm = list(self._preroll)[-n_pre:]
                events.append(SpeechStart(t=round(first_t, 3)))
        else:
            self._seg_pcm.append(pcm)
            if speech:
                self._last_speech_t = self._last_vad_t = t1
                self._tail_open = True
                self._seg_peak_db = max(self._seg_peak_db, db)
            elif (self._tail_open and not silent and not tone and db >= self._seg_peak_db - TAIL_DB
                  and t1 - self._last_vad_t <= TAIL_MAX_S + 1e-9):
                self._last_speech_t = t1          # soft trailing phoneme / decay
            else:
                self._tail_open = False
            if not self._head_sent and t1 - self._seg_start >= HEAD_S:
                events.append(self._head(t1))
            if t1 - self._last_speech_t >= END_SILENCE_S - 1e-9:
                if not self._head_sent:
                    events.append(self._head(t1))
                seg = np.concatenate(self._seg_pcm) if self._seg_pcm else np.zeros(0, np.int16)
                keep = int(round((self._last_speech_t - self._seg_start + PREROLL_S) * self.sample_rate))
                events.append(SpeechEnd(t=round(t1, 3), t_start=round(self._seg_start, 3),
                                        t_speech_end=round(self._last_speech_t, 3), pcm=seg[:keep]))
                self._in_speech = False
                self._seg_pcm = []
                self._recent.clear()
                self._ended_at = self._last_speech_t
                self._long_sent = False

        if not self._in_speech and not self._long_sent and self._ended_at is not None:
            if t1 - self._ended_at >= LONG_SILENCE_S - 1e-9:
                events.append(LongSilence(t=round(t1, 3)))
                self._long_sent = True

        # ---- music / hold ----
        self._silence_run = self._silence_run + self._frame_s if silent else 0.0
        musicish = (not silent) and (not tone) and p < MUSIC_P_MAX and not self._in_speech
        if self._in_speech:
            self._music_run = 0.0
        elif musicish:
            self._music_run += self._frame_s
        elif silent and self._silence_run >= MUSIC_SILENCE_RESET_S:
            self._music_run = 0.0
        if not self._in_music and self._music_run >= MUSIC_MIN_S - 1e-9:
            self._in_music = True
            events.append(MusicStart(t=round(t1, 3)))
        elif self._in_music:
            if (self._in_speech and t1 - self._seg_start >= MUSIC_EXIT_SPEECH_S - 1e-9) or \
                    self._silence_run >= MUSIC_EXIT_SILENCE_S - 1e-9:
                self._in_music = False
                self._music_run = 0.0
                events.append(MusicEnd(t=round(t1, 3)))
        return events

    def _head(self, t1: float) -> SpeechHead:
        self._head_sent = True
        seg = np.concatenate(self._seg_pcm) if self._seg_pcm else np.zeros(0, np.int16)
        n = int(round((HEAD_S + PREROLL_S) * self.sample_rate))
        return SpeechHead(t=round(t1, 3), t_start=round(self._seg_start, 3), pcm=seg[:n])
