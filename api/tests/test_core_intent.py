"""API-2 rule intent parser on the fixture set (>= 40 phrasings, >= 90 % top-1)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import test_core_helpers  # noqa: F401  (puts api/ on sys.path)
from app.directory import load_directory
from app.intent import PICK_THRESHOLD, IntentCandidate, RuleIntentParser

CASES = json.loads((Path(__file__).resolve().parent / "fixtures" / "intents.json").read_text(encoding="utf-8"))["cases"]
PARSER = RuleIntentParser(load_directory())
LABELLED = [c for c in CASES if "helpline" in c]


def test_fixture_size_and_coverage():
    assert len(LABELLED) >= 40
    assert {c["helpline"] for c in LABELLED} == {h.id for h in load_directory().helplines}


def test_top1_accuracy_at_least_90pct():
    hits = 0
    misses = []
    for c in LABELLED:
        r = PARSER.parse(c["text"])
        ok = bool(r) and (r[0].helpline_id, r[0].goal) == (c["helpline"], c["goal"])
        hits += ok
        if not ok:
            misses.append((c["text"], [(x.helpline_id, x.goal, x.confidence) for x in r]))
    assert hits / len(LABELLED) >= 0.9, misses


@pytest.mark.parametrize("case", [c for c in CASES if c["clear"]], ids=lambda c: c["text"][:40])
def test_clear_requests_confident(case):
    r = PARSER.parse(case["text"])
    assert r and r[0].confidence >= PICK_THRESHOLD, [(x.helpline_id, x.goal, x.confidence) for x in r]


@pytest.mark.parametrize("case", [c for c in CASES if not c["clear"]], ids=lambda c: c["text"][:40])
def test_vague_requests_not_confident(case):
    r = PARSER.parse(case["text"])
    assert not r or r[0].confidence < PICK_THRESHOLD


def test_helpline_clear_goal_unclear_defaults_to_first_goal():
    r = PARSER.parse("credit card")
    assert r[0].helpline_id == "credit_card_demo" and r[0].goal == "card_dispute"
    assert r[0].confidence < PICK_THRESHOLD


def test_output_shape():
    r = PARSER.parse("PF ka paisa nikalna hai")
    assert 1 <= len(r) <= 3
    assert all(isinstance(c, IntentCandidate) and 0 <= c.confidence <= 1 for c in r)
    assert [c.confidence for c in r] == sorted((c.confidence for c in r), reverse=True)
    assert r[0].matched
    assert PARSER.parse("") == [] and PARSER.parse("   ") == []


def test_transliteration_tolerance():
    for t in ("PF ka pesa nikalna hai", "PF ki nikaasi", "pf ke paise nikalne hai"):
        r = PARSER.parse(t)
        assert (r[0].helpline_id, r[0].goal) == ("pf_transfer_demo", "pf_withdrawal"), t
