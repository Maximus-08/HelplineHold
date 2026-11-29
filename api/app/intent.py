"""Intent parser (API-2). Owner: api-core.

Text (Devanagari, Roman Hindi, English, mixed) -> ranked (helpline_id, goal) candidates.
Offline: alias tables + rapidfuzz + transliteration-tolerant normalisation. No LLM in this
build; IntentParser is the seam where one could be added later (rules stay the fallback).
Fixtures: >= 40 phrasings across the 3 helplines, >= 90 % top-1 (tests/fixtures/intents.json).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from rapidfuzz import fuzz

from .directory import Directory
from .textnorm import fold, normalize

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


# Confidence model (calibrated on tests/fixtures/intents.json):
#   conf = ALIAS_W * alias_hit + GOAL_W * goal_hit * distinct + AGREE_BONUS (both present), capped at 1.
# alias_hit / goal_hit: 1.0 for an exact word-aligned phrase, ratio/100 for a fuzzy one (>= FUZZY_MIN).
# distinct: 1.0 if the synonym names a goal in only one helpline, SHARED_FACTOR if it is shared or generic
# ("executive", "customer care": every helpline has one), so goal-only evidence for those stays < 0.6.
# Helpline clear but goal unclear -> that helpline's first goal at ALIAS_W (< PICK_THRESHOLD).
ALIAS_W = 0.4
GOAL_W = 0.62
AGREE_BONUS = 0.1
SHARED_FACTOR = 0.6
FUZZY_MIN = 85
GENERIC_SYNONYMS = frozenset(map(normalize, [
    "executive", "agent", "customer care", "insaan", "kisi se baat", "baat karni", "human", "representative",
    "complaint", "transaction", "एग्ज़ीक्यूटिव", "कस्टमर केयर", "बात करनी",
]))


@dataclass
class _Phrase:
    raw: str
    norm: str
    folded: str
    ntok: int


def _phrase(raw: str) -> _Phrase:
    n = normalize(raw)
    return _Phrase(raw, n, fold(raw), max(1, len(n.split())))


def _windows(tokens: list[str], k: int) -> list[str]:
    out: list[str] = []
    for size in {max(1, k - 1), k, k + 1}:
        for i in range(0, max(0, len(tokens) - size) + 1):
            out.append(" ".join(tokens[i:i + size]))
            if size > 1:
                out.append("".join(tokens[i:i + size]))   # "paisa wapas" typed as "paisawapas"
    return out


def _join_letters(norm: str) -> str:
    """Join runs of single-letter tokens: "p f ka paisa" -> "pf ka paisa", "u a n" -> "uan"."""
    out: list[str] = []
    run = ""
    for tok in norm.split():
        if len(tok) == 1 and tok.isalpha():
            run += tok
            continue
        if run:
            out.append(run)
            run = ""
        out.append(tok)
    if run:
        out.append(run)
    return " ".join(out)


class _Text:
    def __init__(self, text: str) -> None:
        self.norm = normalize(text)
        self.folded = fold(text)
        self.ntoks = self.norm.split()
        self.ftoks = self.folded.split()
        self._pad_n = f" {self.norm} "
        self._pad_f = f" {self.folded} "
        self._pad_j = f" {_join_letters(self.norm)} "

    def hit(self, p: _Phrase) -> float:
        if not p.norm:
            return 0.0
        if (f" {p.norm} " in self._pad_n or (p.folded and f" {p.folded} " in self._pad_f)
                or f" {p.norm} " in self._pad_j):
            return 1.0
        if len(p.folded.replace(" ", "")) < 5:
            return 0.0
        best = 0.0
        src = self.ftoks if p.folded.isascii() else self.ntoks
        target = p.folded if p.folded.isascii() else p.norm
        for w in _windows(src, p.ntok):
            r = fuzz.ratio(target, w)
            if r > best:
                best = r
        return best / 100 if best >= FUZZY_MIN else 0.0


class RuleIntentParser:
    def __init__(self, directory: Directory) -> None:
        self.directory = directory
        self._aliases: dict[str, list[_Phrase]] = {}
        self._goals: dict[str, list[tuple[str, list[_Phrase]]]] = {}
        owners: dict[str, set[str]] = {}
        for h in directory.helplines:
            # display name words and the helpline id stem count as aliases too
            extra = [h.display_name.split("(")[0].strip()]
            self._aliases[h.id] = [_phrase(a) for a in list(h.aliases) + extra if normalize(a)]
            goals = []
            for g in h.goals:
                phrases = [_phrase(s) for s in list(g.synonyms) + [g.label] if normalize(s)]
                goals.append((g.id, phrases))
                for ph in phrases:
                    owners.setdefault(ph.norm, set()).add(h.id)
            self._goals[h.id] = goals
        self._shared = {k for k, v in owners.items() if len(v) > 1} | set(GENERIC_SYNONYMS)

    def parse(self, text: str) -> list[IntentCandidate]:
        t = _Text(text or "")
        if not t.norm:
            return []
        cands: list[IntentCandidate] = []
        for h in self.directory.helplines:
            a_best, a_match = 0.0, None
            for ph in self._aliases[h.id]:
                v = t.hit(ph)
                if v > a_best:
                    a_best, a_match = v, ph.raw
            goal_rows = []
            for gid, phrases in self._goals[h.id]:
                g_best, g_match, g_eff = 0.0, None, 0.0
                for ph in phrases:
                    v = t.hit(ph)
                    if v <= 0:
                        continue
                    eff = v * (SHARED_FACTOR if ph.norm in self._shared else 1.0)
                    # prefer the more specific (longer) phrase on ties
                    if eff > g_eff + 1e-9 or (abs(eff - g_eff) < 1e-9 and g_match and len(ph.norm) > len(g_match)):
                        g_best, g_match, g_eff = v, ph.raw, eff
                goal_rows.append((gid, g_eff, g_match))
            for idx, (gid, g_eff, g_match) in enumerate(goal_rows):
                if g_eff <= 0 and (a_best <= 0 or idx != 0):
                    continue
                conf = ALIAS_W * a_best + GOAL_W * g_eff + (AGREE_BONUS if a_best > 0 and g_eff > 0 else 0.0)
                matched = [m for m in (a_match if a_best > 0 else None, g_match) if m]
                if g_eff <= 0:
                    conf *= 0.999   # default goal ranks just below a goal with evidence at equal score
                cands.append(IntentCandidate(h.id, gid, round(min(1.0, conf), 3), matched))
        # Within a helpline, a goal with evidence beats the alias-only default (same alias score).
        cands.sort(key=lambda c: (-c.confidence, len(c.matched) == 0))
        return cands[:3]
