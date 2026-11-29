"""TelephonyProvider interface (SPEC §4). Owner: api-runtime (lead wrote the shape).

Selected by TELEPHONY_PROVIDER; this build ships only `mock` (config.load_settings refuses
anything else).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import AsyncIterator, Callable, Literal, Protocol

import numpy as np

# The only clips the api may ever play into a call (SPEC §7 "no impersonation"), in order.
DISCLOSURE_CLIPS = ("disclosure_hi", "disclosure_en")


@dataclass
class CallHandle:
    call_id: str
    helpline_id: str
    number_id: str
    meta: dict = field(default_factory=dict)


@dataclass
class ProviderEvent:
    kind: Literal["ringing", "answered", "caption", "dropped", "ended", "busy"]
    data: dict = field(default_factory=dict)   # caption: {"text","lang"}; ended: {"reason"}


class TelephonyProvider(Protocol):
    name: str

    async def dial(self, helpline_id: str, number_id: str,
                   scenario: dict | None = None) -> CallHandle: ...             # never a raw number
    async def send_dtmf(self, call: CallHandle, digits: str) -> None: ...      # only via GuardedProvider
    async def play(self, call: CallHandle, clip_id: str) -> None: ...           # pre-rendered clip ids only (§7)
    async def send_audio(self, call: CallHandle, pcm: np.ndarray) -> None: ...  # user mic, HANDOFF/TAKEOVER only
    async def hangup(self, call: CallHandle) -> None: ...
    def stream(self, call: CallHandle) -> AsyncIterator[np.ndarray | ProviderEvent]: ...  # ordered frames + events
    # Drop queued *automated* audio (tones and clips; tones only with tones_only=True).
    # User keypad tones (sent while call.meta["dtmf_private"]) are never dropped.
    def clear_automation(self, call: CallHandle, *, tones_only: bool = False) -> None: ...
    def set_outbound_tap(self, call: CallHandle, tap: Callable[[np.ndarray], None] | None) -> None: ...
    def forget(self, call: CallHandle) -> None: ...   # drop a finished call's bookkeeping
