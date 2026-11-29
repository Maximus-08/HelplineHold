"""TelephonyProvider interface (SPEC §4). Owner: api-runtime (lead wrote the shape).

Selected by TELEPHONY_PROVIDER=mock|plivo|twilio (default mock). plivo/twilio refuse to start
unless their keys and a public webhook URL are set, with a clear error.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import AsyncIterator, Literal, Protocol

import numpy as np


@dataclass
class CallHandle:
    call_id: str
    helpline_id: str
    number_id: str
    meta: dict = field(default_factory=dict)


@dataclass
class ProviderEvent:
    kind: Literal["ringing", "answered", "caption", "dropped", "ended", "busy", "no_answer"]
    data: dict = field(default_factory=dict)   # caption: {"text","lang"}; ended: {"reason"}


class TelephonyProvider(Protocol):
    name: str

    async def dial(self, helpline_id: str, number_id: str) -> CallHandle: ...   # never a raw number
    async def send_dtmf(self, call: CallHandle, digits: str) -> None: ...      # only via GuardedProvider
    def audio_in(self, call: CallHandle) -> AsyncIterator[np.ndarray]: ...      # int16 frames, 160 samples
    async def play(self, call: CallHandle, clip_id: str) -> None: ...           # pre-rendered clip ids only (§7)
    async def send_audio(self, call: CallHandle, pcm: np.ndarray) -> None: ...  # user mic, HANDOFF/TAKEOVER only
    async def hangup(self, call: CallHandle) -> None: ...
    def events(self, call: CallHandle) -> AsyncIterator[ProviderEvent]: ...
    # api-runtime extensions:
    def stream(self, call: CallHandle) -> AsyncIterator[np.ndarray | ProviderEvent]: ...  # ordered frames + events
    def clear_automation(self, call: CallHandle) -> None: ...   # drop queued tones/clips (TAKEOVER, carrier `clear`)
    def set_outbound_tap(self, call: CallHandle, tap) -> None: ...  # tap(frame) for automated audio actually sent
