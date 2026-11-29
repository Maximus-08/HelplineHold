"""Regression tests for the 2026-11-29 bug hunt (one block per bug, A1-A14)."""
from __future__ import annotations

import asyncio
import json
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

import app.session as sess
from app import dtmf
from app.config import Settings
from app.detectors.analyzer import MusicStart
from app.detectors.human import HumanScore
from app.directory import load_directory
from app.lexicon import detect_auth
from app.main import app as fastapi_app, build_state
from app.providers.base import ProviderEvent
from app.providers.mock import ClipLibrary, DialError, MockIVRProvider
from test_rt_fakes import FakeProvider, advance, answer, events_of, feed, make_session, prompt, settle
from test_rt_session import AIR_MAIN, AIR_QUEUE, AIR_REFUND, AIR_WELCOME, CARD_MAIN, CARD_OTP


def run(coro):
    return asyncio.run(coro)


class BlockingPlayProvider(FakeProvider):
    """play() returns only when its clip is finished or dropped, like the mock provider:
    clear_automation() (not tones_only) drops the clip and releases play()."""

    def __init__(self) -> None:
        super().__init__()
        self._clips: list[asyncio.Future] = []

    async def play(self, call, clip_id):
        self.played.append(clip_id)
        fut = asyncio.get_running_loop().create_future()
        self._clips.append(fut)
        await fut

    def finish_clip(self) -> None:
        fut = self._clips.pop(0)
        if not fut.done():
            fut.set_result(None)

    def clear_automation(self, call, *, tones_only=False):
        super().clear_automation(call, tones_only=tones_only)
        if not tones_only:
            for fut in self._clips:
                if not fut.done():
                    fut.set_result(None)
            self._clips.clear()


class FakeWS:
    """Sandbox side of one mock-provider WebSocket: records what the api sends."""

    def __init__(self, fail_send: bool = False) -> None:
        self.sent: list[dict] = []
        self.inq: asyncio.Queue = asyncio.Queue()
        self.closed = False
        self.fail_send = fail_send

    async def send(self, raw):
        if self.fail_send:
            raise ConnectionError("boom")
        msg = json.loads(raw)
        self.sent.append(msg)
        if msg["event"] == "hangup":
            self.inq.put_nowait(json.dumps({"event": "stop", "reason": "remote_hangup"}))

    def __aiter__(self):
        return self

    async def __anext__(self):
        item = await self.inq.get()
        if item is None:
            raise StopAsyncIteration
        return item

    async def close(self):
        self.closed = True
        self.inq.put_nowait(None)

    def media_count(self) -> int:
        return sum(1 for m in self.sent if m["event"] == "media")


async def _mock_call(ws: FakeWS, sim_speed: float = 1000.0):
    async def connect(url):
        return ws
    clips = ClipLibrary({"disclosure_hi": np.full(160 * 10, 1000, np.int16),
                         "disclosure_en": np.full(160 * 10, 1000, np.int16)}, set())
    prov = MockIVRProvider(load_directory(), "ws://x", sim_speed=sim_speed, clips=clips, connect=connect)
    h = await prov.dial("airline_refund_demo", "main")
    return prov, h


def _possible_human(monkeypatch):
    monkeypatch.setattr(sess.human_mod, "score_human", lambda **kw: HumanScore(0.5, ["test"], "possible"))


# ---- A1: the disclosure stops on Take over / AUTH_WALL, but never in HANDOFF ---------------------

def test_a1_disclosure_stops_after_takeover(monkeypatch):
    async def go():
        p = BlockingPlayProvider()
        s, _ = make_session(provider=p)
        await answer(s, p)
        _possible_human(monkeypatch)
        await prompt(s, "Hello?")
        await settle()
        assert p.played == ["disclosure_hi"]
        await s.takeover()
        await settle()
        assert s.state == "TAKEOVER"
        assert p.played == ["disclosure_hi"]              # disclosure_en never queued
        assert s._disclosure_task.done()
    run(go())


def test_a1_disclosure_stops_on_auth_wall(monkeypatch):
    async def go():
        p = BlockingPlayProvider()
        s, _ = make_session("credit_card_demo", "card_dispute", provider=p)
        await answer(s, p)
        _possible_human(monkeypatch)
        await prompt(s, "Hello?")
        await settle()
        assert p.played == ["disclosure_hi"]
        await s.handle_provider_event(ProviderEvent("caption", {"text": CARD_OTP, "lang": "hi"}))
        await settle()
        assert s.state == "AUTH_WALL"
        assert p.played == ["disclosure_hi"]
    run(go())


