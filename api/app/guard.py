"""DTMF guard (API-10, SPEC §7). Owner: api-core.

Sits in the provider wrapper, *below* all decision logic, so no chooser/LLM bug can send
credentials. Every DTMF the system sends goes through GuardedProvider.send_dtmf.

Automation (source="automation") may send:
  - at most 2 characters per prompt (cumulative since the last on_new_prompt()),
  - only characters from 0-9*#,
  - only while get_state() is NAVIGATING or HOLD,
  - only digits that appeared as options in the current prompt (get_prompt_options()).
Anything else raises DtmfGuardError and is logged *without the digits* (length + reason only).

User input (source="user", from AUTH_WALL / TAKEOVER / HANDOFF keypad) bypasses the rules
above except the charset check, and is never logged.
"""
from __future__ import annotations

import logging
from typing import Any, Callable, Literal, Protocol

log = logging.getLogger("guard")

AUTOMATION_STATES = frozenset({"NAVIGATING", "HOLD"})
MAX_AUTOMATED_PER_PROMPT = 2
ALLOWED_CHARS = frozenset("0123456789*#")


class DtmfGuardError(Exception):
    pass


class _DtmfSink(Protocol):
    async def send_dtmf(self, call: Any, digits: str) -> None: ...


class GuardedProvider:
    def __init__(self, provider: _DtmfSink, get_state: Callable[[], str],
                 get_prompt_options: Callable[[], set[str]]) -> None:
        raise NotImplementedError

    def on_new_prompt(self) -> None:
        """Reset the per-prompt counter. The session calls this at every new IVR prompt."""
        raise NotImplementedError

    async def send_dtmf(self, call: Any, digits: str, *,
                        source: Literal["automation", "user"]) -> None:
        raise NotImplementedError
