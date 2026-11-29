"""Call session + state machine (SPEC §5, CONTRACTS §3). Owner: api-runtime.

States: DIALING -> NAVIGATING -> HOLD -> AUTH_WALL -> HANDOFF, plus TAKEOVER, ENDED, FAILED.

Pipeline per inbound 20 ms frame: AudioAnalyzer.push -> SpeechStart / SpeechHead / SpeechEnd /
LongSilence / MusicStart / MusicEnd. Captions (the transcript stand-in) are buffered and
attached to the current/next speech segment. Decisions:
  - caption arrival: auth phrase -> AUTH_WALL at once (never wait for the prompt to end);
    hold phrase -> HOLD; menu options while in HOLD -> NAVIGATING;
  - AUTH_WALL resumes on auth_done, or on a non-auth prompt only after the user typed at
    least one keypad digit in this AUTH_WALL (otherwise it stays: fail safe);
  - music (analyzer.in_music) while NAVIGATING -> HOLD, also when it began in another state;
  - SpeechHead: fingerprint match (repeat filter in HOLD; "heard before?" for the human score);
  - SpeechEnd (>= 700 ms trailing silence): human score; in NAVIGATING choose + press;
  - LongSilence: re-score a question-like segment with the question+silence bonus.
Every DTMF goes through GuardedProvider. User keypad digits are never logged, echoed,
stored or put in an event.
"""
from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Callable

import numpy as np

from . import chooser, guard as guard_mod, lexicon
from .config import Settings
from .cost import DEFAULT_PRICING, CostMeter, Pricing
from .detectors import analyzer as analyzer_mod
from .detectors import fingerprint as fp_mod
from .detectors import human as human_mod
from .detectors import loop as loop_mod
from .directory import Goal, Helpline, Number
from .events import EventBus
from .g711 import SAMPLE_RATE
from .providers.base import DISCLOSURE_CLIPS, CallHandle, ProviderEvent, TelephonyProvider

log = logging.getLogger("session")

DIALING, NAVIGATING, HOLD, AUTH_WALL, HANDOFF, TAKEOVER, ENDED, FAILED = (
    "DIALING", "NAVIGATING", "HOLD", "AUTH_WALL", "HANDOFF", "TAKEOVER", "ENDED", "FAILED")
TERMINAL = frozenset({ENDED, FAILED})
KEYPAD_STATES = frozenset({AUTH_WALL, TAKEOVER, HANDOFF})
MIC_STATES = frozenset({HANDOFF, TAKEOVER})
DISCLOSURE_STATES = frozenset({NAVIGATING, HOLD, HANDOFF})   # the disclosure stops in any other state
LISTEN_CHUNK_FRAMES = 5           # 100 ms binary frames to Listen-in clients
HELD_CAPTION_TIMEOUT_S = 4.0      # flush a held HOLD caption if no segment claims it
SNIPPET = 80

# (helpline_id, goal_id) -> (expires_epoch_s, [PathStep]) ; in-memory only (API-13)
REDIAL_CACHE: dict[tuple[str, str], tuple[float, list["PathStep"]]] = {}


@dataclass
class PathStep:
    prompt_fp: str
    head_pcm: np.ndarray | None
    digit: str
    label: str | None = None


@dataclass
class Caption:
    text: str
    lang: str
    t: float
    emitted: bool = False


@dataclass
class Segment:
    t_start: float
    start_state: str
    captions: list[Caption] = field(default_factory=list)
    head_done: bool = False
    repeat: bool = False
    matched_known: bool = False
    head_pcm: np.ndarray | None = None

    @property
    def text(self) -> str | None:
        t = " ".join(c.text for c in self.captions if c.text).strip()
        return t or None


def _same_text(a: str, b: str) -> bool:
    return loop_mod.normalize_prompt(a) == loop_mod.normalize_prompt(b)


def _snip(text: str | None) -> str:
    text = (text or "").strip()
    return text if len(text) <= SNIPPET else text[:SNIPPET - 1].rstrip() + "…"


