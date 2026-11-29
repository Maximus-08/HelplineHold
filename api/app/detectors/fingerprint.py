"""Audio fingerprints + repeat-announcement filter (API-7, P10). Owner: api-core.

fingerprint(pcm): first 1.5 s -> 40-band log-mel matrix (normalised). Cosine similarity >= 0.9
against a stored fingerprint = repeat: no STT, no LLM, no state change (the cost-saving claim).
The store also answers "have we heard this segment before?" for the human detector (API-8).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

REPEAT_THRESHOLD = 0.9
HEAD_SECONDS = 1.5
N_MELS = 40
WIN_S = 0.025
HOP_S = 0.010
N_FFT = 256
FMIN, FMAX = 80.0, 3800.0
MAX_SHIFT_FRAMES = 6        # +-60 ms alignment search between two fingerprints
MIN_OVERLAP_FRAMES = 40     # 0.4 s; shorter overlaps never match
ONSET_REL = 0.05            # leading-silence trim: first 10 ms block above 5 % of peak RMS


@dataclass
class Match:
    matched: bool
    similarity: float
    key: int | None          # id of the stored entry that matched
    label: str | None        # whatever was stored with it (e.g. the caption text)


_MEL_CACHE: dict[int, np.ndarray] = {}


def _hz_to_mel(f: np.ndarray | float) -> np.ndarray:
    return 2595.0 * np.log10(1.0 + np.asarray(f) / 700.0)


def _mel_to_hz(m: np.ndarray) -> np.ndarray:
    return 700.0 * (10 ** (m / 2595.0) - 1.0)


def _mel_bank(sr: int) -> np.ndarray:
    if sr in _MEL_CACHE:
        return _MEL_CACHE[sr]
    fmax = min(FMAX, sr / 2 - 100)
    mels = np.linspace(_hz_to_mel(FMIN), _hz_to_mel(fmax), N_MELS + 2)
    hz = _mel_to_hz(mels)
    bins = np.fft.rfftfreq(N_FFT, 1.0 / sr)
    bank = np.zeros((N_MELS, len(bins)))
    for i in range(N_MELS):
        lo, c, hi = hz[i], hz[i + 1], hz[i + 2]
        up = (bins - lo) / max(c - lo, 1e-9)
        down = (hi - bins) / max(hi - c, 1e-9)
        bank[i] = np.clip(np.minimum(up, down), 0, None)
    _MEL_CACHE[sr] = bank
    return bank


def _trim_leading_silence(x: np.ndarray, sr: int) -> np.ndarray:
    blk = max(1, sr // 100)
    n = len(x) // blk
    if n == 0:
        return x
    rms = np.sqrt(np.mean(x[: n * blk].reshape(n, blk) ** 2, axis=1))
    peak = float(rms.max())
    if peak <= 0:
        return x[:0]
    idx = int(np.argmax(rms >= ONSET_REL * peak))
    return x[idx * blk:]


def fingerprint(pcm: np.ndarray, sample_rate: int = 8000) -> np.ndarray:
    """(frames, 40) float32 matrix: log-mel of the first HEAD_SECONDS after the speech onset,
    per-band mean removed and globally variance-normalised. Empty (0, 40) for silence."""
    x = np.asarray(pcm, dtype=np.float64).ravel() / 32768.0
    x = _trim_leading_silence(x, sample_rate)
    x = x[: int(HEAD_SECONDS * sample_rate)]
    win = int(WIN_S * sample_rate)
    hop = int(HOP_S * sample_rate)
    if len(x) < win:
        return np.zeros((0, N_MELS), dtype=np.float32)
    x = np.append(x[0], x[1:] - 0.97 * x[:-1])      # pre-emphasis
    n_frames = 1 + (len(x) - win) // hop
    idx = np.arange(win)[None, :] + hop * np.arange(n_frames)[:, None]
    frames = x[idx] * np.hamming(win)[None, :]
    spec = np.abs(np.fft.rfft(frames, n=N_FFT, axis=1)) ** 2
    mel = np.log(spec @ _mel_bank(sample_rate).T + 1e-8)
    mel -= mel.mean(axis=0, keepdims=True)
    sd = mel.std()
    if sd > 1e-9:
        mel /= sd
    return mel.astype(np.float32)


def similarity(a: np.ndarray, b: np.ndarray, max_shift: int = MAX_SHIFT_FRAMES) -> float:
    """Best cosine similarity over time shifts of +-max_shift frames (overlap region only)."""
    if len(a) == 0 or len(b) == 0:
        return 0.0
    best = -1.0
    for sh in range(-max_shift, max_shift + 1):
        if sh >= 0:
            x, y = a[sh:], b
        else:
            x, y = a, b[-sh:]
        n = min(len(x), len(y))
        if n < MIN_OVERLAP_FRAMES:
            continue
        u, v = x[:n].ravel(), y[:n].ravel()
        den = float(np.linalg.norm(u) * np.linalg.norm(v))
        if den <= 0:
            continue
        best = max(best, float(np.dot(u, v) / den))
    return max(best, 0.0)


class FingerprintStore:
    def __init__(self, threshold: float = REPEAT_THRESHOLD) -> None:
        self.threshold = threshold
        self._items: list[tuple[np.ndarray, str | None]] = []

    def __len__(self) -> int:
        return len(self._items)

    def match(self, pcm: np.ndarray) -> Match:
        return self.match_fp(fingerprint(pcm))

    def match_fp(self, fp: np.ndarray) -> Match:
        best_sim, best_key = 0.0, None
        for key, (other, _) in enumerate(self._items):
            sim = similarity(fp, other)
            if sim > best_sim:
                best_sim, best_key = sim, key
        if best_key is not None and best_sim >= self.threshold:
            return Match(True, round(best_sim, 4), best_key, self._items[best_key][1])
        return Match(False, round(best_sim, 4), None, None)

    def add(self, pcm: np.ndarray, label: str | None = None) -> int:
        return self.add_fp(fingerprint(pcm), label)

    def add_fp(self, fp: np.ndarray, label: str | None = None) -> int:
        self._items.append((fp, label))
        return len(self._items) - 1
