"""Deterministic phrase lexicons (API-9 auth, hold phrases, greeting/IVR cues). Owner: api-core.

All matching is case-insensitive, tolerant of Devanagari, Roman Hindi and English, and of
punctuation/spacing noise. An LLM may *add* an auth detection later but can never clear one.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PhraseMatch:
    matched: bool
    phrase: str | None = None   # the lexicon entry that matched (safe to show in UI)


def detect_auth(text: str) -> PhraseMatch:
    """OTP / PIN / TPIN / MPIN / CVV / card number / 16 digit / expiry / Aadhaar / password /
    date of birth, in Devanagari, Roman Hindi and English. 100 % recall on the 50-phrasing fuzz set."""
    raise NotImplementedError


def detect_hold_phrase(text: str) -> PhraseMatch:
    """"please hold", "stay on the line", "sabhi executives vyast hain", "line par bane rahein",
    "aapki call humare liye mahatvapurn hai", "transfer ki ja rahi hai", ..."""
    raise NotImplementedError


def detect_greeting(text: str) -> PhraseMatch:
    """Human greeting cues (API-8): hello, namaste, my name is, mera naam, main <name> bol rahi/raha
    hoon, how may I help, main aapki kya madad kar sakti/sakta hoon, ..."""
    raise NotImplementedError


def detect_ivr_cue(text: str) -> PhraseMatch:
    """Machine-prompt cues that argue *against* a human: menu grammar (dabayein / press),
    hold phrases, "aapki call ... mahatvapurn", "mukhya menu", "invalid option", ..."""
    raise NotImplementedError


def parse_queue_position(text: str) -> int | None:
    """"You are caller number 5" / "aap line mein 3 number par hain" -> 5 / 3. None if absent."""
    raise NotImplementedError
