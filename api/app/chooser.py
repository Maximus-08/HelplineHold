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

from dataclasses import dataclass
from typing import Literal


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


def parse_menu(prompt_text: str) -> list[MenuOption]:
    raise NotImplementedError


def choose_option(prompt_text: str, goal_synonyms: list[str], *, language: str = "hi",
                  avoid_digits: frozenset[str] = frozenset(),
                  prefer_fallback: bool = False) -> Choice:
    raise NotImplementedError