def test_a1_disclosure_keeps_playing_into_handoff(monkeypatch):
    async def go():
        p = BlockingPlayProvider()
        s, _ = make_session(provider=p)
        await answer(s, p)
        _possible_human(monkeypatch)
        await prompt(s, "Hello?")
        await settle()
        monkeypatch.setattr(sess.human_mod, "score_human", lambda **kw: HumanScore(0.9, ["test"], "handoff"))
        await prompt(s, "Main aapki kya madad kar sakti hoon?")
        assert s.state == "HANDOFF"
        assert p.cleared_tones_only == 1 and p.cleared == 0   # A7: tones only, the clip plays on
        p.finish_clip()
        await settle()
        assert p.played == ["disclosure_hi", "disclosure_en"]
        p.finish_clip()
        await settle()
        assert s._mic_open
    run(go())


# ---- A2: a stale caption flushed to the UI is not merged into the next prompt --------------------

def test_a2_stale_caption_not_merged_into_next_prompt():
    async def go():
        s, p = make_session("airline_refund_demo", "refund_status")
        await answer(s, p)
        await prompt(s, AIR_WELCOME)
        assert p.automated == ["1"]
        await s.handle_provider_event(ProviderEvent("caption", {"text": AIR_MAIN, "lang": "hi"}))
        await advance(s, 5.0)                   # no segment claims it: flushed after 4 s
        assert events_of(s, "caption")[-1]["text"] == AIR_MAIN
        assert s._pending == []
        await prompt(s, "Hindi mein sunne ke liye 1 dabayein. Executive ke liye 2 dabayein.")
        assert s._prompt_options == {"1", "2"}
        assert p.automated == ["1", "2"]
    run(go())


# ---- A3: music that started outside NAVIGATING still means HOLD ----------------------------------

def test_a3_music_during_auth_wall_enters_hold_on_resume():
    async def go():
        s, p = make_session("credit_card_demo", "card_dispute")
        await answer(s, p)
        await prompt(s, CARD_MAIN)
        await prompt(s, CARD_OTP)
        assert s.state == "AUTH_WALL"
        await s.keypad("482913")
        await advance(s, 6.0)
        s.analyzer.in_music = True
        await feed(s, MusicStart(t=s.analyzer.t))     # the edge event lands in AUTH_WALL
        assert s.state == "AUTH_WALL"
        await s.auth_done()
        await advance(s, 1.0)
        assert s.state == "HOLD"
        assert events_of(s, "state_changed")[-1]["reason"].startswith("hold music")
    run(go())


def test_a3_new_menu_during_music_hold_is_not_pulled_back_into_hold():
    async def go():
        s, p = make_session("airline_refund_demo", "refund_status")
        await answer(s, p)
        s.analyzer.in_music = True
        await feed(s, MusicStart(t=s.analyzer.t))
        assert s.state == "HOLD"
        await advance(s, 2.0)
        await prompt(s, AIR_REFUND)                   # analyzer still says music (hysteresis)
        assert s.state == "NAVIGATING"
        assert p.automated == ["2"]                   # refund + executive option
    run(go())


# ---- A4: the redial re-records the path instead of appending to it -------------------------------

def test_a4_redial_does_not_duplicate_cached_path():
    async def go():
        sess.REDIAL_CACHE.clear()
        s, p = make_session("airline_refund_demo", "refund_status")
        task = asyncio.create_task(s.run())
        await settle()
        h1 = s.handle
        p.push(h1, ProviderEvent("answered"))
        await settle()
        for t in (AIR_WELCOME, AIR_MAIN, AIR_REFUND, AIR_QUEUE):
            await prompt(s, t)
        n1 = len(sess.REDIAL_CACHE[("airline_refund_demo", "refund_status")][1])
        p.push(h1, ProviderEvent("dropped", {"reason": "dropped"}))
        await settle()
        p.push(s.handle, ProviderEvent("answered"))
        await settle()
        for t in (AIR_WELCOME, AIR_MAIN, AIR_REFUND, AIR_QUEUE):
            await prompt(s, t)
        n2 = len(sess.REDIAL_CACHE[("airline_refund_demo", "refund_status")][1])
        await s.hangup()
        await asyncio.wait_for(task, 2)
        assert n1 == n2 == 3
    run(go())


