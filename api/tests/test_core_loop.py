"""API-5 loop detector."""
from __future__ import annotations

from pathlib import Path

import yaml

import test_core_helpers  # noqa: F401  (puts api/ on sys.path)
from app.detectors.loop import LoopTracker, normalize_prompt, prompt_fingerprint

TREES = Path(__file__).resolve().parents[2] / "sandbox" / "trees"


def _caption(tree: str, clip: str) -> str:
    return yaml.safe_load((TREES / f"{tree}.yaml").read_text())["clips"][clip]["caption"]


def test_normalize_prompt():
    assert normalize_prompt("  You are caller NUMBER 15!  Please, hold. ") == "you are caller number # please hold"
    assert normalize_prompt("Ref 12-34") == "ref # #"


def test_pf_main_three_visits():
    lt = LoopTracker()
    main = _caption("pf_transfer", "main")
    assert [lt.visit(main), lt.visit(main), lt.visit(main)] == [1, 2, 3]
    assert lt.count(main) == 3


def test_digit_and_punctuation_variants_collide():
    lt = LoopTracker()
    assert lt.visit("You are caller number 5.") == 1
    assert lt.visit("you are caller number 4") == 2
    assert prompt_fingerprint("A, b!") == prompt_fingerprint("a b")


def test_different_prompts_do_not_collide():
    lt = LoopTracker()
    caps = {(t, c): _caption(t, c) for t in ("pf_transfer", "airline_refund", "credit_card")
            for c in yaml.safe_load((TREES / f"{t}.yaml").read_text())["clips"]}
    distinct = {normalize_prompt(v) for v in caps.values()}
    for text in distinct:
        assert lt.visit(text) == 1
    # the queue/hold captions shared between trees are the only exact duplicates
    assert len({prompt_fingerprint(v) for v in caps.values()}) == len(distinct)


def test_fuzzy_mode_merges_near_identical():
    exact, fuzzy = LoopTracker(), LoopTracker(fuzzy=True)
    a = "PF balance jaanne ke liye 1 dabayein. PF transfer ya nikasi ke liye 2 dabayein."
    b = "PF balance janne ke liye 1 dabaiye. PF transfer ya nikaasi ke liye 2 dabayein."  # STT noise
    assert exact.visit(a) == 1 and exact.visit(b) == 1
    assert fuzzy.visit(a) == 1 and fuzzy.visit(b) == 2
    assert fuzzy.count(a) == 2
    # clearly different prompts stay apart in fuzzy mode
    assert fuzzy.visit("Transfer claim ki sthiti ke liye 1 dabayein.") == 1
