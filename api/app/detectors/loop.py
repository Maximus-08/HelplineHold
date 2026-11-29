"""Menu loop detector (API-5). Owner: api-core.

Prompt fingerprint = normalised transcript (lowercase, digits -> '#', punctuation stripped,
whitespace collapsed), hashed; in Live STT mode also merge prompts with rapidfuzz ratio >= 90.
visit() returns how many times this prompt has now been seen in the call.
Session policy: 2nd visit -> chooser(prefer_fallback=True); 3rd visit -> TAKEOVER requested.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata

from rapidfuzz import fuzz

FUZZY_RATIO = 90
_DIGIT_RE = re.compile(r"\d+")
_PUNCT_RE = re.compile(r"[^\w\s#]", re.UNICODE)
_WS_RE = re.compile(r"\s+")


def normalize_prompt(text: str) -> str:
    """Lowercase, digit runs -> '#', punctuation stripped, whitespace collapsed."""
    t = unicodedata.normalize("NFC", text or "").lower()
    # Devanagari digits are \d too, so they also become '#'.
    t = _DIGIT_RE.sub("#", t)
    t = _PUNCT_RE.sub(" ", t.replace("_", " "))
    return _WS_RE.sub(" ", t).strip()


def prompt_fingerprint(text: str) -> str:
    return hashlib.sha1(normalize_prompt(text).encode("utf-8")).hexdigest()[:16]


class LoopTracker:
    def __init__(self, fuzzy: bool = False) -> None:
        self.fuzzy = fuzzy
        self._counts: dict[str, int] = {}
        self._norm: dict[str, str] = {}   # fingerprint -> normalised text (for fuzzy merge)

    def _key(self, text: str) -> str:
        fp = prompt_fingerprint(text)
        if fp in self._counts or not self.fuzzy:
            return fp
        norm = normalize_prompt(text)
        best, best_r = None, 0.0
        for k, n in self._norm.items():
            r = fuzz.ratio(norm, n)
            if r >= FUZZY_RATIO and r > best_r:
                best, best_r = k, r
        return best or fp

    def visit(self, text: str) -> int:
        k = self._key(text)
        self._counts[k] = self._counts.get(k, 0) + 1
        self._norm.setdefault(k, normalize_prompt(text))
        return self._counts[k]

    def count(self, text: str) -> int:
        return self._counts.get(self._key(text), 0)

    def reset(self) -> None:
        self._counts.clear()
        self._norm.clear()
