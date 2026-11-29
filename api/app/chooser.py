"""Menu option chooser (API-3). Owner: api-core.

(prompt_text, goal synonyms, language) -> PRESS digit | WAIT | AGENT_FALLBACK | ASK_USER.
Deterministic. Caption grammar: docs/CONTRACTS.md §6 ("<label> ke liye <d> dabayein",
"For <label>, press <d>", digits or the words star/hash).

Policy (the product's job is to reach a *human about the goal*):
  - language menus: pick the option whose label names the user's language (default Hindi);
  - score each option: goal-domain match (label vs goal synonyms) weight 1.0,
    agent/executive match weight 0.6; a label with both wins (e.g. "refund ke baare mein
    executive se baat"); ties -> first listed;
  - nothing scores -> AGENT_FALLBACK if an agent/0/9/"other" option exists, else ASK_USER;
  - prompt with no options (a message) -> WAIT;
  - `avoid_digits` lets the loop detector force a different choice; `prefer_fallback=True`
    picks the fallback option (agent / 0 / 9 / anya / other) if one exists.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from rapidfuzz import fuzz

from .textnorm import L, R, fold, normalize


@dataclass(frozen=True)
class MenuOption:
    digit: str     # "0"-"9", "*", "#"
    label: str     # option text as spoken, e.g. "Refund ki jaankari"


@dataclass(frozen=True)
class Choice:
    action: Literal["PRESS", "WAIT", "AGENT_FALLBACK", "ASK_USER"]
    digit: str | None
    option_label: str | None
    reason: str
    score: float = 0.0


GOAL_WEIGHT = 1.0
AGENT_WEIGHT = 0.6
FUZZY_MIN = 88          # rapidfuzz partial_ratio (folded text) counted as a goal hit
AGENT_FALLBACK_DIGITS = ("0", "9")

_DIGIT_WORDS = {
    "star": "*", "hash": "#", "pound": "#", "zero": "0", "shunya": "0", "sunya": "0",
    "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
    "eight": "8", "nine": "9", "ek": "1", "do": "2", "teen": "3", "char": "4", "chaar": "4",
    "paanch": "5", "panch": "5", "chhah": "6", "chhe": "6", "saat": "7", "aath": "8", "nau": "9",
    "एक": "1", "दो": "2", "तीन": "3", "चार": "4", "पांच": "5", "छह": "6", "सात": "7", "आठ": "8",
    "नौ": "9", "शून्य": "0", "स्टार": "*", "हैश": "#",
}
_D = r"(?P<d>[0-9*#]|" + "|".join(sorted(map(re.escape, _DIGIT_WORDS), key=len, reverse=True)) + r")"
_PRESS_VERB = r"(?:dabayein|dabayen|dabaein|dabaen|dabaye|dabaiye|dabao|daba\s?den|दबाएं|दबाएँ|दबाइए|दबाये)"
# Hindi: "<label> ke liye <d> dabayein" (several per sentence allowed).
_HI_OPT = re.compile(
    r"(?P<label>(?:(?!\b(?:ke|के)\s+(?:liye|लिए)\b).)+?)\s+(?:ke|के)\s+(?:liye|लिए)\s+" + _D + R
    + r"(?:\s*" + _PRESS_VERB + r")?", re.IGNORECASE)
# English: "For <label>, press <d>" / "To <label>, press <d>" / "Press <d> for <label>".
_EN_OPT_A = re.compile(r"\b(?:for|to)\s+(?P<label>[^,;]+?),?\s+press\s+" + _D + R, re.IGNORECASE)
_EN_OPT_B = re.compile(r"\bpress\s+" + _D + r"\s+(?:for|to)\s+(?P<label>[^,;.]+)", re.IGNORECASE)
_SENTENCE_SPLIT = re.compile(r"[.!?।॥\n]+")
_LEAD_CONJ = re.compile(r"^(?:aur|ya|and|or|tatha|एवं|और|या)\s+", re.IGNORECASE)
_PRESS_ANY = re.compile(_PRESS_VERB + r"|\bpress\b", re.IGNORECASE)


def _digit(tok: str) -> str:
    tok = tok.lower()
    return tok if tok in "0123456789*#" and len(tok) == 1 else _DIGIT_WORDS.get(tok, "")


def parse_menu(prompt_text: str) -> list[MenuOption]:
    """Options in spoken order, first occurrence of each digit wins. A sentence only yields
    options if it contains a press verb (dabayein / press), so "X ke liye kripya website
    dekhein" is not an option."""
    out: list[MenuOption] = []
    seen: set[str] = set()
    for sent in _SENTENCE_SPLIT.split(prompt_text or ""):
        if not _PRESS_ANY.search(sent):
            continue
        found: list[tuple[int, str, str]] = []
        for rx in (_EN_OPT_A, _EN_OPT_B):
            for m in rx.finditer(sent):
                found.append((m.start(), m.group("d"), m.group("label")))
        if not found:
            for clause in re.split(r"[,;]", sent):
                for m in _HI_OPT.finditer(clause):
                    found.append((sent.find(clause) + m.start(), m.group("d"), m.group("label")))
        for _, d, label in sorted(found, key=lambda x: x[0]):
            dg = _digit(d)
            label = _LEAD_CONJ.sub("", label.strip(" ,;:-")).strip()
            if dg and label and dg not in seen:
                seen.add(dg)
                out.append(MenuOption(dg, label))
    return out


