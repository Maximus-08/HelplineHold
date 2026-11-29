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
        self._provider = provider
        self._get_state = get_state
        self._get_prompt_options = get_prompt_options
        self._sent_this_prompt = 0
        self.rejected = 0   # count of refused automated sends (for tests / metrics)

    @property
    def provider(self) -> _DtmfSink:
        return self._provider

    @property
    def sent_this_prompt(self) -> int:
        return self._sent_this_prompt

    def on_new_prompt(self) -> None:
        """Reset the per-prompt counter. The session calls this at every new IVR prompt."""
        self._sent_this_prompt = 0

    def _reject(self, reason: str, n: int, state: str) -> None:
        self.rejected += 1
        # Never log the digits themselves: only length, state and the reason.
        log.warning("dtmf guard rejected automated send: reason=%s len=%d state=%s", reason, n, state)
        raise DtmfGuardError(reason)

    def check_automation(self, digits: str) -> None:
        """Raise DtmfGuardError if automation may not send `digits` right now. No side effects
        on success (the counter moves only when the send actually happens)."""
        state = str(self._get_state())
        n = len(digits) if isinstance(digits, str) else 0
        if not isinstance(digits, str) or not digits:
            self._reject("empty", n, state)
        if any(c not in ALLOWED_CHARS for c in digits):
            self._reject("charset", n, state)
        if state not in AUTOMATION_STATES:
            self._reject("state", n, state)
        if self._sent_this_prompt + n > MAX_AUTOMATED_PER_PROMPT:
            self._reject("per_prompt_limit", n, state)
        try:
            options = {str(o) for o in (self._get_prompt_options() or set())}
        except Exception:  # noqa: BLE001 - fail closed
            options = set()
        if any(c not in options for c in digits):
            self._reject("not_an_option", n, state)

    async def send_dtmf(self, call: Any, digits: str, *,
                        source: Literal["automation", "user"]) -> None:
        if source == "user":
            if not isinstance(digits, str) or not digits or any(c not in ALLOWED_CHARS for c in digits):
                # Charset is the only rule for user input. Log nothing about the content.
                raise DtmfGuardError("charset")
            await self._provider.send_dtmf(call, digits)
            return
        if source != "automation":
            self._reject("unknown_source", len(digits) if isinstance(digits, str) else 0,
                         str(self._get_state()))
        self.check_automation(digits)
        # Count before awaiting so two concurrent sends cannot both pass the limit.
        self._sent_this_prompt += len(digits)
        await self._provider.send_dtmf(call, digits)
