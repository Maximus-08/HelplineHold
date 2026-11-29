"""Call engine (CONTRACTS §2, SBX-1..8).

Time model: everything the IVR does (timeouts, hold length, announcement interval, gaps)
is measured in *call audio time* = outbound frames sent x 20 ms. The pacer sends one
frame every 20 ms / SIM_SPEED against a monotonic schedule, so every audio-time duration
is divided by SIM_SPEED in wall-clock terms, and the api's audio-time detectors see the
same stream at any speed.

Tasks per call: `pacer` (the only writer of media; resolves audio-time waits), `engine`
(walks the tree), `receiver` (inbound media -> DTMF decoder / agent tab, control events).
"""
from __future__ import annotations

import asyncio
import base64
import heapq
import itertools
import json
import logging
import os
import time
import uuid
from collections import deque
from dataclasses import dataclass, field

import numpy as np
from fastapi import WebSocket
from starlette.websockets import WebSocketState

from . import timing
from .agents import AgentHub, AgentTab
from .audio import ClipStore
from .dtmf import DTMF_FREQS, DTMFDetector
from .g711 import FRAME_SAMPLES, SAMPLE_RATE, array_to_pcm16_bytes, pcm16_bytes_to_array, ulaw_decode, ulaw_encode
from .hold_music import HoldPlayer
from .trees import HoldNode, InputNode, MenuNode, MessageNode, Tree, TreeSet

log = logging.getLogger("sandbox.call")

FRAME_S = FRAME_SAMPLES / SAMPLE_RATE
MAX_CALL_AUDIO_S = 30 * 60
INBOUND_GAP_RESET_S = 0.25     # wall-clock gap in inbound media that resets the DTMF decoder
MIC_BUFFER_MAX = SAMPLE_RATE * 1  # keep at most 1 s of agent mic audio (latency bound)
DROP_ONCE_WINDOW_S = 600
_recent_drops: dict[tuple, float] = {}


def env_speed() -> float:
    try:
        v = float(os.environ.get("SIM_SPEED", "1"))
    except ValueError:
        v = 1.0
    return v if v > 0 else 1.0


def env_demo() -> bool:
    return os.environ.get("DEMO", "0").strip().lower() in ("1", "true", "yes", "on")


class CallEnded(Exception):
    pass


@dataclass
class Playback:
    pcm: np.ndarray
    caption: dict | None
    done: asyncio.Future
    pos: int = 0


@dataclass(order=True)
class _Waiter:
    frame: int
    seq: int
    fut: asyncio.Future = field(compare=False)


_seq = itertools.count()


