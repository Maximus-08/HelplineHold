"""Silero VAD wrapper (ONNX, MIT). Owner: api-core.

Model vendored at api/models/silero_vad.onnx (download once from a pinned silero-vad release,
record URL + SHA-256 in api/models/README.md, commit the file; ~2 MB; no Git LFS).
v5 at 8 kHz takes 256-sample chunks plus 32 samples of context; keep the RNN state between calls.
If the model file is missing or onnxruntime fails, fall back to an energy + spectral-flatness
heuristic and report mode "heuristic" so /api/config can show it.
"""
from __future__ import annotations

import numpy as np


class SpeechProb:
    mode: str  # "silero" | "heuristic"

    def __init__(self, sample_rate: int = 8000) -> None:
        raise NotImplementedError

    def reset(self) -> None:
        raise NotImplementedError

    def prob(self, chunk: np.ndarray) -> float:
        """Speech probability 0..1 for the next chunk of int16 audio (any length; buffer internally)."""
        raise NotImplementedError