# --- label classification ------------------------------------------------------------------
_LANG_WORDS = {
    "hi": r"hindi|हिंदी|हिन्दी",
    "en": r"english|angrezi|angreji|अंग्रेजी|इंग्लिश",
    "other": r"tamil|telugu|kannada|malayalam|marathi|bengali|bangla|gujarati|punjabi|odia|assamese",
}
_LANG_RES = {k: re.compile(L + "(?:" + v + ")" + R) for k, v in _LANG_WORDS.items()}
_AGENT_RE = re.compile(L + r"(?:executive|executives|agent|agents|customer\s?care|representative|adhikari"
                       r"|pratinidhi|operator|baat\s?kar\w*|speak\s?to|talk\s?to|एग्जीक्यूटिव|प्रतिनिधि"
                       r"|अधिकारी|बात\s?कर\w*)" + R)
_OTHER_RE = re.compile(L + r"(?:anya|other|others|more\s?options|aur\s?jaankari|अन्य)" + R)
_BACK_RE = re.compile(L + r"(?:pichhle|pichle|previous|mukhya|main\s?menu|repeat|dohraane|दोबारा)" + R)


def _lang_of(label: str) -> str | None:
    n = normalize(label)
    for k, rx in _LANG_RES.items():
        if rx.search(n):
            return k
    return None


def _is_language_menu(opts: list[MenuOption]) -> bool:
    langs = [_lang_of(o.label) for o in opts]
    return sum(1 for x in langs if x) >= max(2, (len(opts) + 1) // 2)


def _goal_score(label: str, synonyms_n: list[tuple[str, str]]) -> tuple[float, str | None]:
    """Best goal hit: exact phrase (word-bounded) on normalised or folded text -> 1.0;
    else rapidfuzz partial_ratio on folded text >= FUZZY_MIN -> ratio/100 (typos)."""
    ln, lf = normalize(label), fold(label)
    best, best_syn = 0.0, None
    for sn, sf in synonyms_n:
        if not sn:
            continue
        if re.search(L + re.escape(sn) + R, ln) or (sf and re.search(L + re.escape(sf) + R, lf)):
            return 1.0, sn
        if len(sf) >= 4:
            r = fuzz.partial_ratio(sf, lf)
            if r >= FUZZY_MIN and r / 100 > best:
                best, best_syn = r / 100, sn
    return best, best_syn


def _fallback_option(opts: list[MenuOption], avoid: frozenset[str]) -> MenuOption | None:
    cands = [o for o in opts if o.digit not in avoid and not _BACK_RE.search(normalize(o.label))]
    for pred in (lambda o: bool(_AGENT_RE.search(normalize(o.label))),
                 lambda o: bool(_OTHER_RE.search(normalize(o.label))),
                 lambda o: o.digit == "0",
                 lambda o: o.digit == "9"):
        for o in cands:
            if pred(o):
                return o
    return None


def choose_option(prompt_text: str, goal_synonyms: list[str], *, language: str = "hi",
                  avoid_digits: frozenset[str] = frozenset(),
                  prefer_fallback: bool = False) -> Choice:
    """AGENT_FALLBACK carries the digit to press (the fallback option); ASK_USER has none."""
    opts = parse_menu(prompt_text)
    if not opts:
        return Choice("WAIT", None, None, "no options in prompt")
    avoid = frozenset(avoid_digits)
    usable = [o for o in opts if o.digit not in avoid]
    if not usable:
        return Choice("ASK_USER", None, None, "every option already tried")

    if _is_language_menu(opts):
        want = "en" if (language or "hi").lower().startswith("en") else "hi"
        for o in usable:
            if _lang_of(o.label) == want:
                return Choice("PRESS", o.digit, o.label, f"language menu: {want}", 1.0)
        for o in usable:
            if _lang_of(o.label) == "hi":
                return Choice("PRESS", o.digit, o.label, "language menu: default Hindi", 1.0)

    if prefer_fallback:
        fb = _fallback_option(opts, avoid)
        if fb:
            return Choice("AGENT_FALLBACK", fb.digit, fb.label, "fallback requested (repeat prompt)", AGENT_WEIGHT)

    syn = [(normalize(s), fold(s)) for s in goal_synonyms or []]
    best: tuple[float, MenuOption, str] | None = None
    for o in usable:
        g, gsyn = _goal_score(o.label, syn)
        a = 1.0 if _AGENT_RE.search(normalize(o.label)) else 0.0
        score = GOAL_WEIGHT * g + AGENT_WEIGHT * a
        if score <= 0:
            continue
        why = []
        if g:
            why.append(f"goal match '{gsyn}'")
        if a:
            why.append("reaches an executive")
        if best is None or score > best[0] + 1e-9:   # ties -> first listed
            best = (score, o, " + ".join(why))
    if best is not None and best[0] >= GOAL_WEIGHT * (FUZZY_MIN / 100):
        return Choice("PRESS", best[1].digit, best[1].label, best[2], round(best[0], 3))
    fb = _fallback_option(opts, avoid)
    if fb:
        return Choice("AGENT_FALLBACK", fb.digit, fb.label, "no option matches the goal; fallback", AGENT_WEIGHT)
    if best is not None:
        return Choice("PRESS", best[1].digit, best[1].label, best[2], round(best[0], 3))
    return Choice("ASK_USER", None, None, "no option matches the goal and no fallback option")
