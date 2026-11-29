"""FastAPI app: REST + WebSocket per CONTRACTS §3. Owner: api-runtime.

In-memory only (API-13). One active call per client_id. dial() only ever sees directory ids.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from .config import Settings, load_settings
from .cost import Pricing
from .detectors.vad import SpeechProb
from .directory import Directory, load_directory
from .events import now_ms
from .intent import PICK_THRESHOLD, RuleIntentParser
from .logging_setup import install_redaction, setup_logging
from .providers.base import TelephonyProvider
from .providers.mock import ClipLibrary, MockIVRProvider
from .session import CallSession

log = logging.getLogger("api")


# ----------------------------------------------------------------------------- state

class AppState:
    def __init__(self, settings: Settings, directory: Directory, pricing: Pricing,
                 provider: TelephonyProvider, vad_mode: str | None) -> None:
        self.settings = settings
        self.directory = directory
        self.pricing = pricing
        self.provider = provider
        self.vad_mode = vad_mode
        self.sessions: dict[str, CallSession] = {}
        self.active_by_client: dict[str, str] = {}
        self.intent = RuleIntentParser(directory)

    def modes(self) -> dict:
        m = {
            "telephony": "mock" if self.settings.telephony_provider == "mock" else "live",
            "transcripts": "captions",
            "intent": "rules",
            "demo": self.settings.demo,
            "sim_speed": self.settings.sim_speed_json,
            "version": self.settings.version,
        }
        if self.vad_mode:
            m["vad"] = self.vad_mode
        return m

    def release(self, session: CallSession) -> None:
        if self.active_by_client.get(session.client_id) == session.call_id:
            del self.active_by_client[session.client_id]

    def prune(self) -> None:
        """Forget sessions that ended more than ended_session_ttl_s (÷ SIM_SPEED) ago."""
        cutoff = time.monotonic() - self.settings.wall(self.settings.ended_session_ttl_s)
        for cid, s in list(self.sessions.items()):
            if s.terminal and s.ended_at is not None and s.ended_at <= cutoff:
                del self.sessions[cid]

    def active_calls(self) -> int:
        return sum(1 for s in self.sessions.values() if not s.terminal)


def _vad_mode() -> str | None:
    try:
        return str(SpeechProb().mode)
    except Exception:
        log.warning("VAD unavailable for /api/config", exc_info=True)
        return None


def _scenario_from_env() -> dict:
    raw = os.environ.get("SANDBOX_SCENARIO")
    if not raw:
        return {}
    try:
        v = json.loads(raw)
        return v if isinstance(v, dict) else {}
    except ValueError:
        log.warning("SANDBOX_SCENARIO is not JSON; ignored")
        return {}


def build_state(settings: Settings | None = None, directory: Directory | None = None,
                provider: TelephonyProvider | None = None) -> AppState:
    settings = settings or load_settings()
    directory = directory or load_directory()          # invalid data -> exception -> no boot (API-1)
    pricing = Pricing.load()
    if provider is None:
        clips = ClipLibrary.load()
        if clips.placeholders:
            log.warning("disclosure clips missing; using placeholder beeps",
                        extra={"clips": sorted(clips.placeholders)})
        provider = MockIVRProvider(directory, settings.sandbox_ws_url, settings.sim_speed, clips)
    return AppState(settings, directory, pricing, provider, _vad_mode())


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    if getattr(app.state, "rt", None) is None:
        app.state.rt = build_state()
    install_redaction()
    st: AppState = app.state.rt
    log.info("api ready", extra={"modes": st.modes(), "sandbox": st.settings.sandbox_ws_url,
                                 "helplines": len(st.directory.helplines)})
    yield
    for s in list(st.sessions.values()):
        if not s.terminal:
            await s.hangup()


app = FastAPI(title="Helpline Hold Agent api", version="0.1.0", lifespan=lifespan)


def rt() -> AppState:
    return app.state.rt


# ----------------------------------------------------------------------------- REST

class IntentReq(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=500)


class CreateCallReq(BaseModel):
    model_config = ConfigDict(extra="forbid")      # a raw `number` / `e164` -> 422 (SPEC §7)
    client_id: str = Field(min_length=1, max_length=64)
    helpline_id: str = Field(min_length=1, max_length=100)
    number_id: str = Field(min_length=1, max_length=100)
    goal: str = Field(min_length=1, max_length=100)


@app.get("/healthz")
async def healthz():
    return {"ok": True}


@app.get("/api/config")
async def config():
    return rt().modes()


@app.get("/api/helplines")
async def helplines():
    out = []
    for h in rt().directory.helplines:
        nums = []
        for n in h.numbers:
            try:
                open_now = n.open_at()
            except Exception:
                open_now = True
            nums.append({"id": n.id, "e164": n.e164, "type": n.type, "hours": n.hours,
                         "languages": n.languages, "source_url": n.source_url,
                         "source_domain": n.source_domain, "verified_on": n.verified_on.isoformat(),
                         "open_now": open_now})
        out.append({"id": h.id, "display_name": h.display_name, "category": h.category,
                    "simulated": h.simulated, "goals": [{"id": g.id, "label": g.label} for g in h.goals],
                    "numbers": nums})
    return out


@app.post("/api/intent")
async def intent(req: IntentReq):
    st = rt()
    cands = st.intent.parse(req.text)[:3]
    out = []
    for c in cands:
        h = st.directory.get(c.helpline_id)
        g = h.goal(c.goal) if h else None
        if h is None or g is None:
            continue
        out.append({"helpline_id": h.id, "display_name": h.display_name, "goal": g.id,
                    "goal_label": g.label, "confidence": round(float(c.confidence), 3)})
    out.sort(key=lambda c: c["confidence"], reverse=True)
    return {"candidates": out, "needs_pick": (not out) or out[0]["confidence"] < PICK_THRESHOLD}


def _unprocessable(field: str, msg: str) -> HTTPException:
    return HTTPException(status_code=422, detail=[{"loc": ["body", field], "msg": msg, "type": "value_error"}])


@app.post("/api/calls", status_code=201)
async def create_call(req: CreateCallReq):
    st = rt()
    h = st.directory.get(req.helpline_id)
    if h is None:
        raise _unprocessable("helpline_id", "unknown helpline")
    resolved = st.directory.resolve(req.helpline_id, req.number_id)
    if resolved is None:
        raise _unprocessable("number_id", "unknown number for this helpline")
    goal = h.goal(req.goal)
    if goal is None:
        raise _unprocessable("goal", "unknown goal for this helpline")
    st.prune()
    existing = st.active_by_client.get(req.client_id)
    if existing and existing in st.sessions and not st.sessions[existing].terminal:
        return JSONResponse(status_code=409, content={"detail": "this client already has an active call",
                                                      "call_id": existing})
    if st.active_calls() >= st.settings.max_active_calls:
        return JSONResponse(status_code=429, content={
            "detail": f"Too many calls in progress right now (limit {st.settings.max_active_calls}). "
                      f"Please try again in a few minutes."})
    _, number = resolved
    call_id = str(uuid.uuid4())
    session = CallSession(call_id=call_id, client_id=req.client_id, helpline=h, number=number, goal=goal,
                          provider=st.provider, settings=st.settings, modes=st.modes(), pricing=st.pricing,
                          on_finished=st.release, scenario=_scenario_from_env())
    st.sessions[call_id] = session
    st.active_by_client[req.client_id] = call_id
    log.info("call created", extra={"call_id": call_id, "helpline": h.id, "number_id": number.id,
                                    "goal": goal.id})
    session.start()
    return {"call_id": call_id}


@app.get("/api/calls/{call_id}")
async def get_call(call_id: str):
    s = rt().sessions.get(call_id)
    if s is None:
        raise HTTPException(status_code=404, detail="unknown call")
    return s.snapshot()


# ----------------------------------------------------------------------------- WebSocket

@app.websocket("/ws/calls/{call_id}")
async def call_ws(ws: WebSocket, call_id: str):
    await ws.accept()
    s = rt().sessions.get(call_id)
    if s is None:
        await ws.send_text(json.dumps({"type": "error", "message": "unknown call"}))
        await ws.close(code=4404)
        return
    sub, snap = s.bus.subscribe(s.snapshot)

    async def sender() -> None:
        await ws.send_text(json.dumps(snap, ensure_ascii=False))
        while True:
            item = await sub.queue.get()
            sub.took(item)
            if isinstance(item, (bytes, bytearray)):
                await ws.send_bytes(bytes(item))
            else:
                await ws.send_text(json.dumps(item, ensure_ascii=False))

    send_task = asyncio.create_task(sender())
    try:
        while True:
            recv = asyncio.create_task(ws.receive())
            done, _ = await asyncio.wait({recv, send_task}, return_when=asyncio.FIRST_COMPLETED)
            if send_task in done:
                recv.cancel()
                break
            msg = recv.result()
            if msg.get("type") == "websocket.disconnect":
                break
            if msg.get("bytes") is not None:
                await s.user_audio(msg["bytes"])
                continue
            text = msg.get("text")
            if text is None:
                continue
            reply = await _command(s, sub, text)
            if reply is not None:
                reply.setdefault("t", round(s._t(), 3))
                reply.setdefault("ts", now_ms())
                sub.put_event(reply)
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        s.bus.unsubscribe(sub)
        send_task.cancel()


async def _command(s: CallSession, sub, text: str) -> dict | None:
    # Never log `text`: a keypad command carries the user's digits.
    try:
        cmd = json.loads(text)
    except ValueError:
        return {"type": "error", "message": "commands are JSON objects"}
    if not isinstance(cmd, dict):
        return {"type": "error", "message": "commands are JSON objects"}
    kind = cmd.get("type")
    if kind == "takeover":
        await s.takeover()
    elif kind == "hangup":
        await s.hangup()
    elif kind == "keypad":
        reply = await s.keypad(cmd.get("digits"))
        cmd.clear()
        return reply
    elif kind == "auth_done":
        await s.auth_done()
    elif kind == "listen":
        sub.listen = bool(cmd.get("on"))
    else:
        return {"type": "error", "message": f"unknown command type {str(kind)[:32]!r}"}
    return None
