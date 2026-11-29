"""MockIVRProvider: client side of the api <-> ivr-sandbox protocol (CONTRACTS §2).

One WebSocket per call to SANDBOX_WS_URL. Inbound μ-law media -> int16 160-sample frames;
captions -> ProviderEvent. Outbound: one queue per call, paced at 20 ms / SIM_SPEED, sent
only when there is audio. Keys are pressed in-band (DTMF tones from app.dtmf) so the
sandbox's Goertzel decoder does real DSP. play() accepts only pre-rendered clip ids.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import uuid
import wave
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import AsyncIterator, Callable, Literal

import numpy as np

from .. import dtmf
from ..directory import Directory
from ..g711 import FRAME_SAMPLES, SAMPLE_RATE, ulaw_decode, ulaw_encode
from .base import DISCLOSURE_CLIPS, CallHandle, ProviderEvent

log = logging.getLogger("provider.mock")

ASSETS_DIR = Path(__file__).resolve().parents[2] / "assets"
MIC_BACKLOG_FRAMES = 25          # 500 ms; older user-mic frames are dropped to keep latency low


class DialError(Exception):
    pass


# ---------------------------------------------------------------------------- clips

def _read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as w:
        fmt = (w.getnchannels(), w.getsampwidth(), w.getframerate())
        if fmt != (1, 2, SAMPLE_RATE):
            raise ValueError(f"{path.name}: need 8 kHz mono 16-bit PCM, got "
                             f"{fmt[2]} Hz, {fmt[0]} ch, {fmt[1] * 8}-bit")
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.int16)


def _beep(seconds: float = 0.4, hz: float = 440.0) -> np.ndarray:
    t = np.arange(int(SAMPLE_RATE * seconds)) / SAMPLE_RATE
    return (0.25 * 32767 * np.sin(2 * np.pi * hz * t)).astype(np.int16)


def frames_of(pcm: np.ndarray) -> list[np.ndarray]:
    pcm = np.asarray(pcm, dtype=np.int16)
    pad = (-len(pcm)) % FRAME_SAMPLES
    if pad:
        pcm = np.concatenate([pcm, np.zeros(pad, dtype=np.int16)])
    return [pcm[i:i + FRAME_SAMPLES].copy() for i in range(0, len(pcm), FRAME_SAMPLES)]


class ClipLibrary:
    """Pre-rendered clips the api may play into a call (SPEC §7 "no impersonation").

    Reads api/assets/clips.json, shaped {clip_id: {"file", "caption", "lang"}} (written by the
    sandbox agent's generator). WAVs must be 8 kHz mono 16-bit. A missing disclosure clip
    gets a placeholder beep (with a warning) so the app still boots.
    """

    def __init__(self, clips: dict[str, np.ndarray], placeholders: set[str]) -> None:
        self.clips = clips
        self.placeholders = placeholders

    @classmethod
    def load(cls, assets_dir: Path = ASSETS_DIR) -> "ClipLibrary":
        manifest = assets_dir / "clips.json"
        entries = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else {}
        files = {cid: Path(e["file"]).name for cid, e in entries.items()}
        for cid in DISCLOSURE_CLIPS:
            files.setdefault(cid, f"{cid}.wav")
        clips: dict[str, np.ndarray] = {}
        placeholders: set[str] = set()
        for cid, fname in files.items():
            p = assets_dir / fname
            if p.exists():
                clips[cid] = _read_wav(p)
            elif cid in DISCLOSURE_CLIPS:
                log.warning("clip missing, using a placeholder beep", extra={"clip_id": cid, "file": str(p)})
                clips[cid] = _beep()
                placeholders.add(cid)
            else:
                log.warning("clip missing, skipped", extra={"clip_id": cid, "file": str(p)})
        return cls(clips, placeholders)

    def get(self, clip_id: str) -> np.ndarray:
        if clip_id not in self.clips:
            raise ValueError(f"play() accepts only pre-rendered clip ids; unknown clip {clip_id!r}")
        return self.clips[clip_id]


# ---------------------------------------------------------------------------- provider

OutKind = Literal["tone", "clip", "user"]   # automated DTMF / disclosure clip / user keypad DTMF


@dataclass
class _Out:
    frame: np.ndarray
    kind: OutKind
    done: asyncio.Future | None = None

    @property
    def tap(self) -> bool:          # goes to Listen-in: our automated audio, never the user's keys
        return self.kind != "user"


@dataclass
class _Call:
    handle: CallHandle
    ws: object
    inbound: asyncio.Queue = field(default_factory=asyncio.Queue)
    out_q: deque = field(default_factory=deque)     # tones + clips in order; mixed with mic_q
    mic_q: deque = field(default_factory=lambda: deque(maxlen=MIC_BACKLOG_FRAMES))
    wake: asyncio.Event = field(default_factory=asyncio.Event)
    stream_id: str = ""
    tap: Callable[[np.ndarray], None] | None = None
    closed: bool = False
    ended_sent: bool = False
    tasks: list = field(default_factory=list)


class MockIVRProvider:
    name = "mock"

    def __init__(self, directory: Directory, ws_url: str, sim_speed: float = 1.0,
                 clips: ClipLibrary | None = None, connect: Callable | None = None) -> None:
        self.directory = directory
        self.ws_url = ws_url
        self.sim_speed = sim_speed
        self.clips = clips or ClipLibrary.load()
        self._connect = connect
        self._calls: dict[str, _Call] = {}

    # -- dialing -----------------------------------------------------------------
    async def dial(self, helpline_id: str, number_id: str, scenario: dict | None = None) -> CallHandle:
        resolved = self.directory.resolve(helpline_id, number_id)
        if resolved is None:
            raise DialError("dial() accepts only (helpline_id, number_id) pairs from the directory")
        helpline, number = resolved
        if not helpline.sandbox_tree:
            raise DialError(f"helpline {helpline_id} has no sandbox_tree; the mock cannot dial it")
        try:
            if self._connect is not None:
                ws = await self._connect(self.ws_url)
            else:
                import websockets
                ws = await websockets.connect(self.ws_url, open_timeout=5, max_size=2**20)
        except Exception as e:
            raise DialError(f"cannot reach the IVR sandbox at {self.ws_url}: {e.__class__.__name__}") from e
        try:
            await ws.send(json.dumps({"event": "dial", "to": number.e164, "tree": helpline.sandbox_tree,
                                      "scenario": scenario or {}}))
        except Exception as e:
            try:
                await ws.close()
            except Exception:
                pass
            raise DialError(f"cannot send dial to the IVR sandbox: {e.__class__.__name__}") from e
        handle = CallHandle(call_id=str(uuid.uuid4()), helpline_id=helpline_id, number_id=number_id)
        c = _Call(handle=handle, ws=ws)
        self._calls[handle.call_id] = c
        c.tasks = [asyncio.create_task(self._reader(c)), asyncio.create_task(self._writer(c))]
        log.info("dialed", extra={"provider_call": handle.call_id, "tree": helpline.sandbox_tree})
        return handle

    def _c(self, call: CallHandle) -> _Call:
        c = self._calls.get(call.call_id)
        if c is None:
            raise KeyError("unknown call handle")
        return c

    # -- inbound -----------------------------------------------------------------
    async def _reader(self, c: _Call) -> None:
        try:
            async for raw in c.ws:
                if isinstance(raw, (bytes, bytearray)):
                    continue
                try:
                    if self._on_message(c, raw):
                        break
                except Exception as e:      # one malformed message must not end the call
                    log.warning("malformed sandbox message skipped", extra={"err": e.__class__.__name__})
        except Exception as e:
            log.info("sandbox stream closed", extra={"err": e.__class__.__name__})
        finally:
            if not c.ended_sent:
                c.ended_sent = True
                c.inbound.put_nowait(ProviderEvent("ended", {"reason": "connection_lost"}))
            c.inbound.put_nowait(None)
            await self._close(c)

    def _on_message(self, c: _Call, raw: str) -> bool:
        """Handle one sandbox text frame. True when the call is over (`stop`)."""
        q = c.inbound
        msg = json.loads(raw)
        if not isinstance(msg, dict):
            raise ValueError("not a JSON object")
        ev = msg.get("event")
        if ev == "media":
            payload = (msg.get("media") or {}).get("payload")
            if payload:
                pcm = ulaw_decode(base64.b64decode(payload, validate=True))
                for i in range(0, len(pcm) - FRAME_SAMPLES + 1, FRAME_SAMPLES):
                    q.put_nowait(pcm[i:i + FRAME_SAMPLES].copy())
        elif ev == "caption":
            q.put_nowait(ProviderEvent("caption", {"text": msg.get("text") or "",
                                                   "lang": msg.get("lang") or "hi"}))
        elif ev == "ringing":
            q.put_nowait(ProviderEvent("ringing"))
        elif ev == "start":
            c.stream_id = msg.get("streamId") or ""
            q.put_nowait(ProviderEvent("answered", {"stream_id": c.stream_id}))
        elif ev == "stop":
            reason = msg.get("reason") or "hangup"
            kind = {"dropped": "dropped", "busy": "busy"}.get(reason, "ended")
            c.ended_sent = True
            q.put_nowait(ProviderEvent(kind, {"reason": reason}))
            return True
        return False

    async def stream(self, call: CallHandle) -> AsyncIterator[np.ndarray | ProviderEvent]:
        q = self._c(call).inbound
        while True:
            item = await q.get()
            if item is None:
                return
            yield item

    # -- outbound ----------------------------------------------------------------
    async def _writer(self, c: _Call) -> None:
        loop = asyncio.get_running_loop()
        period = 0.02 / self.sim_speed
        next_t = loop.time()
        try:
            while not c.closed:
                if not c.out_q and not c.mic_q:
                    c.wake.clear()
                    await c.wake.wait()
                    next_t = loop.time()
                    continue
                out: _Out | None = c.out_q.popleft() if c.out_q else None
                mic = c.mic_q.popleft() if c.mic_q else None
                if out is not None and mic is not None:
                    frame = np.clip(out.frame.astype(np.int32) + mic.astype(np.int32), -32768, 32767).astype(np.int16)
                else:
                    frame = out.frame if out is not None else mic
                payload = base64.b64encode(ulaw_encode(frame)).decode("ascii")
                await c.ws.send(json.dumps({"event": "media", "streamId": c.stream_id,
                                            "media": {"payload": payload}}))
                if out is not None:
                    if out.tap and c.tap is not None:
                        try:
                            c.tap(out.frame)
                        except Exception:
                            log.exception("outbound tap failed")
                    if out.done is not None and not out.done.done():
                        out.done.set_result(None)
                next_t += period
                delay = next_t - loop.time()
                if delay > 0:
                    await asyncio.sleep(delay)
                elif delay < -0.25:
                    next_t = loop.time()
        except Exception as e:
            if not c.closed:
                log.info("sandbox writer stopped", extra={"err": e.__class__.__name__})
        finally:
            self._drop(c, ("tone", "clip", "user"))

    @staticmethod
    def _drop(c: _Call, kinds: tuple[OutKind, ...]) -> None:
        """Remove queued frames of these kinds; resolve their completion futures."""
        keep: deque = deque()
        for o in c.out_q:
            if o.kind in kinds:
                if o.done is not None and not o.done.done():
                    o.done.set_result(None)
            else:
                keep.append(o)
        c.out_q = keep

    def _enqueue(self, c: _Call, frames: list[np.ndarray], kind: OutKind) -> asyncio.Future | None:
        if c.closed or not frames:
            return None
        fut = asyncio.get_running_loop().create_future()
        for i, f in enumerate(frames):
            c.out_q.append(_Out(f, kind, fut if i == len(frames) - 1 else None))
        c.wake.set()
        return fut

    async def send_dtmf(self, call: CallHandle, digits: str) -> None:
        """In-band tones. Call only through GuardedProvider. A user keypad send sets
        call.meta["dtmf_private"]: those tones are kept out of Listen-in (never echoed)
        and are never dropped by clear_automation()."""
        c = self._c(call)
        kind: OutKind = "user" if call.meta.get("dtmf_private", False) else "tone"
        self._enqueue(c, list(dtmf.tone_frames(digits)), kind)

    async def play(self, call: CallHandle, clip_id: str) -> None:
        """Play a pre-rendered clip; returns when its last frame has been sent (or dropped)."""
        pcm = self.clips.get(clip_id)          # raises for anything not pre-rendered
        c = self._c(call)
        fut = self._enqueue(c, frames_of(pcm), "clip")
        if fut is not None:
            await fut

    async def send_audio(self, call: CallHandle, pcm: np.ndarray) -> None:
        c = self._c(call)
        if c.closed:
            return
        for f in frames_of(pcm):
            c.mic_q.append(f)
        c.wake.set()

    def clear_automation(self, call: CallHandle, *, tones_only: bool = False) -> None:
        c = self._calls.get(call.call_id)
        if c is not None:
            self._drop(c, ("tone",) if tones_only else ("tone", "clip"))

    def set_outbound_tap(self, call: CallHandle, tap: Callable[[np.ndarray], None] | None) -> None:
        self._c(call).tap = tap

    async def hangup(self, call: CallHandle) -> None:
        c = self._calls.get(call.call_id)
        if c is None or c.closed:
            return
        try:
            await c.ws.send(json.dumps({"event": "hangup"}))
        except Exception:
            pass
        # give the sandbox a moment to answer with `stop`, then close
        reader = c.tasks[0] if c.tasks else None
        if reader is not None:
            try:
                await asyncio.wait_for(asyncio.shield(reader), timeout=2.0)
            except Exception:
                pass
        await self._close(c)

    async def _close(self, c: _Call) -> None:
        if c.closed:
            return
        c.closed = True
        c.wake.set()
        self._drop(c, ("tone", "clip", "user"))
        try:
            await c.ws.close()
        except Exception:
            pass
        if not c.ended_sent:
            c.ended_sent = True
            c.inbound.put_nowait(ProviderEvent("ended", {"reason": "remote_hangup"}))
            c.inbound.put_nowait(None)

    def forget(self, call: CallHandle) -> None:
        """Drop a finished call's bookkeeping (the session calls this after hangup)."""
        c = self._calls.get(call.call_id)
        if c is not None and c.closed:
            self._calls.pop(call.call_id, None)