class Call:
    def __init__(self, ws: WebSocket, tree: Tree, trees: TreeSet, store: ClipStore,
                 hub: AgentHub, scenario: dict | None):
        self.ws = ws
        self.tree = tree
        self.trees = trees
        self.store = store
        self.hub = hub
        self.scenario = scenario or {}
        self.id = uuid.uuid4().hex[:12]
        self.stream_id = "MZ" + uuid.uuid4().hex[:16]
        self.speed = env_speed()
        self.demo = env_demo()
        self.started_at = time.time()
        self.loop = asyncio.get_running_loop()

        self.state = "ringing"
        self.node: str | None = None
        self.digits_log: list[str] = []
        self.barge_in_violations = 0

        self.frame = 0
        self._waiters: list[_Waiter] = []
        self._cur: Playback | None = None
        self._last_clip_end: int | None = None
        self._pending_msgs: list[dict] = []
        self._send_lock = asyncio.Lock()

        self._hold = HoldPlayer()
        self._bg_target = 0.0
        self._bg_gain = 0.0

        self._digits: asyncio.Queue[str] = asyncio.Queue()
        self._digit_mode = "ignore"   # ignore | strict | accept | input
        self._detector = DTMFDetector()
        self._last_inbound = 0.0

        self._mic: deque[np.ndarray] = deque()
        self._mic_len = 0
        self.relay_open = False

        self.ringing = False
        self.agent_tab: AgentTab | None = None
        self._pickup = asyncio.Event()
        self._next_line: asyncio.Queue[None] = asyncio.Queue()
        self._hold_start_frame: int | None = None

        self.ended = asyncio.Event()
        self.stop_reason: str | None = None

    # ------------------------------------------------------------------ helpers
    def debug_view(self) -> dict:
        return {"call_id": self.id, "tree": self.tree.id, "node": self.node, "state": self.state,
                "digits_log": list(self.digits_log),
                "barge_in_violations": self.barge_in_violations,
                "started_at": self.started_at}

    def hold_elapsed_s(self) -> float:
        if self._hold_start_frame is None:
            return 0.0
        return (self.frame - self._hold_start_frame) * FRAME_S

    def finish(self, reason: str) -> None:
        if self.stop_reason is None:
            self.stop_reason = reason
            self.state = "ended"
            self.ended.set()

    async def send(self, obj: dict) -> None:
        async with self._send_lock:
            if self.ws.application_state == WebSocketState.CONNECTED:
                await self.ws.send_text(json.dumps(obj, ensure_ascii=False))

    def _clip(self, cid: str) -> tuple[np.ndarray, dict]:
        if cid in self.tree.clips:
            c, d = self.tree.clips[cid], self.tree.id
        else:
            c, d = self.trees.common.clips[cid], "common"
        return self.store.get(d, cid), {"event": "caption", "streamId": self.stream_id,
                                        "text": c.caption, "lang": c.lang}

    # ------------------------------------------------------------------ audio-time waits
    def _wait_until(self, frame: int) -> asyncio.Future:
        fut = self.loop.create_future()
        if frame <= self.frame:
            fut.set_result(None)
        else:
            heapq.heappush(self._waiters, _Waiter(frame, next(_seq), fut))
        return fut

    async def sleep(self, seconds: float) -> None:
        await self._wait_until(self.frame + max(0, round(seconds / FRAME_S)))

    async def _race(self, *aws) -> set:
        """Wait for the first of several awaitables; cancel the rest."""
        tasks = [a if isinstance(a, asyncio.Future) else asyncio.ensure_future(a) for a in aws]
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for p in pending:
            p.cancel()
        return done

    async def clip_gap(self) -> None:
        """Wait until >= CLIP_GAP_S has passed since the previous clip ended."""
        if self._last_clip_end is not None:
            await self._wait_until(self._last_clip_end + round(timing.CLIP_GAP_S / FRAME_S))

    async def play(self, cid: str, digits_interrupt: bool = False,
                   stop_event: asyncio.Event | None = None) -> str | None:
        """Play one speech clip (caption at its first frame). Enforces >= CLIP_GAP_S of
        silence after the previous clip. Returns a digit if `digits_interrupt` and one
        arrived during playback (playback stops)."""
        pcm, caption = self._clip(cid)
        await self.clip_gap()
        done = self.loop.create_future()
        self._cur = Playback(pcm, caption, done)
        try:
            waits = [done]
            dig = None
            if digits_interrupt:
                dig = asyncio.ensure_future(self._digits.get())
                waits.append(dig)
            if stop_event is not None:
                waits.append(asyncio.ensure_future(stop_event.wait()))
            finished = await self._race(*waits)
            if dig is not None and dig in finished:
                return dig.result()
            return None
        finally:
            self._cur = None
            self._last_clip_end = self.frame

    async def get_digit(self, timeout_s: float) -> str | None:
        dig = asyncio.ensure_future(self._digits.get())
        finished = await self._race(dig, self._wait_until(self.frame + round(timeout_s / FRAME_S)))
        return dig.result() if dig in finished else None

    def _drain_digits(self) -> None:
        while not self._digits.empty():
            self._digits.get_nowait()

    # ------------------------------------------------------------------ inbound
    def on_digit(self, d: str, source: str) -> None:
        mode = self._digit_mode
        if mode == "strict":
            self.barge_in_violations += 1
            log.info("call %s: digit during strict prompt ignored (barge-in violation #%d)",
                     self.id, self.barge_in_violations)
        elif mode in ("accept", "input"):
            self._digits.put_nowait(d)
        else:
            # Never log digit values outside menus: hold/agent digits may be account numbers.
            log.info("call %s: digit ignored in state %s", self.id, self.state)

    def on_media(self, payload_b64: str) -> None:
        try:
            pcm = ulaw_decode(base64.b64decode(payload_b64))
        except (ValueError, TypeError):
            return
        now = time.monotonic()
        if self._last_inbound and now - self._last_inbound > INBOUND_GAP_RESET_S:
            self._detector.reset()
        self._last_inbound = now
        for d in self._detector.feed(pcm):
            self.on_digit(d, "inband")
        if self.agent_tab is not None and self.state == "agent":
            self.agent_tab.send_bytes(array_to_pcm16_bytes(pcm))

    def mic_in(self, data: bytes) -> None:
        if not self.relay_open or len(data) < 2:
            return
        a = pcm16_bytes_to_array(data[: len(data) // 2 * 2]).astype(np.int16)
        self._mic.append(a)
        self._mic_len += len(a)
        while self._mic_len > MIC_BUFFER_MAX and self._mic:
            self._mic_len -= len(self._mic.popleft())

    def _take_mic(self) -> np.ndarray | None:
        if self._mic_len < FRAME_SAMPLES:
            return None
        out = np.empty(FRAME_SAMPLES, np.int16)
        n = 0
        while n < FRAME_SAMPLES:
            a = self._mic[0]
            k = min(FRAME_SAMPLES - n, len(a))
            out[n:n + k] = a[:k]
            n += k
            if k == len(a):
                self._mic.popleft()
            else:
                self._mic[0] = a[k:]
        self._mic_len -= FRAME_SAMPLES
        return out

    # ------------------------------------------------------------------ agent tab hooks
    def agent_pickup(self, tab: AgentTab) -> None:
        self.agent_tab = tab
        lines = self.tree.agent.lines if self.tree.agent else []
        tab.send_json({"type": "connected", "call_id": self.id,
                       "script": [{"index": i, "text": self._clip(c)[1]["text"]}
                                  for i, c in enumerate(lines)],
                       "next_index": 0})
        log.info("call %s: picked up by agent tab %d", self.id, tab.id)
        self._pickup.set()

    def next_line(self) -> None:
        self._next_line.put_nowait(None)

    def agent_hangup(self) -> None:
        log.info("call %s: agent hung up", self.id)
        self.finish("hangup")

    def agent_left(self) -> None:
        # A tab that closes mid-call is an agent hanging up.
        if self.agent_tab is not None and self.stop_reason is None:
            log.info("call %s: agent tab closed, ending call", self.id)
            self.agent_tab = None
            self.finish("hangup")

    # ------------------------------------------------------------------ pacer
    def _next_pcm(self) -> np.ndarray:
        cur = self._cur
        if cur is not None and not cur.done.done():
            if cur.pos == 0 and cur.caption is not None:
                self._pending_msgs.append(cur.caption)
            chunk = cur.pcm[cur.pos:cur.pos + FRAME_SAMPLES]
            cur.pos += FRAME_SAMPLES
            if cur.pos >= len(cur.pcm):
                cur.done.set_result(None)
            if len(chunk) < FRAME_SAMPLES:
                chunk = np.concatenate([chunk, np.zeros(FRAME_SAMPLES - len(chunk), np.int16)])
            return chunk
        # Background: hold music with ~200 ms gain ramps.
        step = FRAME_S / 0.2
        if self._bg_gain < self._bg_target:
            self._bg_gain = min(self._bg_target, self._bg_gain + step)
        elif self._bg_gain > self._bg_target:
            self._bg_gain = max(self._bg_target, self._bg_gain - step)
        if self._bg_gain > 0:
            return (self._hold.next_frame() * self._bg_gain).astype(np.int16)
        return np.zeros(FRAME_SAMPLES, np.int16)

    async def pacer(self) -> None:
        period = FRAME_S / self.speed
        t0 = time.monotonic()
        n = 0
        while not self.ended.is_set():
            pcm = self._next_pcm()
            mic = self._take_mic() if self.relay_open else None
            if mic is not None:
                pcm = np.clip(pcm.astype(np.int32) + mic, -32768, 32767).astype(np.int16)
            msgs, self._pending_msgs = self._pending_msgs, []
            for m in msgs:
                await self.send(m)
            await self.send({"event": "media", "streamId": self.stream_id,
                             "sequenceNumber": str(self.frame),
                             "media": {"timestamp": str(self.frame * 20),
                                       "payload": base64.b64encode(ulaw_encode(pcm)).decode()}})
            self.frame += 1
            while self._waiters and self._waiters[0].frame <= self.frame:
                w = heapq.heappop(self._waiters)
                if not w.fut.done():
                    w.fut.set_result(None)
            n += 1
            delay = t0 + n * period - time.monotonic()
            if delay > 0:
                await asyncio.sleep(delay)
            else:
                if delay < -1.0:  # stalled for > 1 s: rebase instead of bursting forever
                    t0 = time.monotonic() - n * period
                await asyncio.sleep(0)
            if self.frame * FRAME_S > MAX_CALL_AUDIO_S:
                self.finish("hangup")

    # ------------------------------------------------------------------ IVR walk
    async def run(self) -> None:
        try:
            self.state = "ivr"
            nid = self.tree.start
            while True:
                self.node = nid
                n = self.tree.nodes[nid]
                if isinstance(n, MenuNode):
                    nid = await self._menu(nid, n)
                elif isinstance(n, MessageNode):
                    self._digit_mode = "ignore"
                    await self.play(n.prompt)
                    nid = n.next
                elif isinstance(n, InputNode):
                    nid = await self._input(nid, n)
                elif isinstance(n, HoldNode):
                    await self._hold_and_agent()
                    return
                if nid is None:
                    return
        except CallEnded:
            return

    async def _goodbye_no_input(self) -> None:
        self._digit_mode = "ignore"
        await self.play("no_input_goodbye")
        await self.sleep(0.5)
        log.info("call %s: no input, disconnecting", self.id)
        self.finish("no_input")
        raise CallEnded

    def _no_input_disconnect(self) -> bool:
        return self.scenario.get("no_input_disconnect", True) is not False

    async def _menu(self, nid: str, n: MenuNode) -> str:
        repeats = 0
        while True:
            # Digits before the prompt starts belong to nothing: wait out the gap first.
            self._digit_mode = "ignore"
            await self.clip_gap()
            self._drain_digits()
            self._digit_mode = "accept" if n.barge_in else "strict"
            digit = await self.play(n.prompt, digits_interrupt=n.barge_in)
            if digit is None:
                self._drain_digits()
                self._digit_mode = "accept"
                digit = await self.get_digit(n.timeout_s)
            self._digit_mode = "ignore"
            if digit is None:
                repeats += 1
                if repeats > n.max_repeats and self._no_input_disconnect():
                    await self._goodbye_no_input()
                log.info("call %s: no input at %s, repeat %d", self.id, nid, repeats)
                continue
            if digit in n.options:
                self.digits_log.append(digit)
                log.info("call %s: menu %s digit %s -> %s", self.id, nid, digit, n.options[digit])
                await self.sleep(timing.NEXT_PROMPT_GAP_S)
                return n.options[digit]
            self.digits_log.append(digit)
            log.info("call %s: menu %s invalid digit %s", self.id, nid, digit)
            await self.play("invalid_option")
            repeats = 0

    async def _input(self, nid: str, n: InputNode) -> str:
        repeats = 0
        while True:
            self._digit_mode = "ignore"
            await self.clip_gap()
            self._drain_digits()
            self._digit_mode = "input"
            got: list[str] = []
            first = await self.play(n.prompt, digits_interrupt=True)
            if first is not None:
                got.append(first)
            deadline = self.frame + round(n.timeout_s / FRAME_S)
            while len(got) < n.digits:
                left = (deadline - self.frame) * FRAME_S
                d = await self.get_digit(left) if left > 0 else None
                if d is None:
                    break
                got.append(d)
            self._digit_mode = "ignore"
            if len(got) == n.digits:
                if n.sensitive:
                    self.digits_log.append(f"[redacted x{n.digits}]")
                    log.info("call %s: %d digits received (redacted)", self.id, n.digits)
                else:
                    self.digits_log.append("".join(got))
                    log.info("call %s: input %s received %s", self.id, nid, "".join(got))
                got.clear()
                await self.sleep(timing.NEXT_PROMPT_GAP_S)
                return n.next
            log.info("call %s: input %s timed out with %d of %d digits", self.id, nid, len(got),
                     n.digits)
            got.clear()
            repeats += 1
            if repeats > n.max_repeats and self._no_input_disconnect():
                await self._goodbye_no_input()

    # ------------------------------------------------------------------ hold + agent
    def _ring(self) -> None:
        if not self.ringing:
            self.ringing = True
            log.info("call %s: ringing on agent tabs", self.id)
            self.hub.broadcast_queue()

    def _drop_due(self) -> float | None:
        d = self.scenario.get("drop_at_s")
        if d is None:
            return None
        key = (self.tree.id, self.scenario.get("seed"), d)
        now = time.monotonic()
        last = _recent_drops.get(key)
        if last is not None and now - last < DROP_ONCE_WINDOW_S:
            return None  # redial of a call we already dropped: let it through
        return float(d)

    async def _hold_and_agent(self) -> None:
        h, ag = self.tree.hold, self.tree.agent
        self.state = "hold"
        self._digit_mode = "ignore"
        hold_len = h.demo_hold_seconds if self.demo else h.hold_seconds
        every = h.demo_announce_every_s if self.demo else h.announce_every_s
        drop_at = self._drop_due()
        self._hold_start_frame = self.frame
        self.hub.add_hold(self)
        self._bg_target = 1.0
        next_ann = every
        k = 0
        auto = False
        log.info("call %s: on hold (%.0f s, announcements every %.0f s)", self.id, hold_len, every)
        try:
            while not self._pickup.is_set():
                el = self.hold_elapsed_s()
                if drop_at is not None and el >= drop_at:
                    _recent_drops[(self.tree.id, self.scenario.get("seed"),
                                   self.scenario.get("drop_at_s"))] = time.monotonic()
                    log.info("call %s: chaos drop during hold at %.1f s", self.id, el)
                    self.finish("dropped")
                    raise CallEnded
                tabs = self.hub.has_tabs()
                if not self.ringing and tabs and (self.demo or el >= hold_len):
                    self._ring()
                if el >= hold_len and not tabs:
                    auto = True
                    break
                if el >= next_ann:
                    self._bg_target = 0.0
                    await self.sleep(0.2 + timing.ANNOUNCE_GAP_S)  # 200 ms fade, then silence
                    if self._pickup.is_set():
                        break
                    await self.play(h.announcements[k % len(h.announcements)],
                                    stop_event=self._pickup)
                    k += 1
                    if self._pickup.is_set():
                        break
                    await self.sleep(timing.ANNOUNCE_GAP_S)
                    self._bg_target = 1.0
                    next_ann = self.hold_elapsed_s() + every
                    continue
                await self._race(self._pickup.wait(), self._wait_until(self.frame + 5))
        finally:
            self.hub.remove_hold(self)
            self.ringing = False

        # ---- agent leg
        self.state = "agent"
        self._bg_target = 0.0
        self._bg_gain = 0.0
        if auto:
            log.info("call %s: no agent tab, auto pickup after %.0f s", self.id, hold_len)
        await self.sleep(timing.PICKUP_SILENCE_S)
        self._last_clip_end = None
        await self.play(ag.greeting)
        if not auto and self.agent_tab is not None:
            self.relay_open = True
            idx = 0
            while True:
                await self._next_line.get()
                if idx >= len(ag.lines):
                    continue
                await self.play(ag.lines[idx])
                idx += 1
                if self.agent_tab is not None:
                    self.agent_tab.send_json({"type": "line_played", "index": idx - 1,
                                              "next_index": idx})
        else:
            for line in ag.lines:
                await self.sleep(timing.AUTO_LINE_GAP_S)
                await self.play(line)
            await self.ended.wait()


def valid_digits(s: str) -> list[str]:
    return [c for c in str(s) if c in DTMF_FREQS]
