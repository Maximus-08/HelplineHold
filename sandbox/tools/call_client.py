#!/usr/bin/env python3
"""Dial a sandbox tree over WebSocket (debugging the CONTRACTS §2 protocol).

    sandbox/.venv/bin/python sandbox/tools/call_client.py airline_refund
    sandbox/.venv/bin/python sandbox/tools/call_client.py airline_refund --script 1,3,2 --save out.wav
    sandbox/.venv/bin/python sandbox/tools/call_client.py credit_card --url ws://localhost:18100/ws/call

Prints events with call-audio timestamps. Type digits + Enter to press them (sent as
in-band DTMF tones, 100 ms on / 100 ms off); prefix with `o` (e.g. `o3`) to send an
out-of-band sendDTMF instead; `q` hangs up. `--script` presses the next digit group each
time a prompt ends (>= 0.7 s of silence after a caption), like the api does.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import sys
import time
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.dtmf import tone_frames  # noqa: E402
from app.g711 import ulaw_decode, ulaw_encode  # noqa: E402

import functools

print = functools.partial(print, flush=True)  # noqa: A001

try:
    import websockets
except ImportError:  # pragma: no cover
    sys.exit("pip install websockets")


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("tree")
    ap.add_argument("--url", default="ws://localhost:18100/ws/call")
    ap.add_argument("--to", default="")
    ap.add_argument("--script", default="", help="comma-separated digit groups, e.g. 1,3,2")
    ap.add_argument("--save", default="", help="write received audio to this WAV")
    ap.add_argument("--scenario", default="{}", help='JSON, e.g. \'{"drop_at_s": 5}\'')
    ap.add_argument("--max-s", type=float, default=0, help="hang up after this much call audio")
    ap.add_argument("--speed", type=float, default=1.0, help="pace outbound tones (SIM_SPEED)")
    args = ap.parse_args()

    script = [s for s in args.script.split(",") if s]
    received: list[np.ndarray] = []
    frames = 0
    silent_run = 0
    awaiting_press = False
    t0 = time.monotonic()

    def ts() -> str:
        return f"[audio {frames * 0.02:7.2f}s | wall {time.monotonic() - t0:6.2f}s]"

    async with websockets.connect(args.url, max_size=None) as ws:
        await ws.send(json.dumps({"event": "dial", "to": args.to, "tree": args.tree,
                                  "scenario": json.loads(args.scenario)}))
        stream_id = None

        async def press(digits: str) -> None:
            for f in tone_frames(digits):
                await ws.send(json.dumps({"event": "media", "streamId": stream_id,
                                          "media": {"payload": base64.b64encode(ulaw_encode(f)).decode()}}))
                await asyncio.sleep(0.02 / args.speed)
            print(f"{ts()} >> pressed {digits} (in-band)")

        async def stdin_loop() -> None:
            loop = asyncio.get_running_loop()
            while True:
                line = (await loop.run_in_executor(None, sys.stdin.readline))
                if not line:
                    return
                line = line.strip()
                if line == "q":
                    await ws.send(json.dumps({"event": "hangup"}))
                    return
                if line.startswith("o"):
                    await ws.send(json.dumps({"event": "sendDTMF", "digit": line[1:]}))
                    print(f"{ts()} >> sendDTMF {line[1:]}")
                elif line:
                    await press(line)

        stdin_task = asyncio.create_task(stdin_loop()) if sys.stdin.isatty() else None
        try:
            async for raw in ws:
                m = json.loads(raw)
                ev = m.get("event")
                if ev == "media":
                    pcm = ulaw_decode(base64.b64decode(m["media"]["payload"]))
                    received.append(pcm)
                    frames += 1
                    loud = np.sqrt(np.mean(pcm.astype(np.float64) ** 2)) > 100
                    silent_run = 0 if loud else silent_run + 1
                    if args.max_s and frames * 0.02 >= args.max_s:
                        await ws.send(json.dumps({"event": "hangup"}))
                        args.max_s = 0
                    if awaiting_press and script and silent_run >= 35:
                        awaiting_press = False
                        asyncio.create_task(press(script.pop(0)))
                elif ev == "caption":
                    print(f"{ts()} caption [{m['lang']}] {m['text']}")
                    awaiting_press = True
                    silent_run = 0
                elif ev == "start":
                    stream_id = m["streamId"]
                    print(f"{ts()} start callId={m['start']['callId']}")
                elif ev == "stop":
                    print(f"{ts()} stop reason={m.get('reason')}")
                    break
                else:
                    print(f"{ts()} {m}")
        finally:
            if stdin_task:
                stdin_task.cancel()
    if args.save and received:
        with wave.open(args.save, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(8000)
            w.writeframes(np.concatenate(received).astype("<i2").tobytes())
        print(f"saved {len(received) * 0.02:.1f} s to {args.save}")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
