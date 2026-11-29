"""Intent parser (API-2). Owner: api-core.

Text (Devanagari, Roman Hindi, English, mixed) -> ranked (helpline_id, goal) candidates.
Offline: alias tables + rapidfuzz + transliteration-tolerant normalisation. No LLM in this
build; IntentParser is the seam where one could be added later (rules stay the fallback).
Fixtures: >= 40 phrasings across the 3 helplines, >= 90 % top-1 (tests/fixtures/intents.json).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from .directory import Directory

PICK_THRESHOLD = 0.6  # below this the UI asks the user to pick from the top 3


@dataclass
class IntentCandidate:
    helpline_id: str
    goal: str
    confidence: float          # 0..1
    matched: list[str] = field(default_factory=list)   # which aliases/synonyms fired (debug/UI)


class IntentParser(Protocol):
    def parse(self, text: str) -> list[IntentCandidate]:
        """Top 3 candidates, sorted by confidence desc. Empty list if nothing matches."""
        ...


class RuleIntentParser:
    def __init__(self, directory: Directory) -> None:
        raise NotImplementedError

    def parse(self, text: str) -> list[IntentCandidate]:
        raise NotImplementedError
