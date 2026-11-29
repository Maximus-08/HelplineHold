"""API-8 human detector."""
from __future__ import annotations

import logging

import pytest

from test_core_helpers import ivr_captions, tree
from app.detectors.human import POSSIBLE_THRESHOLD, is_question_like, score_human

GREETINGS = [tree(t)["clips"]["agent_greeting"]["caption"] for t in ("airline_refund", "credit_card")]


@pytest.mark.parametrize("text", GREETINGS)
@pytest.mark.parametrize("silence", [False, True])
def test_agent_greetings_handoff(text, silence):
    s = score_human(text=text, matched_known_fingerprint=False, preceded_by_hold=True,
                    question_then_silence=silence)
    assert s.decision == "handoff" and s.score >= 0.7, s
    assert any("greeting" in r for r in s.reasons)


@pytest.mark.parametrize("key", sorted(ivr_captions()), ids=lambda k: "/".join(k))
def test_machine_captions_stay_below_possible(key):
    text = ivr_captions()[key]
    for q in (False, True):
        s = score_human(text=text, matched_known_fingerprint=False, preceded_by_hold=True,
                        question_then_silence=q)
        assert s.score < 0.4 and s.decision == "none", (key, s)


def test_weights_and_decision_bands():
    s = score_human(text=None, matched_known_fingerprint=True, preceded_by_hold=False, question_then_silence=False)
    assert s.score == 0 and s.decision == "none"
    s = score_human(text="Ji boliye?", matched_known_fingerprint=False, preceded_by_hold=True,
                    question_then_silence=False)
    assert s.score == pytest.approx(0.5) and s.decision == "possible"
    s = score_human(text="Hello?", matched_known_fingerprint=False, preceded_by_hold=True,
                    question_then_silence=True)
    assert s.score == pytest.approx(1.0) and s.decision == "handoff"
    assert len(s.reasons) == 4


def test_known_fingerprint_greeting_recording_is_only_possible():
    """P7: a recorded 'Namaste...' we have heard before loses the +0.3 new-audio credit."""
    s = score_human(text=GREETINGS[0], matched_known_fingerprint=True, preceded_by_hold=True,
                    question_then_silence=False)
    assert s.decision == "possible"


def test_reasons_logged(caplog):
    caplog.set_level(logging.INFO, logger="human")
    score_human(text=GREETINGS[1], matched_known_fingerprint=False, preceded_by_hold=True,
                question_then_silence=True)
    assert "decision=handoff" in caplog.text and "greeting" in caplog.text


@pytest.mark.parametrize("text,q", [
    ("Main aapki kya madad kar sakti hoon?", True), ("main aapki kya madad kar sakta hoon", True),
    ("How may I help you today", True), ("Kya main aapki aur koi madad kar sakti hoon", True),
    ("Kripya line par bane rahein.", False), ("Refund ke liye 3 dabayein.", False), ("", False), (None, False),
])
def test_is_question_like(text, q):
    assert is_question_like(text) is q


def test_untranscribed_segment_after_hold_is_not_a_possible_human():
    # A short scrap of hold music classified as speech arrives with no caption/transcript.
    hs = score_human(text=None, matched_known_fingerprint=False, preceded_by_hold=True,
                     question_then_silence=True)
    assert hs.score < POSSIBLE_THRESHOLD and hs.decision == "none", hs
    hs = score_human(text="   ", matched_known_fingerprint=False, preceded_by_hold=True,
                     question_then_silence=False)
    assert hs.decision == "none", hs