# ---- A5: auth lexicon additions ------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "Enter the OTPs sent to you", "Enter your IPIN", "Enter the 6-digit code", "chhah ank ka code daalein",
    "Enter the code sent to your mobile", "mobile par bheja gaya code darj karein",
    "Enter the last 4 digits of your card", "aakhri chaar ank batayein", "Please enter your account number",
    "apna khata number batayein", "khata sankhya darj karein",
])
def test_a5_auth_lexicon_additions(text):
    assert detect_auth(text).matched, text


@pytest.mark.parametrize("text", [
    "Paanch se saat din mein paisa aapke account mein aa jayega.", "Your account is active.", "account",
    "Kripya apna PNR number bataiye.",
])
def test_a5_auth_lexicon_no_new_false_positives(text):
    assert not detect_auth(text).matched, text


# ---- A6: AUTH_WALL resumes on a non-auth prompt only after user input ----------------------------

def test_a6_two_clip_auth_prompt_does_not_resume_before_user_types():
    async def go():
        s, p = make_session("credit_card_demo", "card_dispute")
        await answer(s, p)
        await prompt(s, "Enter your TPIN.")
        assert s.state == "AUTH_WALL"
        await prompt(s, "To speak to an executive, press 9.")
        assert s.state == "AUTH_WALL"
        assert p.automated == []
        assert await s.keypad("1") is None
        await prompt(s, "To speak to an executive, press 9.")
        assert s.state == "NAVIGATING"
        assert events_of(s, "state_changed")[-1]["reason"].startswith("resume after auth")
    run(go())


def test_a6_auth_done_always_resumes():
    async def go():
        s, p = make_session("credit_card_demo", "card_dispute")
        await answer(s, p)
        await prompt(s, CARD_OTP)
        await s.auth_done()
        assert s.state == "NAVIGATING"
    run(go())


# ---- A7: queued automated tones are dropped at HANDOFF (the clip is not) -------------------------

def test_a7_tones_only_clear_keeps_the_disclosure_clip():
    async def go():
        ws = FakeWS()
        prov, h = await _mock_call(ws)
        clip_frames = len(prov.clips.get("disclosure_hi")) // 160
        play = asyncio.create_task(prov.play(h, "disclosure_hi"))
        await asyncio.sleep(0)
        await prov.send_dtmf(h, "3")                  # an automated press queued behind the clip
        prov.clear_automation(h, tones_only=True)
        await asyncio.wait_for(play, 2)
        await asyncio.sleep(0.1)
        assert ws.media_count() == clip_frames
        await prov.hangup(h)
    run(go())


# ---- A8: clear_automation never drops user keypad tones ------------------------------------------

def test_a8_clear_automation_keeps_user_keypad_tones():
    async def go():
        ws = FakeWS()
        prov, h = await _mock_call(ws)
        await prov.send_dtmf(h, "3")                  # automated
        h.meta["dtmf_private"] = True
        await prov.send_dtmf(h, "9")                  # user keypad
        h.meta["dtmf_private"] = False
        prov.clear_automation(h)
        await asyncio.sleep(0.2)
        assert ws.media_count() == len(dtmf.tone_frames("9"))
        await prov.hangup(h)
    run(go())


# ---- A9: Take over during DIALING: no retries; a failed attempt ends the call --------------------

def test_a9_takeover_during_dialing_stops_retries():
    async def go():
        s, p = make_session(sim_speed=10_000)
        task = asyncio.create_task(s.run())
        await settle()
        assert s.state == "DIALING" and p.dials == 1
        await s.takeover()
        assert s.state == "TAKEOVER"
        p.push(s.handle, ProviderEvent("busy", {"reason": "busy"}))
        await asyncio.wait_for(task, 3)
        assert s.state == "FAILED" and p.dials == 1
        assert events_of(s, "summary")[-1]["outcome"] == "failed"
    run(go())


# ---- A10: one malformed sandbox message does not kill the reader ---------------------------------

def test_a10_reader_skips_malformed_messages():
    async def go():
        ws = FakeWS()
        prov, h = await _mock_call(ws)
        for raw in ("not json", "[1, 2]", "42", json.dumps({"event": "media", "media": {"payload": "!!"}}),
                    json.dumps({"event": "media", "media": "oops"})):
            ws.inq.put_nowait(raw)
        ws.inq.put_nowait(json.dumps({"event": "caption", "text": "Hello", "lang": "en"}))
        it = prov.stream(h).__aiter__()
        ev = await asyncio.wait_for(it.__anext__(), 2)
        assert isinstance(ev, ProviderEvent) and ev.kind == "caption" and ev.data["text"] == "Hello"
        await prov.hangup(h)
    run(go())


