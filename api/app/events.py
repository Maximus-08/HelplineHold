"""Per-call event bus (API-12, CONTRACTS §3).

Every JSON event has `type`, `t` (seconds since call start, audio time when known) and `ts`
(server epoch ms). History keeps every event (minus audio) for the `snapshot` a new or
reconnecting WebSocket client gets first. Listen-in audio goes only to subscribers that
asked for it, and never into history.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any, Callable

EVENT_TYPES = frozenset({
    "snapshot", "state_changed", "caption", "menu_step", "dtmf_sent", "hold_tick",
    "announcement_repeat", "auth_wall", "human_score", "alert", "cost_update", "summary", "error",
})
ALERT_KINDS = frozenset({"loop", "possible_human", "redial", "cap_warning", "no_input", "off_hours"})

MAX_AUDIO_BACKLOG = 25          # chunks (~100 ms each); older listen-in audio is dropped


def now_ms() -> int:
    return int(time.time() * 1000)


@dataclass(eq=False)
class Subscriber:
    queue: asyncio.Queue = field(default_factory=asyncio.Queue)
    listen: bool = False
    audio_backlog: int = 0

    def put_event(self, ev: dict) -> None:
        self.queue.put_nowait(ev)

    def put_audio(self, chunk: bytes) -> None:
        if not self.listen or self.audio_backlog >= MAX_AUDIO_BACKLOG:
            return
        self.audio_backlog += 1
        self.queue.put_nowait(chunk)

    def took(self, item: Any) -> None:
        if isinstance(item, (bytes, bytearray)):
            self.audio_backlog = max(0, self.audio_backlog - 1)


class EventBus:
    def __init__(self, clock: Callable[[], float]) -> None:
        self._clock = clock
        self.history: list[dict] = []
        self.subscribers: set[Subscriber] = set()
        self.alone_since: float | None = time.monotonic()   # monotonic time the last client left

    def emit(self, type_: str, **fields: Any) -> dict:
        assert type_ in EVENT_TYPES, type_
        if type_ == "alert":
            assert fields.get("kind") in ALERT_KINDS, fields.get("kind")
        ev = {"type": type_, "t": round(float(self._clock()), 3), "ts": now_ms(), **fields}
        self.history.append(ev)
        for s in list(self.subscribers):
            s.put_event(ev)
        return ev

    def subscribe(self, snapshot_builder: Callable[[], dict]) -> tuple[Subscriber, dict]:
        """Register a subscriber and build its snapshot atomically (no await in between),
        so no event can fall between the snapshot and the live stream."""
        sub = Subscriber()
        snap = snapshot_builder()
        self.subscribers.add(sub)
        self.alone_since = None
        return sub, snap

    def unsubscribe(self, sub: Subscriber) -> None:
        self.subscribers.discard(sub)
        if not self.subscribers and self.alone_since is None:
            self.alone_since = time.monotonic()

    @property
    def any_listener(self) -> bool:
        return any(s.listen for s in self.subscribers)

    def broadcast_audio(self, chunk: bytes) -> None:
        for s in list(self.subscribers):
            s.put_audio(chunk)
