"""Human detector (API-8, P7). Owner: api-core.

Score, with every reason logged and returned:
  +0.3 segment matches no stored prompt/announcement fingerprint
  +0.3 greeting lexicon (lexicon.detect_greeting)
  +0.2 preceded by HOLD
  +0.2 question-like ending followed by >= 1.5 s silence
  IVR cue (lexicon.detect_ivr_cue: menu grammar, hold phrases) -> score capped at 0.2,
  so no sandbox prompt or announcement can reach the 0.4 "possible" band.
decision: >= 0.7 "handoff", 0.4-0.7 "possible", else "none".
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

HANDOFF_THRESHOLD = 0.7
POSSIBLE_THRESHOLD = 0.4


@dataclass
class HumanScore:
    score: float
    reasons: list[str] = field(default_factory=list)
    decision: Literal["none", "possible", "handoff"] = "none"


def is_question_like(text: str | None) -> bool:
    raise NotImplementedError


def score_human(*, text: str | None, matched_known_fingerprint: bool, preceded_by_hold: bool,
                question_then_silence: bool) -> HumanScore:
    raise NotImplementedError
