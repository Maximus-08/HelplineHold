#!/usr/bin/env python3
"""End-to-end scenario runner (SPEC §10 T2-T4). Public API only: no imports from the app.

  python scenario.py --base http://localhost:8080 --scenario airline|pf|card|all

For each scenario: POST /api/intent with a fixed phrase, POST /api/calls, follow the WS event
stream, print a timeline, assert the expected path, hang up. Exits non-zero on any failure.
Dependencies: httpx, websockets, stdlib.

  airline: NAVIGATING -> HOLD -> HANDOFF, with >= 1 announcement_repeat
  pf:      loop alert + TAKEOVER
  card:    AUTH_WALL; types the OTP 482913 as six keypad messages, then auth_done; no automated
           dtmf_sent between auth_wall and the user's keypad; then HANDOFF
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
import uuid

import httpx
import websockets

OTP = "482913"   # CI greps every container log for this string after the run

SCENARIOS = {
    "airline": {"phrase": "mujhe flight ka refund chahiye", "helpline": "airline_refund_demo"},
    "pf": {"phrase": "mera PF transfer karna hai, naukri badli hai", "helpline": "pf_transfer_demo"},
    "card": {"phrase": "credit card par galat charge laga hai, vivad darj karna hai", "helpline": "credit_card_demo"},
}


class Fail(Exception):
    pass


def fmt(ev: dict) -> str:
    t = ev.get("type")
    if t == "state_changed":
        return f"STATE {ev.get('prev')} -> {ev.get('state')}  ({ev.get('reason')})"
    if t == "caption":
        rep = " [repeat, skipped]" if ev.get("repeat") else ""
        return f"caption[{ev.get('speaker')}]{rep}: {ev.get('text')}"
    if t == "menu_step":
        return f"menu_step press {ev.get('digit')} -> {ev.get('option_label')!r} ({ev.get('reason')})"
    if t == "dtmf_sent":
        if ev.get("by") == "user":
            return f"dtmf_sent by user: {ev.get('count')} digit(s), redacted={ev.get('redacted')}"
        return f"dtmf_sent by agent: {ev.get('digits')}"
    if t == "human_score":
        return f"human_score {ev.get('score')} {ev.get('decision')} {ev.get('reasons')}"
    if t == "cost_update":
        return (f"cost stt={ev.get('stt_seconds')}s naive={ev.get('naive_stt_seconds')}s "
                f"INR {ev.get('inr_estimate')} vs {ev.get('naive_inr_estimate')}")
    rest = {k: v for k, v in ev.items() if k not in ("type", "t", "ts")}
    return f"{t} {json.dumps(rest, ensure_ascii=False)}"


async def run_scenario(base: str, name: str, cfg: dict, verbose: bool) -> None:
    spec = SCENARIOS[name]
    sim = float(cfg.get("sim_speed") or 1)
    audio_budget = 260.0 if cfg.get("demo") else 480.0      # seconds of call audio the path needs
    timeout = audio_budget / sim + 30.0
    print(f"\n=== {name}: '{spec['phrase']}' (SIM_SPEED={sim:g}, timeout {timeout:.0f}s)")

    async with httpx.AsyncClient(base_url=base, timeout=10) as http:
        r = await http.post("/api/intent", json={"text": spec["phrase"]})
        r.raise_for_status()
        intent = r.json()
        if not intent.get("candidates"):
            raise Fail("intent returned no candidates")
        top = intent["candidates"][0]
        print(f"intent -> {top['helpline_id']} / {top['goal']} (confidence {top['confidence']}, "
              f"needs_pick={intent['needs_pick']})")
        if top["helpline_id"] != spec["helpline"]:
            raise Fail(f"intent picked {top['helpline_id']}, expected {spec['helpline']}")
        helplines = (await http.get("/api/helplines")).json()
        h = next(x for x in helplines if x["id"] == top["helpline_id"])
        number_id = h["numbers"][0]["id"]
        r = await http.post("/api/calls", json={"client_id": str(uuid.uuid4()), "helpline_id": h["id"],
                                                "number_id": number_id, "goal": top["goal"]})
        if r.status_code != 201:
            raise Fail(f"POST /api/calls -> {r.status_code} {r.text}")
        call_id = r.json()["call_id"]

    ws_url = base.replace("https://", "wss://").replace("http://", "ws://").rstrip("/") + f"/ws/calls/{call_id}"
    states: list[str] = []
    repeats = 0
    loop_alert = False
    auth_seen = False
    automated_after_auth = 0
    user_typed = False
    user_dtmf_events = 0
    done = False
    t0 = time.monotonic()

    async with websockets.connect(ws_url, max_size=2**22) as ws:
        async def type_otp() -> None:
            nonlocal user_typed
            # let the OTP prompt finish playing (≈6 s of call audio) before typing, like a person
            await asyncio.sleep(7.0 / sim)
            user_typed = True
            for d in OTP:
                await ws.send(json.dumps({"type": "keypad", "digits": d}))
                await asyncio.sleep(max(0.05, 0.3 / sim))
            await asyncio.sleep(max(0.1, 1.0 / sim))
            await ws.send(json.dumps({"type": "auth_done"}))

        typer: asyncio.Task | None = None
        deadline = t0 + timeout
        try:
            while not done:
                left = deadline - time.monotonic()
                if left <= 0:
                    raise Fail(f"timeout after {timeout:.0f}s; states so far: {states}")
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=left)
                except asyncio.TimeoutError:
                    continue
                if isinstance(raw, (bytes, bytearray)):
                    continue
                ev = json.loads(raw)
                typ = ev.get("type")
                if typ == "snapshot":
                    states.append(ev["state"])
                    for old in ev.get("history", []):
                        if old.get("type") == "state_changed":
                            states.append(old["state"])
                    print(f"[{ev.get('t', 0):7.1f}s] snapshot state={ev['state']} modes={ev.get('modes')}")
                    continue
                if typ in ("hold_tick", "cost_update") and not verbose:
                    pass
                else:
                    print(f"[{ev.get('t', 0):7.1f}s] {fmt(ev)}")
                if typ == "state_changed":
                    states.append(ev["state"])
                elif typ == "announcement_repeat":
                    repeats = max(repeats, int(ev.get("count", 0)))
                elif typ == "alert" and ev.get("kind") == "loop":
                    loop_alert = True
                elif typ == "auth_wall":
                    auth_seen = True
                    if name == "card" and typer is None:
                        typer = asyncio.create_task(type_otp())
                elif typ == "dtmf_sent":
                    if ev.get("by") == "user":
                        user_dtmf_events += 1
                        if "digits" in ev or OTP in raw:
                            raise Fail("a user dtmf_sent event carried digits")
                    elif auth_seen and not user_typed:
                        automated_after_auth += 1
                elif typ == "error" and "keypad" in str(ev.get("message", "")).lower():
                    raise Fail(f"keypad rejected: {ev.get('message')}")

                cur = states[-1] if states else None
                if cur in ("ENDED", "FAILED"):
                    raise Fail(f"call ended before the expected path: states={states}")
                if name == "airline" and cur == "HANDOFF":
                    done = True
                elif name == "pf" and cur == "TAKEOVER" and loop_alert:
                    done = True
                elif name == "card" and cur == "HANDOFF":
                    done = True
                elif name == "card" and cur == "TAKEOVER":
                    raise Fail(f"card scenario fell into TAKEOVER: states={states}")
                elif name == "airline" and cur == "TAKEOVER":
                    raise Fail(f"airline scenario fell into TAKEOVER: states={states}")

            # assertions on the path
            def ordered(seq: list[str]) -> bool:
                i = 0
                for s in states:
                    if i < len(seq) and s == seq[i]:
                        i += 1
                return i == len(seq)

            if name == "airline":
                if not ordered(["NAVIGATING", "HOLD", "HANDOFF"]):
                    raise Fail(f"expected NAVIGATING -> HOLD -> HANDOFF, got {states}")
                if repeats < 1:
                    raise Fail("expected >= 1 announcement_repeat during HOLD")
            elif name == "pf":
                if not loop_alert:
                    raise Fail("expected a loop alert")
            elif name == "card":
                if not ordered(["NAVIGATING", "AUTH_WALL", "HANDOFF"]):
                    raise Fail(f"expected NAVIGATING -> AUTH_WALL -> HANDOFF, got {states}")
                if automated_after_auth:
                    raise Fail(f"{automated_after_auth} automated dtmf_sent between auth_wall and the keypad")
                if user_dtmf_events != len(OTP):
                    raise Fail(f"expected {len(OTP)} redacted user dtmf_sent events, got {user_dtmf_events}")

            # hang up and wait for the summary
            await ws.send(json.dumps({"type": "hangup"}))
            end = time.monotonic() + 10
            while time.monotonic() < end:
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=end - time.monotonic())
                except asyncio.TimeoutError:
                    break
                if isinstance(raw, (bytes, bytearray)):
                    continue
                ev = json.loads(raw)
                if ev.get("type") == "summary":
                    print(f"[{ev.get('t', 0):7.1f}s] {fmt(ev)}")
                    break
        finally:
            if typer is not None:
                typer.cancel()
    print(f"PASS {name} in {time.monotonic() - t0:.1f}s; states: {' -> '.join(dict.fromkeys(states))}")


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default="http://localhost:8080")
    ap.add_argument("--scenario", choices=["airline", "pf", "card", "all"], default="all")
    ap.add_argument("--verbose", action="store_true", help="also print hold_tick and cost_update")
    args = ap.parse_args()
    base = args.base.rstrip("/")
    async with httpx.AsyncClient(base_url=base, timeout=10) as http:
        try:
            (await http.get("/healthz")).raise_for_status()
            cfg = (await http.get("/api/config")).json()
        except Exception as e:
            print(f"FAIL: api not reachable at {base}: {e}")
            return 2
    names = ["airline", "pf", "card"] if args.scenario == "all" else [args.scenario]
    failed = []
    for n in names:
        try:
            await run_scenario(base, n, cfg, args.verbose)
        except Fail as e:
            print(f"FAIL {n}: {e}")
            failed.append(n)
        except Exception as e:
            print(f"FAIL {n}: {e.__class__.__name__}: {e}")
            failed.append(n)
    print(f"\n{len(names) - len(failed)}/{len(names)} scenarios passed" + (f"; failed: {failed}" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
