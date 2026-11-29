"""MockIVRProvider against an in-process fake sandbox speaking CONTRACTS §2."""
from __future__ import annotations

import asyncio
import base64
import json
import time

import numpy as np
import pytest
import websockets

from app import dtmf
from app.directory import load_directory
from app.g711 import silence_frame, ulaw_decode, ulaw_encode
from app.providers.base import ProviderEvent
from app.providers.mock import ClipLibrary, MockIVRProvider


def test_clip_library_placeholder_when_missing(tmp_path):
    lib = ClipLibrary.load(tmp_path)
    assert {"disclosure_hi", "disclosure_en"} <= lib.placeholders
    with pytest.raises(ValueError):
        lib.get("anything_else")


def test_mock_provider_protocol_roundtrip():
    async def go():
        received: list[dict] = []
        got_dtmf = asyncio.Event()

        async def handler(ws):
            dial = json.loads(await ws.recv())
            received.append(dial)
            await ws.send(json.dumps({"event": "ringing"}))
            await ws.send(json.dumps({"event": "start", "streamId": "s1", "start": {"callId": "x"}}))
            await ws.send(json.dumps({"event": "caption", "streamId": "s1", "text": "Hello", "lang": "en"}))
            tone = np.full(160, 1000, dtype=np.int16)
            for i, fr in enumerate([silence_frame(), ulaw_encode(tone)]):
                await ws.send(json.dumps({"event": "media", "streamId": "s1", "sequenceNumber": str(i),
                                          "media": {"timestamp": str(20 * i),
                                                    "payload": base64.b64encode(fr).decode()}}))
            n_media = 0
            async for raw in ws:
                m = json.loads(raw)
                received.append(m)
                if m["event"] == "media":
                    n_media += 1
                    if n_media == len(dtmf.tone_frames("3")):
                        got_dtmf.set()
                if m["event"] == "hangup":
                    await ws.send(json.dumps({"event": "stop", "streamId": "s1", "reason": "remote_hangup"}))
                    return

        async with websockets.serve(handler, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            lib = ClipLibrary({"disclosure_hi": np.zeros(320, dtype=np.int16)}, set())
            prov = MockIVRProvider(load_directory(), f"ws://127.0.0.1:{port}", sim_speed=10, clips=lib)
            h = await prov.dial("airline_refund_demo", "main")
            tapped = []
            prov.set_outbound_tap(h, tapped.append)
            items = []
            it = prov.stream(h).__aiter__()
            while len(items) < 5:
                items.append(await asyncio.wait_for(it.__anext__(), 2))
            kinds = [i.kind if isinstance(i, ProviderEvent) else "frame" for i in items]
            assert kinds == ["ringing", "answered", "caption", "frame", "frame"]
            assert items[2].data == {"text": "Hello", "lang": "en"}
            assert items[3].dtype == np.int16 and len(items[3]) == 160
            assert abs(int(items[4][0]) - 1000) < 100

            t0 = time.monotonic()
            await prov.send_dtmf(h, "3")
            await asyncio.wait_for(got_dtmf.wait(), 3)
            # 10 frames at 20 ms / SIM_SPEED 10 = ~20 ms; must not be instantaneous bursts beyond reason
            assert time.monotonic() - t0 < 1.0
            assert len(tapped) == len(dtmf.tone_frames("3"))
            h.meta["dtmf_private"] = True
            await prov.send_dtmf(h, "9")                     # user keypad: not tapped into Listen-in
            await asyncio.sleep(0.2)
            assert len(tapped) == len(dtmf.tone_frames("3"))
            h.meta["dtmf_private"] = False
            await asyncio.wait_for(prov.play(h, "disclosure_hi"), 2)
            with pytest.raises(ValueError):
                await prov.play(h, "free_text")
            await prov.hangup(h)
            rest = []
            async for i in prov.stream(h):
                rest.append(i)
            assert any(isinstance(i, ProviderEvent) and i.kind == "ended" for i in rest)
        assert received[0] == {"event": "dial", "to": "+9118005550101", "tree": "airline_refund", "scenario": {}}
        media = [m for m in received if m["event"] == "media"]
        assert media and all(len(base64.b64decode(m["media"]["payload"])) == 160 for m in media)
        assert media[0]["streamId"] == "s1"
        pcm = ulaw_decode(base64.b64decode(media[0]["media"]["payload"]))
        assert np.abs(pcm).max() > 1000                       # a real tone went out
        assert received[-1] == {"event": "hangup"}
    asyncio.run(go())


def test_dial_rejects_unknown_ids():
    prov = MockIVRProvider(load_directory(), "ws://127.0.0.1:1", clips=ClipLibrary({}, set()))
    with pytest.raises(Exception):
        asyncio.run(prov.dial("nope", "main"))
