"""Menu loop detector (API-5). Owner: api-core.

Prompt fingerprint = normalised transcript (lowercase, digits -> '#', punctuation stripped,
whitespace collapsed), hashed. visit() returns how many times this prompt has now been seen in the call.
Session policy: 2nd visit -> chooser(prefer_fallback=True); 3rd visit -> TAKEOVER requested.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata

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
    def __init__(self) -> None:
        self._counts: dict[str, int] = {}

    def visit(self, text: str) -> int:
        k = prompt_fingerprint(text)
        self._counts[k] = self._counts.get(k, 0) + 1
        return self._counts[k]
