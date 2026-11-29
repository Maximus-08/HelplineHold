"""Menu loop detector (API-5). Owner: api-core.

Prompt fingerprint = normalised transcript (lowercase, digits -> '#', punctuation stripped,
whitespace collapsed), hashed; in Live STT mode also merge prompts with rapidfuzz ratio >= 90.
visit() returns how many times this prompt has now been seen in the call.
Session policy: 2nd visit -> chooser(prefer_fallback=True); 3rd visit -> TAKEOVER requested.
"""
from __future__ import annotations


def normalize_prompt(text: str) -> str:
    raise NotImplementedError


def prompt_fingerprint(text: str) -> str:
    raise NotImplementedError


class LoopTracker:
    def __init__(self, fuzzy: bool = False) -> None:
        raise NotImplementedError

    def visit(self, text: str) -> int:
        raise NotImplementedError

    def count(self, text: str) -> int:
        raise NotImplementedError
