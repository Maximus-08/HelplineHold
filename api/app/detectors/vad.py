"""Silero VAD wrapper (ONNX, MIT). Owner: api-core.

Model vendored at api/models/silero_vad.onnx (download once from a pinned silero-vad release,
record URL + SHA-256 in api/models/README.md, commit the file; ~2 MB; no Git LFS).
v5 at 8 kHz takes 256-sample chunks plus 32 samples of context; keep the RNN state between calls.
If the model file is missing or onnxruntime fails, fall back to an energy + spectral-flatness
heuristic and report mode "heuristic" so /api/config can show it.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

import numpy as np

log = logging.getLogger("vad")

MODEL_PATH = Path(os.environ.get("SILERO_VAD_PATH",
                                 Path(__file__).resolve().parents[2] / "models" / "silero_vad.onnx"))
CHUNK_8K = 256       # Silero v5: 256 samples at 8 kHz (512 at 16 kHz)
CONTEXT_8K = 32      # plus 32 samples of left context (64 at 16 kHz)

# Heuristic fallback thresholds
H_FLOOR_DB = -50.0   # below: no speech
H_FULL_DB = -30.0    # at/above: full energy credit
H_FLAT_MAX = 0.45    # spectral flatness above this looks like noise


_SESSIONS: dict[str, object] = {}


def _session(path: str):
    """One shared InferenceSession per model file (run() is thread-safe; the RNN state lives in
    each SpeechProb, so calls never share state). Saves ~50 ms per new call."""
    sess = _SESSIONS.get(path)
    if sess is None:
        import onnxruntime as ort  # noqa: PLC0415
        so = ort.SessionOptions()
        so.intra_op_num_threads = 1
        so.inter_op_num_threads = 1
        so.log_severity_level = 3
        sess = ort.InferenceSession(path, sess_options=so, providers=["CPUExecutionProvider"])
        _SESSIONS[path] = sess
    return sess


class SpeechProb:
    mode: str  # "silero" | "heuristic"

    def __init__(self, sample_rate: int = 8000, model_path: str | Path | None = None,
                 force_heuristic: bool = False) -> None:
        if sample_rate not in (8000, 16000):
            raise ValueError("sample_rate must be 8000 or 16000")
        self.sample_rate = sample_rate
        self.chunk = CHUNK_8K * sample_rate // 8000
        self.context_n = CONTEXT_8K * sample_rate // 8000
        self._sess = None
        self.mode = "heuristic"
        if not force_heuristic:
            path = Path(model_path) if model_path else MODEL_PATH
            try:
                self._sess = _session(str(path))
                self.mode = "silero"
            except Exception as e:  # noqa: BLE001 - missing file, bad wheel, ...
                log.warning("Silero VAD unavailable (%s); using heuristic VAD", type(e).__name__)
                self._sess = None
        self._sr = np.array(sample_rate, dtype=np.int64)
        self.reset()

    def reset(self) -> None:
        self._state = np.zeros((2, 1, 128), dtype=np.float32)
        self._context = np.zeros(self.context_n, dtype=np.float32)
        self._buf = np.zeros(0, dtype=np.float32)
        self._last = 0.0

    @property
    def last(self) -> float:
        return self._last

    def prob(self, chunk: np.ndarray) -> float:
        """Speech probability 0..1 for the next chunk of int16 audio (any length; buffer internally).
        Returns the probability of the most recent complete model window (the previous value if
        this call did not complete a window)."""
        x = np.asarray(chunk, dtype=np.float32).ravel() / 32768.0
        self._buf = np.concatenate([self._buf, x]) if self._buf.size else x
        while self._buf.size >= self.chunk:
            win, self._buf = self._buf[: self.chunk], self._buf[self.chunk:]
            self._last = self._infer(win)
        return self._last

    def _infer(self, win: np.ndarray) -> float:
        if self._sess is None:
            return heuristic_prob(win, self.sample_rate)
        inp = np.concatenate([self._context, win])[None, :].astype(np.float32)
        out, self._state = self._sess.run(None, {"input": inp, "state": self._state, "sr": self._sr})
        self._context = win[-self.context_n:]
        return float(out.reshape(-1)[0])


def spectral_flatness(x: np.ndarray) -> float:
    """Geometric / arithmetic mean of the power spectrum (0 tonal .. 1 white noise)."""
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2 + 1e-12
    return float(np.exp(np.mean(np.log(spec))) / np.mean(spec))


def heuristic_prob(x: np.ndarray, sample_rate: int = 8000) -> float:
    """Energy + spectral flatness + speech-band share. Crude: it cannot tell speech from music
    on its own; the analyzer's modulation check does that."""
    rms = float(np.sqrt(np.mean(np.square(x)) + 1e-12))
    db = 20 * np.log10(rms + 1e-12)
    if db < H_FLOOR_DB:
        return 0.0
    energy = min(1.0, (db - H_FLOOR_DB) / (H_FULL_DB - H_FLOOR_DB))
    flat = spectral_flatness(x)
    spec = np.abs(np.fft.rfft(x)) ** 2
    f = np.fft.rfftfreq(len(x), 1.0 / sample_rate)
    band = float(spec[(f >= 200) & (f <= 3400)].sum() / (spec.sum() + 1e-12))
    flat_ok = 1.0 if flat < H_FLAT_MAX else max(0.0, 1 - (flat - H_FLAT_MAX) / 0.3)
    return float(np.clip(energy * flat_ok * band, 0.0, 1.0))
