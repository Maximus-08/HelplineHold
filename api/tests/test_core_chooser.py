"""API-3 menu option chooser on the real sandbox tree captions."""
from __future__ import annotations

import time

import pytest

from test_core_helpers import TREE_NAMES, all_captions, node_prompts, tree
from app.chooser import Choice, MenuOption, choose_option, parse_menu
from app.directory import load_directory

DIRECTORY = load_directory()
SYN = {(h.sandbox_tree, g.id): g.synonyms for h in DIRECTORY.helplines for g in h.goals}
CAP = all_captions()

EXPECTED = [
    ("airline_refund", "refund_status", "welcome", "1"),
    ("airline_refund", "refund_status", "main", "3"),
    ("airline_refund", "refund_status", "refund_menu", "2"),
    ("airline_refund", "cancel_booking", "main", "2"),
    ("airline_refund", "cancel_booking", "cancel_menu", "2"),
    ("airline_refund", "talk_to_agent", "main", "9"),
    ("pf_transfer", "pf_transfer", "welcome", "1"),
    ("pf_transfer", "pf_transfer", "main", "2"),
    ("pf_transfer", "pf_transfer", "transfer_menu", "1"),
    ("credit_card", "card_dispute", "welcome", "1"),
    ("credit_card", "card_dispute", "main", "3"),
    ("credit_card", "card_dispute", "dispute_menu", "1"),
    ("credit_card", "card_block", "main", "2"),
]


@pytest.mark.parametrize("tree_id,goal,clip,digit", EXPECTED)
def test_expected_choices(tree_id, goal, clip, digit):
    c = choose_option(CAP[(tree_id, clip)], SYN[(tree_id, goal)])
    assert c.action == "PRESS" and c.digit == digit, c
    assert c.option_label and c.reason


def test_pf_main_prefer_fallback_presses_0():
    c = choose_option(CAP[("pf_transfer", "main")], SYN[("pf_transfer", "pf_transfer")], prefer_fallback=True)
    assert c.digit == "0" and c.action in ("AGENT_FALLBACK", "PRESS"), c


@pytest.mark.parametrize("tree_id", TREE_NAMES)
def test_messages_wait(tree_id):
    t = tree(tree_id)
    for cid in node_prompts(tree_id, "message") | node_prompts(tree_id, "input"):
        assert choose_option(t["clips"][cid]["caption"], ["refund"]).action == "WAIT", cid
    for cid in ("invalid_option", "no_input_goodbye"):
        assert choose_option(CAP[("common", cid)], ["refund"]).action == "WAIT"


@pytest.mark.parametrize("tree_id", TREE_NAMES)
def test_parse_menu_matches_tree_options(tree_id):
    t = tree(tree_id)
    for node in t["nodes"].values():
        if node["type"] == "menu":
            opts = parse_menu(t["clips"][node["prompt"]]["caption"])
            assert [o.digit for o in opts] == list(node["options"]), node["prompt"]


def test_parse_menu_grammar_variants():
    assert parse_menu("For refunds, press 3. To talk to an agent, press 9.") == [
        MenuOption("3", "refunds"), MenuOption("9", "talk to an agent")]
    assert parse_menu("Press 1 for balance. Press star for the previous menu.") == [
        MenuOption("1", "balance"), MenuOption("*", "the previous menu")]
    assert [o.digit for o in parse_menu("Hindi ke liye ek dabayein, English ke liye do dabayein.")] == ["1", "2"]
    assert [o.digit for o in parse_menu("Pichhle menu ke liye hash dabayein")] == ["#"]
    assert parse_menu("Nayi booking ke liye kripya hamari website ya app ka upyog karein.") == []


def test_english_language_choice():
    c = choose_option(CAP[("airline_refund", "welcome")], ["refund"], language="en")
    assert c.digit == "2"


def test_avoid_digits_forces_different_choice():
    cap, syn = CAP[("pf_transfer", "transfer_menu")], SYN[("pf_transfer", "pf_transfer")]
    assert choose_option(cap, syn, avoid_digits=frozenset({"1"})).digit == "2"
    assert choose_option(cap, syn, avoid_digits=frozenset({"1", "2"})).action == "ASK_USER"


def test_no_match_falls_back_or_asks():
    c = choose_option(CAP[("pf_transfer", "main")], ["insurance claim"])
    assert c.action == "AGENT_FALLBACK" and c.digit == "0"
    c = choose_option("Visa ke liye 1 dabayein. Passport ke liye 2 dabayein.", ["refund"])
    assert c == Choice("ASK_USER", None, None, c.reason)


def test_deterministic_and_fast():
    cases = [(CAP[(t, cl)], SYN[(t, g)]) for t, g, cl, _ in EXPECTED]
    first = [choose_option(c, s) for c, s in cases]
    t0 = time.perf_counter()
    n = 0
    for _ in range(20):
        for (c, s), f in zip(cases, first):
            assert choose_option(c, s) == f
            n += 1
    per_call_ms = (time.perf_counter() - t0) / n * 1000
    assert per_call_ms < 5, per_call_ms