# ---- A11: no leaked handles or sockets -----------------------------------------------------------

def test_a11_failed_attempts_are_forgotten():
    async def go():
        s, p = make_session(sim_speed=10_000)          # every attempt rings out quickly
        await asyncio.wait_for(s.run(), 3)
        assert s.state == "FAILED" and p.dials == 4
        assert {"fake-1", "fake-2", "fake-3", "fake-4"} <= set(p.forgotten)
    run(go())


def test_a11_dial_send_failure_closes_socket():
    async def go():
        ws = FakeWS(fail_send=True)
        with pytest.raises(DialError):
            await _mock_call(ws)
        assert ws.closed
    run(go())


def test_a11_dial_send_failure_registers_no_call():
    async def go():
        ws = FakeWS(fail_send=True)

        async def connect(url):
            return ws
        prov = MockIVRProvider(load_directory(), "ws://x", clips=ClipLibrary({}, set()), connect=connect)
        with pytest.raises(DialError):
            await prov.dial("airline_refund_demo", "main")
        assert prov._calls == {}
    run(go())


# ---- A12 / A13: REST pruning and the global cap --------------------------------------------------

@pytest.fixture()
def client():
    fastapi_app.state.rt = build_state(settings=Settings(sim_speed=1.0), provider=FakeProvider())
    with TestClient(fastapi_app) as c:
        yield c
    fastapi_app.state.rt = None


def _body(n: int) -> dict:
    return {"client_id": f"client-{n}", "helpline_id": "airline_refund_demo", "number_id": "main",
            "goal": "refund_status"}


def test_a12_ended_sessions_are_pruned_after_ttl(client):
    st = fastapi_app.state.rt
    old = client.post("/api/calls", json=_body(1)).json()["call_id"]
    keep = client.post("/api/calls", json=_body(2)).json()["call_id"]
    with client.websocket_connect(f"/ws/calls/{old}") as ws:
        ws.receive_json()
        ws.send_json({"type": "hangup"})
        while ws.receive_json()["type"] != "summary":
            pass
    assert st.sessions[old].terminal
    client.post("/api/calls", json=_body(3))
    assert old in st.sessions                         # ended, but not yet past the TTL
    st.sessions[old].ended_at = time.monotonic() - st.settings.wall(st.settings.ended_session_ttl_s) - 1
    client.post("/api/calls", json=_body(4))
    assert old not in st.sessions and keep in st.sessions
    assert client.get(f"/api/calls/{old}").status_code == 404


def test_a13_global_cap_of_active_calls(client):
    for n in range(5):
        assert client.post("/api/calls", json=_body(n)).status_code == 201
    r = client.post("/api/calls", json=_body(99))
    assert r.status_code == 429 and "limit 5" in r.json()["detail"]
    assert client.post("/api/calls", json=_body(0)).status_code == 409   # one-per-client still wins


# ---- A14: abandoned calls hang up after the grace period -----------------------------------------

def test_a14_call_without_client_hangs_up():
    async def go():
        s, p = make_session(sim_speed=1000, abandon_grace_s=100)    # 0.1 s wall
        task = asyncio.create_task(s.run())
        await settle()
        p.push(s.handle, ProviderEvent("answered"))
        await asyncio.wait_for(task, 2)
        assert s.state == "ENDED"
        assert events_of(s, "state_changed")[-1]["reason"] == "user left"
        assert events_of(s, "summary")[-1]["outcome"] == "hangup"
        assert p.hung_up >= 1
    run(go())


def test_a14_reconnect_within_grace_keeps_call():
    async def go():
        s, p = make_session(sim_speed=1000, abandon_grace_s=200)    # 0.2 s wall
        sub, _ = s.bus.subscribe(s.snapshot)
        task = asyncio.create_task(s.run())
        await settle()
        p.push(s.handle, ProviderEvent("answered"))
        await asyncio.sleep(0.3)
        assert not s.terminal                         # a client is connected
        s.bus.unsubscribe(sub)
        await asyncio.sleep(0.1)
        sub, _ = s.bus.subscribe(s.snapshot)          # reconnect inside the grace period
        await asyncio.sleep(0.3)
        assert not s.terminal
        s.bus.unsubscribe(sub)
        await asyncio.wait_for(task, 2)
        assert s.state == "ENDED" and events_of(s, "state_changed")[-1]["reason"] == "user left"
    run(go())
