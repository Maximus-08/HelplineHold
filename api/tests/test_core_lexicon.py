"""API-9 auth lexicon, hold / greeting / IVR cue lexicons, queue position."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from test_core_helpers import TREE_NAMES, agent_clip_ids, all_captions, ivr_captions, tree
from app.lexicon import (detect_auth, detect_greeting, detect_hold_phrase, detect_ivr_cue,
                         parse_queue_position)

FIX = Path(__file__).resolve().parent / "fixtures"
AUTH_PHRASES = json.loads((FIX / "auth_phrases.json").read_text(encoding="utf-8"))["phrases"]
CAPTIONS = all_captions()
OTP_CLIPS = {("credit_card", "otp_prompt")}


def test_fuzz_set_size():
    assert len(AUTH_PHRASES) >= 50


@pytest.mark.parametrize("text", AUTH_PHRASES)
def test_auth_recall_100(text):
    m = detect_auth(text)
    assert m.matched, text
    assert m.phrase


@pytest.mark.parametrize("key", sorted(k for k in CAPTIONS if k not in OTP_CLIPS))
def test_auth_no_false_positive_on_tree_captions(key):
    assert not detect_auth(CAPTIONS[key]).matched, CAPTIONS[key]


def test_credit_card_otp_prompt_matches():
    m = detect_auth(CAPTIONS[("credit_card", "otp_prompt")])
    assert m.matched and m.phrase == "OTP"


@pytest.mark.parametrize("text", [
    "Balance jaanne ke liye apne registered mobile se missed call dein.",
    "Kripya apna PNR number bataiye.", "Reference number aapko SMS par mil jayega.",
    "Card block karne ke liye 2 dabayein.", "Card ka balance aur bill jaanne ke liye 1 dabayein.",
    "Shopping ke liye 4 dabayein.", "Dobara koshish karein.", "Pichhle menu ke liye star dabayein.",
])
def test_auth_tricky_negatives(text):
    assert not detect_auth(text).matched


def test_auth_on_devanagari_tts_fields():
    """Live STT may return Devanagari: the tts fields must behave like the captions."""
    for name in TREE_NAMES:
        for cid, c in tree(name)["clips"].items():
            expect = (name, cid) in OTP_CLIPS
            assert detect_auth(c["tts"]).matched == expect, (name, cid, c["tts"])


def test_hold_phrases():
    for name in TREE_NAMES:
        t = tree(name)
        hold_clips = set(t.get("hold", {}).get("announcements", []))
        if "queue_msg" in t["clips"]:
            hold_clips.add("queue_msg")
        menus = {n["prompt"] for n in t["nodes"].values() if n["type"] == "menu"}
        for cid in hold_clips:
            assert detect_hold_phrase(t["clips"][cid]["caption"]).matched, (name, cid)
        for cid in menus:
            assert not detect_hold_phrase(t["clips"][cid]["caption"]).matched, (name, cid)
    assert detect_hold_phrase("Please hold, your call is important to us").matched
    assert detect_hold_phrase("कृपया लाइन पर बने रहें").matched


def test_greetings():
    for name in ("airline_refund", "credit_card"):
        cap = tree(name)["clips"]["agent_greeting"]["caption"]
        assert detect_greeting(cap).matched, cap
    for s in ["Hello, my name is Anjali, how may I help you?", "Mera naam Ravi hai", "नमस्ते, मैं प्रिया बोल रही हूँ"]:
        assert detect_greeting(s).matched


def test_ivr_cue_on_every_machine_caption_not_on_greetings():
    for key, cap in ivr_captions().items():
        assert detect_ivr_cue(cap).matched, (key, cap)
    for name in ("airline_refund", "credit_card"):
        assert not detect_ivr_cue(tree(name)["clips"]["agent_greeting"]["caption"]).matched


def test_ivr_cue_not_on_agent_lines():
    for name in TREE_NAMES:
        for cid in agent_clip_ids(name):
            assert not detect_ivr_cue(tree(name)["clips"][cid]["caption"]).matched, (name, cid)


@pytest.mark.parametrize("text,n", [
    ("You are caller number 5 in the queue.", 5), ("Aap line mein 3 number par hain.", 3),
    ("aap qatar mein teen number par hain", 3), ("Your queue position is 12", 12),
    ("आप कतार में 4 नंबर पर हैं", 4), ("Sabhi executives abhi vyast hain.", None), ("", None),
])
def test_queue_position(text, n):
    assert parse_queue_position(text) == n


def test_empty_and_none_safe():
    for f in (detect_auth, detect_hold_phrase, detect_greeting, detect_ivr_cue):
        assert not f("").matched
        assert not f("   ...  ").matched
