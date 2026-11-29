"""WebSocket integration tests (SIM_SPEED=10, DEMO=1 via conftest)."""
import base64
import json
import logging
import re
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import main
from app.dtmf import tone_frames
from app.g711 import ulaw_decode, ulaw_encode
from app.trees import load_all

TREES = load_all()
SILENT_RMS = 50


def cap(tree, clip):
    if tree == "common":
        return TREES.common.clips[clip].caption
    return TREES.trees[tree].clips[clip].caption


class Driver:
    """Plays the api side of CONTRACTS §2 over a TestClient websocket."""

    def __init__(self, ws):
        self.ws = ws
        self.frames = 0
        self.silent_run = 0
        self.captions: list[tuple[float, str, str]] = []
        self.events: list[dict] = []
        self.audio: list[np.ndarray] = []
        self.stop = None
        self.stream_id = None

    def recv(self) -> dict:
        m = json.loads(self.ws.receive_text())
        ev = m["event"]
        if ev == "media":
            assert m["streamId"] == self.stream_id
            pcm = ulaw_decode(base64.b64decode(m["media"]["payload"]))
            assert pcm.size == 160
            self.audio.append(pcm)
            self.frames += 1
            loud = np.sqrt(np.mean(pcm.astype(float) ** 2)) > SILENT_RMS
            self.silent_run = 0 if loud else self.silent_run + 1
        else:
            self.events.append(m)
            if ev == "caption":
                assert set(m) == {"event", "streamId", "text", "lang"}
                self.captions.append((self.frames * 0.02, m["text"], m["lang"]))
            elif ev == "start":
                self.stream_id = m["streamId"]
            elif ev == "stop":
                self.stop = m["reason"]
        return m

    def until(self, pred, max_frames=20000):
        for _ in range(max_frames):
            m = self.recv()
            if pred(m):
                return m
            if self.stop is not None:
                raise AssertionError(f"call stopped ({self.stop}) before condition; "
                                     f"captions={[c[1][:40] for c in self.captions]}")
        raise AssertionError("condition not reached")

    def caption(self, text=None):
        m = self.until(lambda m: m["event"] == "caption")
        if text is not None:
            assert m["text"] == text, m["text"]
        return m

    def wait_prompt_end(self, silence_s=0.7):
        self.silent_run = 0
        self.until(lambda m: m["event"] == "media" and self.silent_run >= silence_s / 0.02)

    def press(self, digits):
        for f in tone_frames(digits):  # burst: no pacing at all
            self.ws.send_text(json.dumps({"event": "media", "streamId": self.stream_id,
                                          "media": {"payload": base64.b64encode(ulaw_encode(f)).decode()}}))

    def wait_stop(self):
        self.until(lambda m: m["event"] == "stop")
        return self.stop


OPEN: list = []


@pytest.fixture
def client():
    with TestClient(main.app) as c:
        yield c
        # Hang up anything a failed test left open, or TestClient's exit waits forever.
        while OPEN:
            d = OPEN.pop()
            if d.stop is None:
                try:
                    d.ws.send_text(json.dumps({"event": "hangup"}))
                    d.ws.__exit__(None, None, None)
                except Exception:  # noqa: BLE001
                    pass


def dial(c, tree, scenario=None):
    ws = c.websocket_connect("/ws/call")
    ws.__enter__()
    ws.send_text(json.dumps({"event": "dial", "to": "", "tree": tree, "scenario": scenario or {}}))
    d = Driver(ws)
    OPEN.append(d)
    assert d.recv() == {"event": "ringing"}
    start = d.recv()
    assert start["event"] == "start"
    assert start["start"]["mediaFormat"] == {"encoding": "audio/x-mulaw", "sampleRate": 8000,
                                             "channels": 1}
    return d


def hangup(d):
    d.ws.send_text(json.dumps({"event": "hangup"}))
    assert d.wait_stop() == "remote_hangup"
    d.ws.__exit__(None, None, None)


