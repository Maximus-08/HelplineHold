"""REST + WebSocket contract tests (CONTRACTS §3) with a fake provider."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app, build_state
from test_rt_fakes import FakeProvider


@pytest.fixture()
def client():
    app.state.rt = build_state(settings=Settings(sim_speed=1.0), provider=FakeProvider())
    with TestClient(app) as c:
        yield c
    app.state.rt = None


def body(**kw):
    b = {"client_id": "11111111-1111-4111-8111-111111111111", "helpline_id": "airline_refund_demo",
         "number_id": "main", "goal": "refund_status"}
    b.update(kw)
    return b


def test_healthz_and_config(client):
    assert client.get("/healthz").json() == {"ok": True}
    cfg = client.get("/api/config").json()
    for k in ("telephony", "transcripts", "intent", "demo", "sim_speed", "version"):
        assert k in cfg
    assert cfg["telephony"] == "mock" and cfg["transcripts"] == "captions" and cfg["intent"] == "rules"


def test_helplines_shape(client):
    hs = client.get("/api/helplines").json()
    assert len(hs) == 3
    n = hs[0]["numbers"][0]
    for k in ("id", "e164", "type", "hours", "languages", "source_url", "source_domain", "verified_on", "open_now"):
        assert k in n
    assert hs[0]["simulated"] is True and {"id", "label"} <= set(hs[0]["goals"][0])


def test_intent(client):
    r = client.post("/api/intent", json={"text": "mujhe flight ka refund chahiye"}).json()
    assert r["candidates"] and r["candidates"][0]["helpline_id"] == "airline_refund_demo"
    c = r["candidates"][0]
    assert {"helpline_id", "display_name", "goal", "goal_label", "confidence"} <= set(c)
    assert isinstance(r["needs_pick"], bool)
    assert client.post("/api/intent", json={"text": ""}).status_code == 422
    assert client.post("/api/intent", json={"text": "hello"}).json() == {"candidates": [], "needs_pick": True}


@pytest.mark.parametrize("extra", [{"number": "+919876543210"}, {"e164": "+919876543210"}])
def test_raw_number_rejected(client, extra):
    assert client.post("/api/calls", json=body(**extra)).status_code == 422


@pytest.mark.parametrize("bad", [{"helpline_id": "nope"}, {"number_id": "nope"}, {"goal": "nope"},
                                 {"goal": "pf_transfer"}])
def test_unknown_ids_rejected(client, bad):
    assert client.post("/api/calls", json=body(**bad)).status_code == 422


def test_one_active_call_per_client_and_ws(client):
    r = client.post("/api/calls", json=body())
    assert r.status_code == 201
    call_id = r.json()["call_id"]
    assert client.post("/api/calls", json=body()).status_code == 409
    r2 = client.post("/api/calls", json=body(client_id="22222222-2222-4222-8222-222222222222"))
    assert r2.status_code == 201

    snap = client.get(f"/api/calls/{call_id}").json()
    assert snap["type"] == "snapshot" and snap["state"] == "DIALING"
    assert snap["helpline"]["id"] == "airline_refund_demo" and snap["goal"]["id"] == "refund_status"
    assert set(snap["number"]) == {"source_domain", "verified_on"}
    assert client.get("/api/calls/does-not-exist").status_code == 404

    with client.websocket_connect(f"/ws/calls/{call_id}") as ws:
        first = ws.receive_json()
        assert first["type"] == "snapshot" and "history" in first and "modes" in first
        ws.send_json({"type": "keypad", "digits": "5"})          # not allowed while DIALING
        err = ws.receive_json()
        assert err["type"] == "error" and "5" not in err["message"]
        ws.send_json({"type": "takeover"})
        seen = []
        while True:
            ev = ws.receive_json()
            seen.append(ev)
            if ev["type"] == "state_changed":
                break
        assert ev["state"] == "TAKEOVER" and ev["prev"] == "DIALING"
        assert all("t" in e and "ts" in e for e in seen)
        # a second client gets the history in its snapshot
        with client.websocket_connect(f"/ws/calls/{call_id}") as ws2:
            s2 = ws2.receive_json()
            assert s2["state"] == "TAKEOVER"
            assert any(e["type"] == "state_changed" for e in s2["history"])
        ws.send_json({"type": "hangup"})
        while True:
            ev = ws.receive_json()
            if ev["type"] == "summary":
                break
        assert ev["outcome"] == "takeover"
    # after hang-up the client can start a new call
    assert client.post("/api/calls", json=body()).status_code == 201


def test_ws_unknown_call(client):
    with client.websocket_connect("/ws/calls/nope") as ws:
        assert ws.receive_json()["type"] == "error"
