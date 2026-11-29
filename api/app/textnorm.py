"""Shared text normalisation for the deterministic matchers (lexicon, intent, chooser).

Owner: api-core. Pure functions, no state.

normalize(): NFC, lowercase, Devanagari nukta dropped, chandrabindu -> anusvara, ZW(N)J dropped,
Devanagari digits -> ASCII, every other non-alphanumeric char (incl. danda) -> space, spaces
collapsed. Devanagari and Roman stay as they are (both get indexed by the matchers).
"""
from __future__ import annotations

import re
import unicodedata

_DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_DROP = dict.fromkeys(map(ord, "़‌‍­"), None)  # nukta, ZWNJ, ZWJ, soft hyphen
_NON_WORD = re.compile(r"[^a-z0-9ऀ-ॣ०-ॿ]+")  # keeps Devanagari minus dandas

# Word-boundary helpers that work for Devanagari (Python's \b breaks on matras).
WORD_CHARS = r"a-z0-9ऀ-ॿ"
L = rf"(?<![{WORD_CHARS}])"
R = rf"(?![{WORD_CHARS}])"


def normalize(text: str | None) -> str:
    t = unicodedata.normalize("NFC", text or "")
    t = t.lower().translate(_DEV_DIGITS).translate(_DROP)
    t = t.replace("ँ", "ं")   # chandrabindu -> anusvara
    t = unicodedata.normalize("NFC", t)
    return _NON_WORD.sub(" ", t).strip()


# Light Roman-Hindi spelling folding: common variants collapse to one form so
# "paisa/paise/pesa", "nikasi/nikaasi", "wapas/vapas" compare equal.
_ROMAN_FOLDS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(p), r) for p, r in [
        (r"aa+", "a"), (r"ee+", "i"), (r"oo+", "u"),
        (r"(?<=[a-z])w", "v"), (r"^w", "v"),
        (r"ph", "f"), (r"z", "j"),
        (r"(?<=[^aeiou ])h", ""),       # aspiration: kh->k, bh->b, dh->d, th->t
        (r"([a-z])\1+", r"\1"),         # doubled letters
        (r"(?<=[a-z])(e|ai|ay|ey)$", "a"),  # word-final e/ai ~ a (paise ~ paisa)
    ]
]


def fold_roman_word(w: str) -> str:
    if not w.isascii():
        return w
    for pat, rep in _ROMAN_FOLDS:
        w = pat.sub(rep, w)
    # vowel-length / ai~e~a inside the word: paisa ~ pesa
    w = w.replace("ai", "e")
    return w


def fold(text: str) -> str:
    """normalize() then fold each Roman word. Devanagari words are left untouched."""
    return " ".join(fold_roman_word(w) for w in normalize(text).split())
