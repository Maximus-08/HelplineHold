"""ivr-sandbox: simulated Indian helplines (phone network + company + call centre).

    uvicorn app.main:app --host 0.0.0.0 --port 8100

Endpoints: GET /healthz, GET /directory, GET /debug/calls, WS /ws/call (CONTRACTS §2),
WS /ws/agent (CONTRACTS §4).
"""
from __future__ import annotations

import asyncio
import json
import logging
from collections import deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse

from . import timing
from .agents import AgentHub
from .audio import ClipStore
from .engine import Call, env_demo, env_speed, valid_digits
from . import trees as trees_mod
from .trees import TreeError, TreeSet, load_all

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("sandbox")


class State:
    trees: TreeSet | None = None
    store: ClipStore | None = None
    errors: list[str] = []
    hub = AgentHub()
    calls: dict[str, Call] = {}
    ended: deque = deque(maxlen=20)


S = State()


def load() -> None:
    S.errors = []
    try:
        S.trees = load_all(trees_mod.TREES_DIR)
    except TreeError as e:
        S.trees, S.store = None, None
        S.errors = [str(e)]
        log.error("tree validation failed: %s", e)
        return
    S.store = ClipStore(S.trees, trees_mod.AUDIO_DIR)
    if S.store.missing:
        S.errors = S.store.missing
        log.error("audio problems: %s", S.store.missing)
    else:
        log.info("loaded trees %s (SIM_SPEED=%s DEMO=%s)", sorted(S.trees.trees), env_speed(),
                 env_demo())


@asynccontextmanager
async def lifespan(_app: FastAPI):
    load()
    ticker = asyncio.create_task(S.hub.ticker())
    yield
    ticker.cancel()


app = FastAPI(title="ivr-sandbox", lifespan=lifespan)


@app.get("/healthz")
def healthz():
    if S.errors or S.trees is None:
        return JSONResponse({"ok": False, "errors": S.errors}, status_code=503)
    return {"ok": True, "trees": sorted(S.trees.trees)}


@app.get("/directory")
def directory():
    if S.trees is None:
        return JSONResponse([], status_code=503)
    return [{"e164": n, "tree": t.id, "display_name": t.display_name}
            for t in S.trees.trees.values() for n in t.numbers]


@app.get("/debug/calls")
def debug_calls():
    return [c.debug_view() for c in S.calls.values()] + list(S.ended)


@app.websocket("/ws/agent")
async def ws_agent(ws: WebSocket):
    await S.hub.serve(ws)


@app.websocket("/ws/call")
async def ws_call(ws: WebSocket):
    await ws.accept()
    try:
        first = json.loads(await ws.receive_text())
    except (WebSocketDisconnect, ValueError):
        return
    if first.get("event") != "dial" or S.trees is None or S.errors:
        await ws.send_text(json.dumps({"event": "stop", "streamId": None, "reason": "busy"}))
        await ws.close()
        return
    tree_id = first.get("tree") or S.trees.by_number.get(str(first.get("to")))
    tree = S.trees.trees.get(str(tree_id))
    if tree is None:
        log.info("dial to unknown tree/number (tree=%r to=%r): busy", first.get("tree"),
                 first.get("to"))
        await ws.send_text(json.dumps({"event": "stop", "streamId": None, "reason": "busy"}))
        await ws.close()
        return

    call = Call(ws, tree, S.trees, S.store, S.hub, first.get("scenario") or {})
    S.calls[call.id] = call
    log.info("call %s: dial %s (scenario %s)", call.id, tree.id, call.scenario)
    tasks: list[asyncio.Task] = []
    try:
        await call.send({"event": "ringing"})
        receiver = asyncio.create_task(_receive(call))
        tasks.append(receiver)
        ended_wait = asyncio.ensure_future(call.ended.wait())
        await asyncio.wait([ended_wait], timeout=timing.RING_DELAY_S / call.speed)
        ended_wait.cancel()
        if not call.ended.is_set():
            await call.send({"event": "start", "streamId": call.stream_id,
                             "start": {"callId": call.id, "streamId": call.stream_id,
                                       "mediaFormat": {"encoding": "audio/x-mulaw",
                                                       "sampleRate": 8000, "channels": 1}}})
            tasks.append(asyncio.create_task(call.pacer()))
            tasks.append(asyncio.create_task(_run_engine(call)))
            await call.ended.wait()
    except WebSocketDisconnect:
        call.finish("remote_hangup")
    finally:
        reason = call.stop_reason or "hangup"
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        S.hub.call_ended(call, reason)
        try:
            await call.send({"event": "stop", "streamId": call.stream_id, "reason": reason})
            await ws.close()
        except Exception:  # noqa: BLE001 - api already gone
            pass
        S.calls.pop(call.id, None)
        S.ended.appendleft(call.debug_view())
        log.info("call %s: stop (%s) after %.1f s audio, barge-in violations %d", call.id,
                 reason, call.frame * 0.02, call.barge_in_violations)


async def _run_engine(call: Call) -> None:
    try:
        await call.run()
    except asyncio.CancelledError:
        raise
    except Exception:  # noqa: BLE001
        log.exception("call %s: engine error", call.id)
        call.finish("hangup")


async def _receive(call: Call) -> None:
    ws = call.ws
    try:
        while True:
            msg = await ws.receive()
            if msg["type"] == "websocket.disconnect":
                break
            try:
                m = json.loads(msg.get("text") or "")
            except ValueError:
                continue  # ignore malformed / binary frames
            ev = m.get("event") if isinstance(m, dict) else None
            if ev == "media":
                call.on_media((m.get("media") or {}).get("payload", ""))
            elif ev == "sendDTMF":
                for d in valid_digits(m.get("digit", "")):
                    call.on_digit(d, "oob")
            elif ev == "hangup":
                log.info("call %s: api hung up", call.id)
                call.finish("remote_hangup")
                return
    except asyncio.CancelledError:
        raise
    except Exception:  # noqa: BLE001 - socket error
        pass
    call.finish("remote_hangup")
