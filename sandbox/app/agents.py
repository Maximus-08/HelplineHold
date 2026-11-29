"""`/ws/agent` hub (CONTRACTS §4): the simulated call-centre tabs.

Each tab gets a writer task fed by a queue, so engine/pacer code never awaits a slow
browser. Calls in HOLD register here; tabs see them as `queued` / `ringing` and can pick
one up. After pickup a tab is bound to that call until the call ends or the tab leaves.
"""
from __future__ import annotations

import asyncio
import json
import logging
from typing import TYPE_CHECKING

from fastapi import WebSocket

if TYPE_CHECKING:
    from .engine import Call

log = logging.getLogger("sandbox.agent")

MAX_TAB_QUEUE = 200  # ~4 s of 20 ms audio chunks; older audio is dropped beyond that


class AgentTab:
    _seq = 0

    def __init__(self, ws: WebSocket):
        AgentTab._seq += 1
        self.id = AgentTab._seq
        self.ws = ws
        self.call: Call | None = None
        self.q: asyncio.Queue = asyncio.Queue()
        self.closed = False

    def send_json(self, obj: dict) -> None:
        if not self.closed:
            self.q.put_nowait(json.dumps(obj, ensure_ascii=False))

    def send_bytes(self, b: bytes) -> None:
        if self.closed:
            return
        if self.q.qsize() > MAX_TAB_QUEUE:
            return  # browser is not keeping up: drop audio, never text
        self.q.put_nowait(b)

    async def writer(self) -> None:
        try:
            while True:
                m = await self.q.get()
                if m is None:
                    return
                if isinstance(m, bytes):
                    await self.ws.send_bytes(m)
                else:
                    await self.ws.send_text(m)
        except Exception:  # noqa: BLE001 - socket gone
            self.closed = True


class AgentHub:
    def __init__(self):
        self.tabs: list[AgentTab] = []
        self.hold_calls: dict[str, Call] = {}

    # ---- queries used by the engine
    def has_tabs(self) -> bool:
        return any(not t.closed for t in self.tabs)

    # ---- call side
    def add_hold(self, call: Call) -> None:
        self.hold_calls[call.id] = call
        self.broadcast_queue()

    def remove_hold(self, call: Call) -> None:
        if self.hold_calls.pop(call.id, None) is not None:
            self.broadcast_queue()

    def queue_payload(self) -> dict:
        calls = [
            {"call_id": c.id, "display_name": c.tree.display_name,
             "state": "ringing" if c.ringing else "queued", "waiting_s": int(c.hold_elapsed_s())}
            for c in self.hold_calls.values() if c.agent_tab is None
        ]
        return {"type": "queue", "calls": calls}

    def broadcast_queue(self) -> None:
        msg = self.queue_payload()
        for t in self.tabs:
            t.send_json(msg)

    async def ticker(self) -> None:
        while True:
            await asyncio.sleep(1.0)
            if self.tabs:
                self.broadcast_queue()

    # ---- tab side
    async def serve(self, ws: WebSocket) -> None:
        await ws.accept()
        tab = AgentTab(ws)
        self.tabs.append(tab)
        writer = asyncio.create_task(tab.writer())
        log.info("agent tab %d connected (%d tabs)", tab.id, len(self.tabs))
        tab.send_json(self.queue_payload())
        try:
            while True:
                msg = await ws.receive()
                if msg["type"] == "websocket.disconnect":
                    break
                if msg.get("bytes") is not None:
                    if tab.call is not None:
                        tab.call.mic_in(msg["bytes"])
                elif msg.get("text") is not None:
                    self._on_text(tab, msg["text"])
        except Exception:  # noqa: BLE001
            pass
        finally:
            tab.closed = True
            self.tabs.remove(tab)
            tab.q.put_nowait(None)
            writer.cancel()
            log.info("agent tab %d disconnected (%d tabs)", tab.id, len(self.tabs))
            if tab.call is not None:
                tab.call.agent_left()
            self.broadcast_queue()

    def _on_text(self, tab: AgentTab, text: str) -> None:
        try:
            m = json.loads(text)
        except ValueError:
            return
        kind = m.get("type")
        if kind == "pickup":
            call = self.hold_calls.get(str(m.get("call_id")))
            if tab.call is not None or call is None or not call.ringing or call.agent_tab is not None:
                log.info("tab %d: pickup refused for %s", tab.id, m.get("call_id"))
                tab.send_json({"type": "pickup_refused", "call_id": str(m.get("call_id"))})
                return
            tab.call = call
            call.agent_pickup(tab)
            self.broadcast_queue()
        elif kind == "next_line" and tab.call is not None:
            tab.call.next_line()
        elif kind == "hangup" and tab.call is not None:
            tab.call.agent_hangup()

    def call_ended(self, call: Call, reason: str) -> None:
        self.hold_calls.pop(call.id, None)
        tab = call.agent_tab
        if tab is not None:
            tab.send_json({"type": "ended", "call_id": call.id, "reason": reason})
            tab.call = None
        self.broadcast_queue()
