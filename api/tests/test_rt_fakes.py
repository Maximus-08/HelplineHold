"""Shared fakes for the api-runtime tests (no tests in this module).

FakeProvider: records DTMF / clips / mic audio; its stream is a queue the test fills.
FakeAnalyzer: a scripted AudioAnalyzer: `feed(session, *events)` pushes one frame and makes
the analyzer return exactly those events for it.
FakeStore: fingerprint store keyed on array identity of the PCM (deterministic repeats).
"""
from __future__ import annotations

import asyncio

import numpy as np

from app.config import Settings
from app.detectors.analyzer import LongSilence, MusicStart, SpeechEnd, SpeechHead, SpeechStart
from app.detectors.fingerprint import Match
from app.directory import load_directory
from app.providers.base import CallHandle, ProviderEvent
from app.session import CallSession

SILENCE = np.zeros(160, dtype=np.int16)


class FakeProvider:
    name = "fake"

    def __init__(self) -> None:
        self.dtmf: list[tuple[str, bool]] = []      # (digits, private)
        self.played: list[str] = []
        self.mic_frames = 0
        self.cleared = 0
        self.cleared_tones_only = 0
        self.forgotten: list[str] = []
        self.hung_up = 0
        self.dials = 0
        self.queues: dict[str, asyncio.Queue] = {}
        self.tap = None

    async def dial(self, helpline_id, number_id, scenario=None):
        self.dials += 1
        h = CallHandle(call_id=f"fake-{self.dials}", helpline_id=helpline_id, number_id=number_id)
        self.queues[h.call_id] = asyncio.Queue()
        return h

    async def stream(self, call):
        q = self.queues[call.call_id]
        while True:
            item = await q.get()
            if item is None:
                return
            yield item

    def push(self, call, item) -> None:
        self.queues[call.call_id].put_nowait(item)

    async def send_dtmf(self, call, digits):
        self.dtmf.append((digits, bool(call.meta.get("dtmf_private"))))

    async def play(self, call, clip_id):
        self.played.append(clip_id)

    async def send_audio(self, call, pcm):
        self.mic_frames += 1

    def clear_automation(self, call, *, tones_only=False):
        if tones_only:
            self.cleared_tones_only += 1
        else:
            self.cleared += 1

    def forget(self, call):
        self.forgotten.append(call.call_id)

    def set_outbound_tap(self, call, tap):
        self.tap = tap

    async def hangup(self, call):
        self.hung_up += 1
        q = self.queues.get(call.call_id)
        if q is not None:
            q.put_nowait(ProviderEvent("ended", {"reason": "remote_hangup"}))
            q.put_nowait(None)

    @property
    def automated(self) -> list[str]:
        return [d for d, private in self.dtmf if not private]


class FakeAnalyzer:
    def __init__(self) -> None:
        self._t = 0.0
        self.next: list = []
        self.in_music = False

    @property
    def t(self) -> float:
        return self._t

    def push(self, frame):
        self._t += len(frame) / 8000
        ev, self.next = self.next, []
        return ev


class FakeStore:
    def __init__(self) -> None:
        self.items: list[np.ndarray] = []
        self.labels: list[str | None] = []

    def match(self, pcm):
        for i, p in enumerate(self.items):
            if p.shape == pcm.shape and np.array_equal(p, pcm):
                return Match(True, 0.97, i, self.labels[i])
        return Match(False, 0.1, None, None)

    def add(self, pcm, label=None):
        self.items.append(np.array(pcm, copy=True))
        self.labels.append(label)
        return len(self.items) - 1


def pcm_tag(n: int, seconds: float = 1.5) -> np.ndarray:
    rng = np.random.default_rng(n)
    return (rng.standard_normal(int(8000 * seconds)) * 3000).astype(np.int16)


def make_session(helpline_id: str = "airline_refund_demo", goal: str | None = None,
                 provider: FakeProvider | None = None, sim_speed: float = 1000.0,
                 **settings) -> tuple[CallSession, FakeProvider]:
    """settings: Settings overrides. No WebSocket client is attached here, so the abandoned-call
    timer is off unless a test sets abandon_grace_s."""
    d = load_directory()
    h = d.get(helpline_id)
    g = h.goal(goal) if goal else h.goals[0]
    p = provider or FakeProvider()
    s = CallSession(call_id="c1", client_id="u1", helpline=h, number=h.numbers[0], goal=g, provider=p,
                    settings=Settings(**{"sim_speed": sim_speed, "abandon_grace_s": 1e9, **settings}), modes={"telephony": "mock"},
                    analyzer_factory=FakeAnalyzer, store_factory=FakeStore)
    return s, p


async def answer(s: CallSession, p: FakeProvider) -> None:
    s.handle = await p.dial(s.helpline.id, s.number.id)
    s._on_answered()


async def feed(s: CallSession, *events, frames: int = 1) -> None:
    s.analyzer.next = list(events)
    await s.handle_frame(SILENCE)
    for _ in range(frames - 1):
        await s.handle_frame(SILENCE)


async def advance(s: CallSession, seconds: float) -> None:
    for _ in range(int(round(seconds / 0.02))):
        await s.handle_frame(SILENCE)


async def prompt(s: CallSession, text: str, pcm: np.ndarray | None = None, seconds: float = 3.0,
                 lang: str = "hi", trailing_long_silence: bool = False) -> None:
    """One IVR clip: caption at clip start, then SpeechStart, SpeechHead, audio, SpeechEnd."""
    pcm = pcm if pcm is not None else pcm_tag(abs(hash(text)) % 10_000)
    await s.handle_provider_event(ProviderEvent("caption", {"text": text, "lang": lang}))
    t0 = s.analyzer.t
    await feed(s, SpeechStart(t=t0))
    await advance(s, 1.5)
    await feed(s, SpeechHead(t=s.analyzer.t, t_start=t0, pcm=pcm[:12000]))
    await advance(s, max(0.0, seconds - 1.5))
    t_end = s.analyzer.t
    await advance(s, 0.7)
    await feed(s, SpeechEnd(t=s.analyzer.t, t_start=t0, t_speech_end=t_end, pcm=pcm))
    if trailing_long_silence:
        await advance(s, 0.8)
        await feed(s, LongSilence(t=s.analyzer.t))


async def settle() -> None:
    for _ in range(5):
        await asyncio.sleep(0)


def types(s: CallSession) -> list[str]:
    return [e["type"] for e in s.bus.history]


def events_of(s: CallSession, type_: str) -> list[dict]:
    return [e for e in s.bus.history if e["type"] == type_]


__all__ = ["FakeProvider", "FakeAnalyzer", "FakeStore", "make_session", "answer", "feed", "advance",
           "prompt", "settle", "types", "events_of", "pcm_tag", "MusicStart", "SpeechStart"]