def assert_clip_gaps(d, min_gap_s=1.0):
    """Between consecutive speech captions there is >= 1 s of digital silence."""
    pcm = np.concatenate(d.audio)
    for (t0, *_), (t1, *_) in zip(d.captions, d.captions[1:]):
        seg = pcm[int(t0 * 8000): int(t1 * 8000)]
        # trailing silence before the next caption
        fr = seg[: len(seg) // 160 * 160].reshape(-1, 160)
        quiet = np.sqrt(np.mean(fr.astype(float) ** 2, axis=1)) < SILENT_RMS
        run = 0
        for q in quiet[::-1]:
            if not q:
                break
            run += 1
        assert run * 0.02 >= min_gap_s - 0.02, (t0, t1, run)


def test_airline_refund_to_auto_pickup(client):
    d = dial(client, "airline_refund")
    d.caption(cap("airline_refund", "welcome"))
    d.wait_prompt_end()
    d.press("1")
    d.caption(cap("airline_refund", "main"))
    d.wait_prompt_end()
    d.press("3")
    d.caption(cap("airline_refund", "refund_menu"))
    d.wait_prompt_end()
    d.press("2")
    d.caption(cap("airline_refund", "queue_msg"))
    hold_at = d.frames
    hold = TREES.trees["airline_refund"].hold
    n_ann = 0
    while True:
        m = d.caption()
        if m["text"] == cap("airline_refund", "agent_greeting"):
            greet = m
            break
        assert m["text"] in [cap("airline_refund", a) for a in hold.announcements]
        n_ann += 1
    assert n_ann >= 2  # the api's repeat filter needs >= 2 plays of the same announcement
    assert greet["lang"] == "hi"
    hold_s = (d.frames - hold_at) * 0.02
    assert hold_s >= hold.demo_hold_seconds  # DEMO hold length, in call-audio seconds
    # Hold music is really there (not silence) during hold.
    pcm = np.concatenate(d.audio)
    seg = pcm[(hold_at + 600) * 160:(hold_at + 700) * 160]  # ~12-14 s into the queue msg+hold
    assert seg.size and np.sqrt(np.mean(seg.astype(float) ** 2)) > 200
    # No caption leaks node ids, node types or "human"/"agent".
    for _, text, _ in d.captions:
        low = text.lower()
        for bad in ("refund_menu", "queue_msg", "hold_busy", "menu node", "human", "agent_"):
            assert bad not in low
    assert_clip_gaps(d)
    # Auto scripted line 6 s later.
    d.caption(cap("airline_refund", "agent_line_1"))
    calls = client.get("/debug/calls").json()
    me = [c for c in calls if c["tree"] == "airline_refund" and c["state"] == "agent"]
    assert me and me[0]["digits_log"] == ["1", "3", "2"] and me[0]["barge_in_violations"] == 0
    hangup(d)


def test_strict_barge_in_and_invalid_option(client):
    d = dial(client, "airline_refund")
    d.caption()
    d.wait_prompt_end()
    d.press("1")
    d.caption(cap("airline_refund", "main"))   # main is barge_in: false
    for _ in range(100):                         # 2 s into the prompt
        d.recv()
    d.press("3")                                 # ignored: violation
    d.wait_prompt_end()
    d.press("7")                                 # not an option
    d.caption(cap("common", "invalid_option"))
    d.caption(cap("airline_refund", "main"))
    d.wait_prompt_end()
    d.ws.send_text(json.dumps({"event": "sendDTMF", "digit": "3"}))  # out-of-band path
    d.caption(cap("airline_refund", "refund_menu"))
    calls = [c for c in client.get("/debug/calls").json() if c["node"] == "refund_menu"]
    assert calls[0]["barge_in_violations"] == 1
    assert calls[0]["digits_log"] == ["1", "7", "3"]
    hangup(d)


def test_barge_in_allowed_interrupts_prompt(client):
    d = dial(client, "airline_refund")
    d.caption(cap("airline_refund", "welcome"))  # barge_in: true
    for _ in range(50):
        d.recv()
    d.press("2")
    d.caption(cap("airline_refund", "main"))
    hangup(d)


def test_no_input_repeats_then_goodbye(client):
    d = dial(client, "pf_transfer")
    for _ in range(3):  # prompt + max_repeats (2)
        d.caption(cap("pf_transfer", "welcome"))
    d.caption(cap("common", "no_input_goodbye"))
    assert d.wait_stop() == "no_input"
    d.ws.__exit__(None, None, None)


def test_otp_input_redacted(client, caplog):
    caplog.set_level(logging.DEBUG)
    otp = "482915"
    d = dial(client, "credit_card")
    d.caption()
    d.wait_prompt_end()
    d.press("1")
    d.caption(cap("credit_card", "main"))
    d.wait_prompt_end()
    d.press("3")
    d.caption(cap("credit_card", "otp_prompt"))
    d.wait_prompt_end()
    d.press(otp)
    d.caption(cap("credit_card", "otp_ok"))
    d.caption(cap("credit_card", "dispute_menu"))
    calls = [c for c in client.get("/debug/calls").json() if c["tree"] == "credit_card"]
    assert calls[0]["digits_log"] == ["1", "3", "[redacted x6]"]
    hangup(d)
    assert "6 digits received (redacted)" in caplog.text
    assert otp not in caplog.text
    for rec in caplog.records:  # no 3-digit fragment of it in any log message either
        msg = re.sub(r"call [0-9a-f]{12}", "call <id>", rec.getMessage())
        for i in range(len(otp) - 2):
            assert otp[i:i + 3] not in msg, msg


def test_agent_tab_pickup_relay_and_lines(client):
    with client.websocket_connect("/ws/agent") as tab, client.websocket_connect("/ws/agent") as tab2:
        q = tab.receive_json()
        assert q == {"type": "queue", "calls": []}
        d = dial(client, "airline_refund")
        for digit in "132":
            d.caption()
            d.wait_prompt_end()
            d.press(digit)
        d.caption(cap("airline_refund", "queue_msg"))
        # DEMO click mode: rings as soon as it is in hold.
        while True:
            d.recv()
            m = tab.receive_json()
            if m["type"] == "queue" and m["calls"] and m["calls"][0]["state"] == "ringing":
                break
        call_id = m["calls"][0]["call_id"]
        assert m["calls"][0]["display_name"] == "SkyWay Airlines (simulated)"
        tab.send_json({"type": "pickup", "call_id": call_id})
        while (m := tab.receive_json())["type"] != "connected":
            pass
        assert m["call_id"] == call_id and m["next_index"] == 0
        # A second tab that clicks Pick up too late is told so (it must not wait forever).
        tab2.send_json({"type": "pickup", "call_id": call_id})
        for _ in range(20):  # queue broadcasts may come first (1 per s at most, plus changes)
            m2 = tab2.receive_json()
            if m2["type"] != "queue":
                break
        assert m2 == {"type": "pickup_refused", "call_id": call_id}
        assert m["script"][0] == {"index": 0, "text": cap("airline_refund", "agent_line_1")}
        d.caption(cap("airline_refund", "agent_greeting"))
        d.wait_prompt_end(0.3)
        # Tester mic -> call audio.
        tone = (np.sin(2 * np.pi * 440 * np.arange(1600) / 8000) * 8000).astype("<i2")
        for _ in range(3):
            tab.send_bytes(tone.tobytes())
        loud = d.until(lambda m: m["event"] == "media" and
                       np.abs(d.audio[-1].astype(int)).max() > 4000, max_frames=500)
        assert loud
        # api audio -> tab (binary PCM16).
        pcm = (np.sin(2 * np.pi * 300 * np.arange(160) / 8000) * 6000).astype(np.int16)
        d.ws.send_text(json.dumps({"event": "media", "streamId": d.stream_id,
                                   "media": {"payload": base64.b64encode(ulaw_encode(pcm)).decode()}}))
        while True:
            msg = tab.receive()
            if msg.get("bytes"):
                got = np.frombuffer(msg["bytes"], "<i2")
                assert got.size == 160 and np.abs(got).max() > 4000
                break
        # Scripted line on demand.
        tab.send_json({"type": "next_line"})
        d.caption(cap("airline_refund", "agent_line_1"))
        while (m := tab.receive_json())["type"] != "line_played":
            pass
        assert m == {"type": "line_played", "index": 0, "next_index": 1}
        # api hangs up -> tab told.
        d.ws.send_text(json.dumps({"event": "hangup"}))
        assert d.wait_stop() == "remote_hangup"
        while (m := tab.receive_json())["type"] != "ended":
            pass
        assert m == {"type": "ended", "call_id": call_id, "reason": "remote_hangup"}
        d.ws.__exit__(None, None, None)


def test_chaos_drop_during_hold(client):
    d = dial(client, "airline_refund", {"seed": 99, "drop_at_s": 3})
    for digit in "132":
        d.caption()
        d.wait_prompt_end()
        d.press(digit)
    d.caption(cap("airline_refund", "queue_msg"))
    assert d.wait_stop() == "dropped"
    d.ws.__exit__(None, None, None)


def test_unknown_tree_is_busy(client):
    with client.websocket_connect("/ws/call") as ws:
        ws.send_text(json.dumps({"event": "dial", "to": "+911234567", "tree": "nope", "scenario": {}}))
        assert ws.receive_json()["reason"] == "busy"


def test_digit_in_gap_before_prompt_is_ignored(client):
    """A digit pressed in the silence before a menu prompt must not skip that prompt."""
    d = dial(client, "credit_card")
    for digit in "13":
        d.caption()
        d.wait_prompt_end()
        d.press(digit)
    d.caption(cap("credit_card", "otp_prompt"))
    d.wait_prompt_end()
    d.press("111111")
    d.caption(cap("credit_card", "otp_ok"))
    d.wait_prompt_end(0.3)          # inside the >= 1 s gap before dispute_menu
    d.press("1")
    d.caption(cap("credit_card", "dispute_menu"))
    hangup(d)


def test_stall_mid_tone_counts_one_digit(client):
    """A >= 250 ms arrival stall in the middle of a tone must not split it into two digits."""
    d = dial(client, "credit_card")
    for digit in "13":
        d.caption()
        d.wait_prompt_end()
        d.press(digit)
    d.caption(cap("credit_card", "otp_prompt"))
    d.wait_prompt_end()
    d.press("48")
    fr = tone_frames("9")
    send = lambda f: d.ws.send_text(json.dumps({"event": "media", "streamId": d.stream_id, "media": {
        "payload": base64.b64encode(ulaw_encode(f)).decode()}}))
    for f in fr[:3]:
        send(f)
    time.sleep(0.3)
    for f in fr[3:]:
        send(f)
    d.press("13")  # 5 keys so far, 6 wanted: the OTP must not be accepted yet
    n0 = len(d.captions)
    for _ in range(600):  # 12 s of call audio (incl. frames queued meanwhile), inside the 30 s timeout
        d.recv()
    assert len(d.captions) == n0, d.captions[n0:]
    d.press("7")
    d.caption(cap("credit_card", "otp_ok"))
    hangup(d)
