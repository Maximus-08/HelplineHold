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

import logging
import re

from dataclasses import dataclass, field
from typing import Literal

from ..lexicon import detect_greeting, detect_ivr_cue
from ..textnorm import L, R, normalize

log = logging.getLogger("human")

W_UNMATCHED = 0.3
W_GREETING = 0.3
W_AFTER_HOLD = 0.2
W_QUESTION_SILENCE = 0.2
IVR_CAP = 0.2
# Speech with no transcript (a scrap of hold music the VAD called speech, line noise) is not
# evidence of a human: cap it below the "possible" band so it can't trigger an alert.
NO_TEXT_CAP = 0.3

HANDOFF_THRESHOLD = 0.7
POSSIBLE_THRESHOLD = 0.4


@dataclass
class HumanScore:
    score: float
    reasons: list[str] = field(default_factory=list)
    decision: Literal["none", "possible", "handoff"] = "none"


_QUESTION_TAIL = re.compile(
    r"(?:kya|kaise|kab|kahan|kaun|kyon|kyun|kitna|bataiye|batayein|boliye|kahiye|farmaiye|"
    r"sakti\s?hoon|sakta\s?hoon|sakte\s?hain|hoon\s?na|hai\s?na|help\s?you|assist\s?you|today|"
    r"क्या|कैसे|बताइए|बोलिए|कहिए|सकती\s?हूं|सकता\s?हूं|सकती\s?हूँ|सकता\s?हूँ)$")
_QUESTION_HEAD = re.compile(L + r"(?:kya|how|what|can|may|could|would|is|are|do|क्या)" + R)


def is_question_like(text: str | None) -> bool:
    """Ends with '?' / '؟', or (for STT without punctuation) the last sentence starts with a
    question word or ends with a typical Hindi/English question tail."""
    if not text or not text.strip():
        return False
    raw = text.strip()
    if raw.endswith(("?", "؟", "?\"", "?'")):
        return True
    last = re.split(r"[.!।]+", raw.rstrip(".!। "))[-1]
    n = normalize(last)
    if not n:
        return False
    return bool(_QUESTION_TAIL.search(n) or _QUESTION_HEAD.match(n))


def _decision(score: float) -> Literal["none", "possible", "handoff"]:
    if score >= HANDOFF_THRESHOLD - 1e-9:
        return "handoff"
    if score >= POSSIBLE_THRESHOLD - 1e-9:
        return "possible"
    return "none"


def score_human(*, text: str | None, matched_known_fingerprint: bool, preceded_by_hold: bool,
                question_then_silence: bool) -> HumanScore:
    score = 0.0
    reasons: list[str] = []
    if not matched_known_fingerprint:
        score += W_UNMATCHED
        reasons.append(f"new audio, matches no stored prompt (+{W_UNMATCHED})")
    else:
        reasons.append("matches a stored prompt/announcement (+0)")
    g = detect_greeting(text or "")
    if g.matched:
        score += W_GREETING
        reasons.append(f"greeting '{g.phrase}' (+{W_GREETING})")
    if preceded_by_hold:
        score += W_AFTER_HOLD
        reasons.append(f"after hold (+{W_AFTER_HOLD})")
    if question_then_silence:
        score += W_QUESTION_SILENCE
        reasons.append(f"question then silence (+{W_QUESTION_SILENCE})")
    cue = detect_ivr_cue(text or "")
    if cue.matched and score > IVR_CAP:
        score = IVR_CAP
        reasons.append(f"IVR cue '{cue.phrase}': capped at {IVR_CAP}")
    elif cue.matched:
        reasons.append(f"IVR cue '{cue.phrase}'")
    if not (text or "").strip() and score > NO_TEXT_CAP:
        score = NO_TEXT_CAP
        reasons.append(f"no words transcribed: capped at {NO_TEXT_CAP}")
    score = round(min(1.0, score), 3)
    hs = HumanScore(score, reasons, _decision(score))
    log.info("human score %.2f decision=%s reasons=%s", hs.score, hs.decision, "; ".join(reasons))
    return hs