class CallSession:
    def __init__(self, *, call_id: str, client_id: str, helpline: Helpline, number: Number, goal: Goal,
                 provider: TelephonyProvider, settings: Settings, modes: dict | None = None,
                 pricing: Pricing = DEFAULT_PRICING,
                 analyzer_factory: Callable[[], Any] | None = None,
                 store_factory: Callable[[], Any] | None = None,
                 loop_factory: Callable[[], Any] | None = None,
                 on_finished: Callable[["CallSession"], None] | None = None,
                 scenario: dict | None = None) -> None:
        self.call_id = call_id
        self.client_id = client_id
        self.helpline = helpline
        self.number = number
        self.goal = goal
        self.provider = provider
        self.settings = settings
        self.modes = modes or {}
        self.scenario = scenario or {}
        self._analyzer_factory = analyzer_factory or (lambda: analyzer_mod.AudioAnalyzer())
        self._loop_factory = loop_factory or (lambda: loop_mod.LoopTracker())
        self._on_finished = on_finished

        self.state = DIALING
        self.started_wall = time.time()
        self.handle: CallHandle | None = None
        self.analyzer: Any = None
        self._t_offset = 0.0
        self.bus = EventBus(self._t)
        self.cost = CostMeter(pricing)
        self.store = (store_factory or (lambda: fp_mod.FingerprintStore()))()
        self.loop = self._loop_factory()
        self._prompt_options: set[str] = set()
        self.guard = guard_mod.GuardedProvider(provider, get_state=lambda: self.state,
                                               get_prompt_options=lambda: set(self._prompt_options))

        self._stream = None
        self._answered = False
        self._seg: Segment | None = None
        self._pending: list[Caption] = []       # captions not yet claimed by a segment
        self._last_seg: tuple[Segment, str | None] | None = None
        self._last_seg_rescored = False
        self._auth_prev: str | None = None
        self._auth_typed = False                # user keypad input seen in this AUTH_WALL
        self._music_held = False                # this music run already put (or kept) us in HOLD
        self._human_detected = False
        self._mic_open = False
        self._disclosure_task: asyncio.Task | None = None
        self._reached: set[str] = set()

        self.repeats = 0
        self.queue_position: int | None = None
        self.menu_steps = 0
        self._hold_since: float | None = None
        self._hold_entered: float | None = None
        self._hold_total = 0.0
        self._last_hold_tick = 0.0
        self._last_cost_t = 0.0
        self._path: list[PathStep] = []
        self._replay: list[PathStep] | None = None
        self._replay_i = 0
        self._redials = 0
        self._outcome_hint: str | None = None

        self._listen_out: deque = deque(maxlen=100)
        self._listen_buf: list[np.ndarray] = []
        self._tasks: set[asyncio.Task] = set()
        self._main: asyncio.Task | None = None
        self.ended_at: float | None = None      # time.monotonic() at ENDED/FAILED (for pruning)

    # ------------------------------------------------------------------ helpers
    def _t(self) -> float:
        if self.analyzer is not None:
            return self._t_offset + float(self.analyzer.t)
        return self._t_offset

    @property
    def terminal(self) -> bool:
        return self.state in TERMINAL

    def emit(self, type_: str, **fields: Any) -> dict:
        return self.bus.emit(type_, **fields)

    def _spawn(self, coro) -> asyncio.Task:
        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._task_done)
        return task

    def _task_done(self, task: asyncio.Task) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and task.exception() is not None:
            log.error("session task failed", exc_info=task.exception(), extra={"call_id": self.call_id})

    def snapshot(self) -> dict:
        return {
            "type": "snapshot", "t": round(self._t(), 3), "ts": int(time.time() * 1000),
            "call_id": self.call_id,
            "state": self.state,
            "helpline": {"id": self.helpline.id, "display_name": self.helpline.display_name},
            "goal": {"id": self.goal.id, "label": self.goal.label},
            "number": {"source_domain": self.number.source_domain,
                       "verified_on": self.number.verified_on.isoformat()},
            "history": list(self.bus.history),
            "modes": self.modes,
        }

    def _transition(self, new: str, reason: str) -> None:
        prev = self.state
        if new == prev:
            return
        now = self._t()
        if prev == HOLD and self._hold_entered is not None:
            self._hold_total += max(0.0, now - self._hold_entered)
            self._hold_entered = None
        if new == HOLD:
            self._hold_entered = now
            self._last_hold_tick = now
            if self._hold_since is None:
                self._hold_since = now
        self.state = new
        self._reached.add(new)
        log.info("state_change", extra={"call_id": self.call_id, "prev": prev, "state": new,
                                        "reason": reason, "t": round(now, 2)})
        self.emit("state_changed", state=new, prev=prev, reason=reason)
        self._emit_cost()

    def _emit_cost(self) -> None:
        self._last_cost_t = self._t()
        self.emit("cost_update", **self.cost.snapshot())

    # ------------------------------------------------------------------ lifecycle
    def start(self) -> asyncio.Task:
        self._main = asyncio.create_task(self.run())
        return self._main

    async def run(self) -> None:
        timers = [asyncio.create_task(self._cap_timer()), asyncio.create_task(self._abandon_watch())]
        try:
            if not self.number.open_at():
                self.emit("alert", kind="off_hours",
                          message=f"This line is usually open {self.number.hours} (IST). It may not answer now.")
            if await self._dial_loop():
                await self._consume()
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.exception("session crashed", extra={"call_id": self.call_id})
            if not self.terminal:
                self.emit("error", message=f"internal error: {e.__class__.__name__}")
                await self._finish(FAILED, "internal error", "failed")
        finally:
            for t in timers + list(self._tasks):
                t.cancel()
            if not self.terminal:
                await self._finish(ENDED, "call stream closed", None)
            if self.handle is not None:
                try:
                    await self.provider.hangup(self.handle)
                except Exception:
                    pass
                self.provider.forget(self.handle)

    async def _dial_loop(self) -> bool:
        delays = list(self.settings.retry_delays_s)
        attempts = 1 + len(delays)
        last = "no answer"
        tries = 0
        for i in range(attempts):
            if self.terminal:
                return False
            if i > 0:
                if self.state == TAKEOVER:
                    break                       # the user is in control: no automatic retries
                log.info("dial retry", extra={"call_id": self.call_id, "attempt": i + 1, "after": last})
                await asyncio.sleep(self.settings.wall(delays[i - 1]))
                if self.terminal:
                    return False
                if self.state == TAKEOVER:
                    break
            tries += 1
            try:
                handle = await self.provider.dial(self.helpline.id, self.number.id, scenario=self.scenario)
            except Exception as e:
                last = f"unreachable ({e.__class__.__name__})"
                log.warning("dial failed", extra={"call_id": self.call_id, "err": str(e)})
                continue
            self.handle = handle
            self.provider.set_outbound_tap(handle, self._on_outbound)
            self._stream = self.provider.stream(handle).__aiter__()
            result = await self._await_answer()
            if result == "answered":
                self._on_answered()
                return True
            if result == "ended":
                return False
            last = result
            try:
                await self.provider.hangup(handle)
            except Exception:
                pass
            self.provider.forget(handle)
        if not self.terminal:
            if self.state == TAKEOVER:
                await self._finish(FAILED, f"{last}; no retry after Take over", "failed")
            else:
                await self._finish(FAILED, f"{last} after {tries} tries", "failed")
        return False

    async def _await_answer(self) -> str:
        try:
            async with asyncio.timeout(self.settings.wall(self.settings.ring_timeout_s)):
                while True:
                    try:
                        item = await self._stream.__anext__()
                    except StopAsyncIteration:
                        return "ended" if self.terminal else "no answer"
                    if not isinstance(item, ProviderEvent):
                        continue
                    if item.kind == "answered":
                        return "answered"
                    if item.kind == "busy":
                        return "busy"
                    if item.kind in ("ended", "dropped"):
                        return "ended" if self.terminal else "no answer"
                    if item.kind == "ringing":
                        log.info("ringing", extra={"call_id": self.call_id})
        except TimeoutError:
            return "ended" if self.terminal else "ring timeout"

    def _on_answered(self) -> None:
        self._answered = True
        self.analyzer = self._analyzer_factory()
        self._seg = None
        self._pending.clear()
        self._listen_out.clear()
        if self.state == DIALING:
            self._transition(NAVIGATING, "answered" if self._redials == 0 else "answered (redial)")
        else:
            self._emit_cost()

    async def _consume(self) -> None:
        while not self.terminal:
            try:
                item = await self._stream.__anext__()
            except StopAsyncIteration:
                break
            if isinstance(item, ProviderEvent):
                await self.handle_provider_event(item)
            else:
                await self.handle_frame(item)

    async def _abandon_watch(self) -> None:
        """Hang up if no WebSocket client has been connected for abandon_grace_s (÷ SIM_SPEED).
        A reconnect within the grace period keeps the call alive."""
        grace = self.settings.wall(self.settings.abandon_grace_s)
        while not self.terminal:
            alone = self.bus.alone_since
            left = grace if alone is None else grace - (time.monotonic() - alone)
            if alone is not None and left <= 0:
                log.info("no client connected; hanging up", extra={"call_id": self.call_id, "state": self.state})
                await self.hangup("user left")
                return
            await asyncio.sleep(min(max(left, 0.01), 1.0))

    async def _cap_timer(self) -> None:
        s = self.settings
        await asyncio.sleep(s.wall(s.cap_warning_s))
        if self.terminal:
            return
        mins_left = round((s.call_cap_s - s.cap_warning_s) / 60)
        self.emit("alert", kind="cap_warning",
                  message=f"This call ends automatically at {round(s.call_cap_s / 60)} min ({mins_left} min left).")
        await asyncio.sleep(s.wall(s.call_cap_s - s.cap_warning_s))
        if not self.terminal:
            await self._finish(ENDED, f"{round(s.call_cap_s / 60)} min cap", None)
            if self.handle is not None:
                await self.provider.hangup(self.handle)

    def _outcome(self, hint: str | None) -> str:
        if HANDOFF in self._reached:
            return "handoff"
        if TAKEOVER in self._reached:
            return "takeover"
        return hint or "hangup"

    async def _finish(self, state: str, reason: str, outcome_hint: str | None) -> None:
        if self.terminal:
            return
        self._mic_open = False
        self.ended_at = time.monotonic()
        self._transition(state, reason)
        duration = self._t() if self._answered else (time.time() - self.started_wall) * self.settings.sim_speed
        hold_s = self._hold_total
        summary = {
            "duration_s": round(duration, 1),
            "hold_s": round(hold_s, 1),
            "menu_steps": self.menu_steps,
            "repeats_skipped": self.repeats,
            "outcome": "failed" if state == FAILED else self._outcome(outcome_hint),
        }
        log.info("call_summary", extra={"call_id": self.call_id, **summary})
        self.emit("summary", **summary)
        if self._on_finished:
            try:
                self._on_finished(self)
            except Exception:
                log.exception("on_finished failed")

    # ------------------------------------------------------------------ inbound audio
    def _on_outbound(self, frame: np.ndarray) -> None:
        if self.bus.any_listener:
            self._listen_out.append(frame)

    async def handle_frame(self, frame: np.ndarray) -> None:
        if self.terminal or self.analyzer is None:
            return
        events = self.analyzer.push(frame)
        self.cost.call_seconds += len(frame) / SAMPLE_RATE
        if self.bus.any_listener:
            mix = np.asarray(frame, dtype=np.int32)
            if self._listen_out:
                mix = mix + self._listen_out.popleft().astype(np.int32)
            self._listen_buf.append(np.clip(mix, -32768, 32767).astype("<i2"))
            if len(self._listen_buf) >= LISTEN_CHUNK_FRAMES:
                self.bus.broadcast_audio(np.concatenate(self._listen_buf).tobytes())
                self._listen_buf = []
        elif self._listen_buf:
            self._listen_buf = []
        for ev in events or ():
            if self.terminal:
                return
            await self._on_audio_event(ev)
        self._ticks()

    def _ticks(self) -> None:
        if self.terminal:
            return
        now = self._t()
        if self.state == HOLD and now - self._last_hold_tick >= 1.0:
            self._last_hold_tick += 1.0 * int((now - self._last_hold_tick) // 1.0)
            self.emit("hold_tick", wait_s=int(now - (self._hold_since or now)), repeats=self.repeats,
                      queue_position=self.queue_position)
        if now - self._last_cost_t >= self.settings.cost_update_every_s:
            self._emit_cost()
        if self._pending and self._seg is None:
            # A caption no segment claimed within the timeout is shown and then dropped, so it
            # can never be merged into the next prompt (and widen its guard options).
            fresh = []
            for c in self._pending:
                if now - c.t >= HELD_CAPTION_TIMEOUT_S:
                    self._emit_caption(c, repeat=False)
                else:
                    fresh.append(c)
            self._pending = fresh
        self._check_music()

    def _check_music(self) -> None:
        """MusicStart is an edge event: music that began while we were not NAVIGATING (e.g. in
        AUTH_WALL) still means hold once we are back in NAVIGATING. A music run that already
        had us in HOLD does not pull a new menu (HOLD -> NAVIGATING) back into HOLD."""
        if self.analyzer is None or not self.analyzer.in_music:
            self._music_held = False
        elif self.state == HOLD:
            self._music_held = True
        elif self.state == NAVIGATING and not self._music_held:
            self._enter_hold("hold music")

    async def _on_audio_event(self, ev: Any) -> None:
        kind = type(ev).__name__
        if kind == "SpeechStart":
            self._seg = Segment(t_start=self._t_offset + ev.t, start_state=self.state)
            self._seg.captions.extend(self._pending)
            self._pending = []
        elif kind == "SpeechHead":
            await self._on_head(ev.pcm)
        elif kind == "SpeechEnd":
            await self._on_speech_end(ev)
        elif kind == "LongSilence":
            await self._on_long_silence()
        elif kind == "MusicStart":
            if self.state == NAVIGATING:
                self._enter_hold("hold music for 5 s")
        elif kind == "MusicEnd":
            log.info("music_end", extra={"call_id": self.call_id, "t": round(self._t(), 2)})

    # ------------------------------------------------------------------ captions
    def _emit_caption(self, c: Caption, repeat: bool) -> None:
        if c.emitted:
            return
        c.emitted = True
        self.emit("caption", text=c.text, lang=c.lang,
                  speaker="agent" if self._human_detected else "ivr", repeat=bool(repeat))

    def _on_caption(self, text: str, lang: str) -> None:
        c = Caption(text=text, lang=lang, t=self._t())
        seg = self._seg
        if seg is not None:
            seg.captions.append(c)
        else:
            self._pending.append(c)

        auth = lexicon.detect_auth(text)
        if auth.matched:
            self._emit_caption(c, repeat=False)
            if self.state in (NAVIGATING, HOLD):
                self._enter_auth_wall(auth.phrase or "auth", text)
            return
        if self.state == AUTH_WALL:
            # Two-clip auth prompts ("Enter your TPIN." then "To speak to an executive, press 9")
            # must not hand the keys back while the user is typing: resume on a non-auth prompt
            # only after the user typed at least one digit here; otherwise wait for auth_done.
            if self._auth_typed:
                self._resume_from_auth("a non-auth prompt followed")
            else:
                log.info("non-auth prompt in AUTH_WALL before any keypad input; staying",
                         extra={"call_id": self.call_id})

        if self.state == NAVIGATING and lexicon.detect_hold_phrase(text).matched:
            self._enter_hold(f"hold phrase: {lexicon.detect_hold_phrase(text).phrase}")
        elif self.state == HOLD and chooser.parse_menu(text):
            self._transition(NAVIGATING, "new menu during hold")

        if self.state == HOLD and not self._human_detected:
            if seg is not None and seg.head_done:
                self._emit_caption(c, repeat=seg.repeat)
            # else: held until this segment's SpeechHead decides repeat / not repeat
            pos = lexicon.parse_queue_position(text)
            if pos is not None:
                self.queue_position = pos
            return
        self._emit_caption(c, repeat=False)

    # ------------------------------------------------------------------ segments
    async def _on_head(self, pcm: np.ndarray) -> None:
        seg = self._seg
        if seg is None:
            seg = self._seg = Segment(t_start=self._t(), start_state=self.state)
            seg.captions.extend(self._pending)
            self._pending = []
        if seg.head_done:
            return
        seg.head_done = True
        seg.head_pcm = pcm
        m = self.store.match(pcm)
        matched = bool(m.matched)
        # Captions mode: prompts that open with the same words have the same 1.5 s head
        # (e.g. "Flight cancel karne ke liye 1 ..." vs "Flight cancel karne ke liye kripya ...").
        # A match only counts if the caption text matches the stored entry's label too.
        if matched and seg.text and m.label:
            matched = _same_text(seg.text, m.label)
        seg.matched_known = matched
        log.info("segment_fingerprint", extra={"call_id": self.call_id, "state": self.state,
                                               "matched": matched, "similarity": round(float(m.similarity), 3),
                                               "head_s": round(len(pcm) / SAMPLE_RATE, 2), "snippet": _snip(seg.text)})
        if self.state == HOLD and matched:
            seg.repeat = True
            self.repeats += 1
            log.info("announcement_repeat", extra={"call_id": self.call_id, "count": self.repeats,
                                                   "similarity": round(float(m.similarity), 3)})
            self.emit("announcement_repeat", count=self.repeats, similarity=round(float(m.similarity), 3))
        elif not matched and not self._human_detected and self.state not in (HANDOFF, TAKEOVER):
            self.store.add(pcm, label=seg.text)
        for c in seg.captions:
            self._emit_caption(c, repeat=seg.repeat)
        if seg.text:
            pos = lexicon.parse_queue_position(seg.text)
            if pos is not None:
                self.queue_position = pos

    async def _on_speech_end(self, ev: Any) -> None:
        seg = self._seg
        if seg is None:
            seg = Segment(t_start=self._t_offset + ev.t_start, start_state=self.state)
            seg.captions.extend(self._pending)
            self._pending = []
        self._seg = seg
        if not seg.head_done:
            pcm = np.asarray(ev.pcm)[: int(fp_mod.HEAD_SECONDS * SAMPLE_RATE)]
            await self._on_head(pcm)
        self._seg = None
        for c in seg.captions:
            self._emit_caption(c, repeat=seg.repeat)
        if not seg.repeat:
            self.cost.add_stt(float(ev.duration_s))
        text = seg.text
        self._last_seg = (seg, text)
        self._last_seg_rescored = False

        if self.state in (NAVIGATING, HOLD) and not self._human_detected:
            hs = self._score(seg, text, question_then_silence=False)
            if hs.decision == "handoff":
                await self._handoff(hs)
                return
            if hs.decision == "possible":
                self._possible_human(hs)
        if self.state == NAVIGATING:
            await self._navigate(seg, text)

    async def _on_long_silence(self) -> None:
        if self._last_seg is None or self._last_seg_rescored or self._human_detected:
            return
        if self.state not in (NAVIGATING, HOLD):
            return
        seg, text = self._last_seg
        if not human_mod.is_question_like(text):
            return
        self._last_seg_rescored = True
        hs = self._score(seg, text, question_then_silence=True)
        if hs.decision == "handoff":
            await self._handoff(hs)
        elif hs.decision == "possible":
            self._possible_human(hs)

    def _score(self, seg: Segment, text: str | None, *, question_then_silence: bool):
        hs = human_mod.score_human(text=text, matched_known_fingerprint=seg.matched_known,
                                   preceded_by_hold=(self.state == HOLD or seg.start_state == HOLD),
                                   question_then_silence=question_then_silence)
        score = round(float(hs.score), 2)
        log.info("human_score", extra={"call_id": self.call_id, "score": score, "reasons": list(hs.reasons),
                                       "decision": hs.decision, "snippet": _snip(text)})
        self.emit("human_score", score=score, reasons=list(hs.reasons), decision=hs.decision)
        return hs

    # ------------------------------------------------------------------ navigation
    async def _navigate(self, seg: Segment, text: str | None) -> None:
        if not text:
            log.info("prompt ended without a caption; waiting", extra={"call_id": self.call_id})
            return
        if lexicon.detect_auth(text).matched:
            return   # belt and braces: never act on an auth prompt
        self.guard.on_new_prompt()
        options = chooser.parse_menu(text)
        self._prompt_options = {o.digit for o in options}
        if not options:
            return

        if self._replay is not None:
            if await self._replay_press(seg, text):
                return

        visits = self.loop.visit(text)
        if visits >= 3:
            log.info("menu loop", extra={"call_id": self.call_id, "visits": visits})
            self.emit("alert", kind="loop", message="I'm stuck in a menu loop. Please take over.")
            await self.takeover(f"menu loop: same prompt {visits}x")
            return
        choice = chooser.choose_option(text, list(self.goal.synonyms), language="hi",
                                       prefer_fallback=(visits == 2))
        if choice.action in ("PRESS", "AGENT_FALLBACK") and choice.digit:
            reason = choice.reason if visits < 2 else f"2nd visit, trying the fallback: {choice.reason}"
            await self._press(choice.digit, choice.option_label, reason, seg, text)
        elif choice.action == "ASK_USER":
            self.emit("error", message="I can't tell which option fits. Please take over and choose.")
            await self.takeover(f"unknown menu, asking the user: {choice.reason}")
        # WAIT: nothing to do

    async def _press(self, digit: str, label: str | None, reason: str, seg: Segment, text: str) -> bool:
        try:
            await self.guard.send_dtmf(self.handle, digit, source="automation")
        except guard_mod.DtmfGuardError as e:
            log.warning("automated dtmf blocked by guard", extra={"call_id": self.call_id, "reason": str(e),
                                                                  "state": self.state})
            return False
        self.menu_steps += 1
        fp = loop_mod.prompt_fingerprint(text)
        self._path.append(PathStep(prompt_fp=fp, head_pcm=seg.head_pcm, digit=digit, label=label))
        log.info("menu_step", extra={"call_id": self.call_id, "digit": digit, "option": label, "why": reason})
        self.emit("menu_step", prompt_snippet=_snip(text), digit=digit, option_label=label or "", reason=reason)
        self.emit("dtmf_sent", by="agent", digits=digit)
        return True

    # cached redial path (SPEC §5, P9): verify every prompt before pressing
    async def _replay_press(self, seg: Segment, text: str) -> bool:
        assert self._replay is not None
        if self._replay_i >= len(self._replay):
            self._replay = None
            return False
        step = self._replay[self._replay_i]
        fp = loop_mod.prompt_fingerprint(text)
        ok = fp == step.prompt_fp
        if ok and step.head_pcm is not None and seg.head_pcm is not None:
            try:
                probe = fp_mod.FingerprintStore()
                probe.add(step.head_pcm)
                ok = bool(probe.match(seg.head_pcm).matched)
            except Exception:
                pass
        if not ok or step.digit not in self._prompt_options:
            log.info("cached path mismatch, re-learning", extra={"call_id": self.call_id, "step": self._replay_i})
            self._replay = None
            return False
        self._replay_i += 1
        if self._replay_i >= len(self._replay):
            self._replay = None
        self.loop.visit(text)
        return await self._press(step.digit, step.label, "cached path: prompt verified before pressing", seg, text)

    # ------------------------------------------------------------------ state actions
    def _enter_hold(self, reason: str) -> None:
        self._transition(HOLD, reason)
        if self._path:
            REDIAL_CACHE[(self.helpline.id, self.goal.id)] = (
                time.time() + self.settings.redial_cache_ttl_s, list(self._path))

    def _enter_auth_wall(self, phrase: str, text: str) -> None:
        self._auth_prev = self.state
        self._auth_typed = False
        self._cancel_disclosure()
        self.provider.clear_automation(self.handle)
        self._transition(AUTH_WALL, f"auth phrase: {phrase}")
        self.emit("auth_wall", phrase=phrase, prompt_snippet=_snip(text))

    def _resume_from_auth(self, why: str) -> None:
        if self.state != AUTH_WALL:
            return
        prev = self._auth_prev if self._auth_prev in (NAVIGATING, HOLD) else NAVIGATING
        self._auth_prev = None
        self._auth_typed = False
        self._transition(prev, f"resume after auth: {why}")
        self._check_music()

    async def _play_disclosure(self) -> None:
        if self.handle is None:
            return
        for clip in DISCLOSURE_CLIPS:
            if self.state not in DISCLOSURE_STATES:     # Take over / AUTH_WALL / ended: stop
                return
            await self.provider.play(self.handle, clip)
        log.info("disclosure played", extra={"call_id": self.call_id})

    def _cancel_disclosure(self) -> None:
        """Stop a disclosure in progress (Take over, AUTH_WALL). Never called in HANDOFF."""
        if self._disclosure_task is not None and not self._disclosure_task.done():
            self._disclosure_task.cancel()

    def _start_disclosure(self) -> asyncio.Task:
        if self._disclosure_task is None or self._disclosure_task.done():
            self._disclosure_task = self._spawn(self._play_disclosure())
        return self._disclosure_task

    async def _handoff(self, hs: Any) -> None:
        self._human_detected = True
        self._transition(HANDOFF, f"human score {float(hs.score):.2f}: " + ", ".join(hs.reasons))
        # an automated press still queued (e.g. behind a possible-human disclosure) must not
        # reach the agent; the disclosure clip itself keeps playing
        self.provider.clear_automation(self.handle, tones_only=True)
        task = self._start_disclosure()

        async def bridge_after() -> None:
            try:
                await task
            finally:
                if self.state in MIC_STATES:
                    self._mic_open = True
                    log.info("user mic bridged", extra={"call_id": self.call_id})
        self._spawn(bridge_after())

    def _possible_human(self, hs: Any) -> None:
        self.emit("alert", kind="possible_human",
                  message="Someone may have picked up. Listen in, or tap Take over.")
        self._start_disclosure()

    # ------------------------------------------------------------------ provider events
    async def handle_provider_event(self, ev: ProviderEvent) -> None:
        if self.terminal:
            return
        if ev.kind == "caption":
            self._on_caption(str(ev.data.get("text") or ""), str(ev.data.get("lang") or "hi"))
        elif ev.kind == "dropped":
            if self.state == HOLD and await self._redial():
                return
            await self._finish(ENDED, "call dropped", "dropped")
        elif ev.kind in ("ended", "busy"):
            reason = str(ev.data.get("reason") or ev.kind)
            if reason == "no_input":
                self.emit("alert", kind="no_input", message="The IVR hung up waiting for input.")
                await self._finish(ENDED, "IVR disconnected after no input", "failed")
            else:
                await self._finish(ENDED, f"call ended ({reason})", None)

    async def _redial(self) -> bool:
        cached = REDIAL_CACHE.get((self.helpline.id, self.goal.id))
        if self._redials >= self.settings.max_redials:
            return False
        self._redials += 1
        path = cached[1] if cached and cached[0] > time.time() else []
        self.emit("alert", kind="redial",
                  message="The call dropped while on hold. Redialing and replaying the menu path, checking "
                          "each prompt before pressing. A redial puts you at the back of the queue.")
        self._t_offset = self._t()
        self.analyzer = None
        self._seg = None
        self._pending = []
        self._path = []                         # the replay re-records the path it presses
        self._replay = list(path) or None
        self._replay_i = 0
        # the chaos drop knob simulates one drop; the redialed call must not drop again
        self.scenario = {k: v for k, v in self.scenario.items() if k != "drop_at_s"}
        self.loop = self._loop_factory()
        old = self.handle
        self._transition(DIALING, "call dropped during HOLD: redialing with the cached path")
        if old is not None:
            self.provider.forget(old)
        return await self._dial_loop() or self.terminal

    # ------------------------------------------------------------------ client commands
    async def takeover(self, reason: str = "user tapped Take over") -> None:
        if self.terminal or self.state == TAKEOVER:
            return
        if self.state == HANDOFF:
            self._mic_open = True
            return
        self._cancel_disclosure()
        if self.handle is not None:
            self.provider.clear_automation(self.handle)
        self._transition(TAKEOVER, reason)
        self._mic_open = True

    async def hangup(self, reason: str = "user hung up") -> None:
        if self.terminal:
            return
        await self._finish(ENDED, reason, "hangup")
        if self.handle is not None:
            try:
                await self.provider.hangup(self.handle)
            except Exception:
                pass

    async def auth_done(self) -> None:
        self._resume_from_auth("user finished input")

    async def keypad(self, digits: Any) -> dict | None:
        """User keypad. Returns an error event for the sender only, or None on success.
        The digits are never logged, echoed, stored or put in any event."""
        if self.state not in KEYPAD_STATES or self.handle is None:
            return {"type": "error", "message": "The keypad works during the OTP prompt, Take over or Handoff."}
        if not isinstance(digits, str) or not digits or len(digits) > 32:
            return {"type": "error", "message": "Keypad accepts 0-9, * and #."}
        count = len(digits)
        self.handle.meta["dtmf_private"] = True
        try:
            await self.guard.send_dtmf(self.handle, digits, source="user")
        except Exception:
            log.info("keypad input rejected", extra={"call_id": self.call_id, "count": count})
            return {"type": "error", "message": "Keypad accepts 0-9, * and #."}
        finally:
            self.handle.meta["dtmf_private"] = False
            digits = None  # noqa: F841 - drop the reference
        if self.state == AUTH_WALL:
            self._auth_typed = True
        log.info("keypad input sent (redacted)", extra={"call_id": self.call_id, "count": count})
        self.emit("dtmf_sent", by="user", redacted=True, count=count)
        return None

    async def user_audio(self, data: bytes) -> None:
        if not self._mic_open or self.state not in MIC_STATES or self.handle is None:
            return
        n = len(data) - (len(data) % 2)
        if n <= 0:
            return
        await self.provider.send_audio(self.handle, np.frombuffer(data[:n], dtype="<i2"))
