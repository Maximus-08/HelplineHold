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


@dataclass
class Match:
    matched: bool
    similarity: float
    key: int | None          # id of the stored entry that matched
    label: str | None        # whatever was stored with it (e.g. the caption text)


def fingerprint(pcm: np.ndarray, sample_rate: int = 8000) -> np.ndarray:
    raise NotImplementedError


class FingerprintStore:
    def __init__(self, threshold: float = REPEAT_THRESHOLD) -> None:
        raise NotImplementedError

    def match(self, pcm: np.ndarray) -> Match:
        raise NotImplementedError

    def add(self, pcm: np.ndarray, label: str | None = None) -> int:
        raise NotImplementedError
