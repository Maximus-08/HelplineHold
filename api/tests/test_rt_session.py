"""State machine unit tests (SPEC §5, §10 T2-T4) with a fake provider + scripted analyzer."""
from __future__ import annotations

import asyncio
import json

import pytest

from app import guard as guard_mod
from app.detectors.human import HumanScore
from app.providers.base import ProviderEvent
from test_rt_fakes import (MusicStart, advance, answer, events_of, make_session, pcm_tag, prompt, settle,
                           types)

AIR_WELCOME = "Namaskar, SkyWay Airlines mein aapka swagat hai. Hindi ke liye 1 dabayein. English ke liye 2 dabayein."
AIR_MAIN = ("Nayi booking ke liye 1 dabayein. Booking cancel karne ke liye 2 dabayein. Refund ki jaankari ke liye "
            "3 dabayein. Customer care executive se baat karne ke liye 9 dabayein.")
AIR_REFUND = ("Refund ki sthiti jaanne ke liye 1 dabayein. Refund ke baare mein executive se baat karne ke liye "
              "2 dabayein. Pichhle menu ke liye star dabayein.")
AIR_QUEUE = ("Aapki call humare liye mahatvapurn hai. Kripya line par bane rahein, aapki call agle uplabdh "
             "executive ko transfer ki ja rahi hai.")
HOLD_HI = "Sabhi executives abhi vyast hain. Kripya line par bane rahein."
HOLD_EN = "All our executives are busy right now. Please stay on the line."
GREETING = "Namaste, SkyWay Airlines se main Priya bol rahi hoon. Main aapki kya madad kar sakti hoon?"
AGENT_LINE = "Ji, zaroor. Kripya apna PNR number bataiye."

CARD_MAIN = ("Card ka balance aur bill jaanne ke liye 1 dabayein. Card block karne ke liye 2 dabayein. Kisi "
             "transaction par vivad ya shikayat ke liye 3 dabayein. Anya sevaon ke liye 9 dabayein.")
CARD_OTP = "Aapki suraksha ke liye, apne registered mobile number par bheja gaya OTP darj karein."
CARD_OK = "Dhanyavaad. Aapki pehchaan ho gayi hai."
CARD_DISPUTE = ("Naye vivad ke baare mein executive se baat karne ke liye 1 dabayein. Pehle se darj vivad ki "
                "sthiti ke liye 2 dabayein.")

PF_WELCOME = "Bhavishya Nidhi helpline mein aapka swagat hai. Hindi ke liye 1 dabayein. English ke liye 2 dabayein."
PF_MAIN = ("PF balance jaanne ke liye 1 dabayein. PF transfer ya nikasi ke liye 2 dabayein. KYC update ke liye "
           "3 dabayein. Anya jaankari ke liye 0 dabayein.")
PF_TRANSFER = ("Transfer claim ki sthiti ke liye 1 dabayein. Naya transfer claim shuru karne ke liye 2 dabayein.")
PF_BACK = "Aapka transfer claim process mein hai. Aapko mukhya menu par wapas bheja ja raha hai."
PF_OTHER = "Anya jaankari ke liye kripya hamari website dekhein. Aapko mukhya menu par wapas bheja ja raha hai."


def run(coro):
    return asyncio.run(coro)


async def _to_hold(s, p):
    await answer(s, p)
    await prompt(s, AIR_WELCOME)
    await prompt(s, AIR_MAIN)
    await prompt(s, AIR_REFUND)
    await prompt(s, AIR_QUEUE)


def test_airline_navigates_holds_filters_repeats_and_hands_off():
    async def go():
        s, p = make_session("airline_refund_demo", "refund_status")
        await _to_hold(s, p)
        assert p.automated == ["1", "3", "2"]
        assert s.state == "HOLD"
        assert [e["digit"] for e in events_of(s, "menu_step")] == ["1", "3", "2"]
        assert all(e["by"] == "agent" for e in events_of(s, "dtmf_sent"))

        a_hi, a_en = pcm_tag(101, 4.0), pcm_tag(102, 4.0)
        await advance(s, 3.0)
        assert len(events_of(s, "hold_tick")) >= 3
        await prompt(s, HOLD_HI, a_hi, seconds=4.0)
        await advance(s, 4.0)
        await prompt(s, HOLD_EN, a_en, seconds=4.0)
        stt_before = s.cost.stt_seconds
        await advance(s, 4.0)
        await prompt(s, HOLD_HI, a_hi, seconds=4.0)
        await advance(s, 4.0)
        await prompt(s, HOLD_EN, a_en, seconds=4.0)
        assert s.cost.stt_seconds == pytest.approx(stt_before)       # flat after the first announcements
        reps = events_of(s, "announcement_repeat")
        assert [r["count"] for r in reps] == [1, 2]
        caps = [c for c in events_of(s, "caption") if c["text"] in (HOLD_HI, HOLD_EN)]
        assert [c["repeat"] for c in caps] == [False, False, True, True]
        assert s.state == "HOLD"
        assert events_of(s, "hold_tick")[-1]["repeats"] == 2
        snap = s.cost.snapshot()
        assert snap["naive_stt_seconds"] > snap["stt_seconds"] and snap["simulated"] is True

        await prompt(s, GREETING, pcm_tag(103, 4.0), seconds=4.0)
        await settle()
        hs = events_of(s, "human_score")[-1]
        assert hs["score"] >= 0.7 and hs["decision"] == "handoff" and hs["reasons"]
        assert s.state == "HANDOFF"
        assert p.played == ["disclosure_hi", "disclosure_en"]
        assert p.automated == ["1", "3", "2"]                        # nothing automated after handoff
        assert s._mic_open
        await s.user_audio(b"\x00\x01" * 160)
        assert p.mic_frames == 1
        await prompt(s, AGENT_LINE, pcm_tag(104))
        assert events_of(s, "caption")[-1]["speaker"] == "agent"
        await s.hangup()
        summ = events_of(s, "summary")[-1]
        assert summ["outcome"] == "handoff" and summ["repeats_skipped"] == 2 and summ["menu_steps"] == 3
        assert summ["hold_s"] > 0
        assert s.state == "ENDED"
    run(go())


def test_no_human_score_alerts_on_ivr_prompts():
    async def go():
        s, p = make_session("airline_refund_demo", "refund_status")
        await _to_hold(s, p)
        await prompt(s, HOLD_HI, pcm_tag(1, 4.0), seconds=4.0)
        assert all(e["decision"] == "none" for e in events_of(s, "human_score"))
        assert "alert" not in types(s)
    run(go())


def test_auth_wall_freezes_automation_and_user_keypad_is_redacted():
    async def go():
        s, p = make_session("credit_card_demo", "card_dispute")
        await answer(s, p)
        await prompt(s, CARD_MAIN.replace("Card ka", "Hindi ke liye 1 dabayein. Card ka"))
        n_auto = len(p.automated)
        assert n_auto == 1
        # caption arrives at clip start: AUTH_WALL immediately, before the prompt ends
        await s.handle_provider_event(ProviderEvent("caption", {"text": CARD_OTP, "lang": "hi"}))
        assert s.state == "AUTH_WALL"
        aw = events_of(s, "auth_wall")[-1]
        assert aw["phrase"] and aw["prompt_snippet"]
        assert p.cleared >= 1
        # the rest of the OTP prompt + its end: still no automated digit
        s._seg = None
        await prompt(s, CARD_OTP)
        assert len(p.automated) == n_auto
        # automation cannot press even if something tried
        with pytest.raises(guard_mod.DtmfGuardError):
            await s.guard.send_dtmf(s.handle, "1", source="automation")
        for d in "482913":
            assert await s.keypad(d) is None
        assert [x for x in p.dtmf if x[1]] == [(d, True) for d in "482913"]
        users = [e for e in events_of(s, "dtmf_sent") if e["by"] == "user"]
        assert len(users) == 6 and all(e == {**e, "redacted": True, "count": 1} for e in users)
        assert all("digits" not in e for e in users)
        assert "482913" not in json.dumps(s.bus.history)
        assert len(p.automated) == n_auto
        await s.auth_done()
        assert s.state == "NAVIGATING"
        await prompt(s, CARD_OK)
        await prompt(s, CARD_DISPUTE)
        assert p.automated[-1] == "1"
    run(go())


def test_auth_wall_resumes_on_next_non_auth_prompt():
    async def go():
        s, p = make_session("credit_card_demo", "card_dispute")
        await answer(s, p)
        await prompt(s, CARD_OTP)
        assert s.state == "AUTH_WALL"
        assert await s.keypad("4") is None      # resume on a non-auth prompt needs user input first
        await s.handle_provider_event(ProviderEvent("caption", {"text": CARD_OK, "lang": "hi"}))
        assert s.state == "NAVIGATING"
        assert events_of(s, "state_changed")[-1]["reason"].startswith("resume after auth")
    run(go())


def test_keypad_rejected_outside_allowed_states():
    async def go():
        s, p = make_session()
        await answer(s, p)
        err = await s.keypad("5")
        assert err and err["type"] == "error"
        assert p.dtmf == []
    run(go())


@pytest.mark.parametrize("target", ["DIALING", "NAVIGATING", "HOLD", "AUTH_WALL"])
def test_takeover_from_each_state(target):
    async def go():
        s, p = make_session("airline_refund_demo", "refund_status")
        if target != "DIALING":
            await answer(s, p)
        if target == "HOLD":
            await prompt(s, AIR_QUEUE)
        elif target == "AUTH_WALL":
            await prompt(s, CARD_OTP)
        assert s.state == target
        await s.takeover()
        assert s.state == "TAKEOVER"
        assert s._mic_open
        if s.handle is not None:
            assert await s.keypad("7") is None
            await s.user_audio(b"\x00\x00" * 160)
            assert p.mic_frames == 1
            n = len(p.automated)
            await prompt(s, AIR_MAIN)                          # automation is off
            assert len(p.automated) == n
    run(go())


def test_takeover_from_music_hold_entry():
    async def go():
        s, p = make_session()
        await answer(s, p)
        s.analyzer.next = [MusicStart(t=s.analyzer.t)]
        await s.handle_frame(__import__("numpy").zeros(160, dtype="int16"))
        assert s.state == "HOLD"
        assert events_of(s, "state_changed")[-1]["reason"].startswith("hold music")
    run(go())


def test_pf_loop_fallback_on_second_visit_takeover_on_third():
    async def go():
        s, p = make_session("pf_transfer_demo", "pf_transfer")
        await answer(s, p)
        await prompt(s, PF_WELCOME)
        await prompt(s, PF_MAIN)
        first = p.automated[-1]
        assert first == "2"
        await prompt(s, PF_TRANSFER)
        await prompt(s, PF_BACK)
        await prompt(s, PF_MAIN)                       # 2nd visit -> fallback
        assert p.automated[-1] == "0"
        assert "2nd visit" in events_of(s, "menu_step")[-1]["reason"]
        await prompt(s, PF_OTHER)
        n = len(p.automated)
        await prompt(s, PF_MAIN)                       # 3rd visit -> loop alert + TAKEOVER
        assert len(p.automated) == n
        alerts = events_of(s, "alert")
        assert alerts and alerts[-1]["kind"] == "loop" and "loop" in alerts[-1]["message"]
        assert s.state == "TAKEOVER"
    run(go())


def test_possible_human_alerts_and_plays_disclosure(monkeypatch):
    async def go():
        s, p = make_session()
        await answer(s, p)
        import app.session as sess
        monkeypatch.setattr(sess.human_mod, "score_human",
                            lambda **kw: HumanScore(0.5, ["test"], "possible"))
        await prompt(s, "Hello?")
        await settle()
        assert events_of(s, "alert")[-1]["kind"] == "possible_human"
        assert p.played == ["disclosure_hi", "disclosure_en"]
        assert s.state == "NAVIGATING"
    run(go())


def test_hangup_ends_with_summary_and_releases_client():
    async def go():
        released = []
        s, p = make_session()
        s._on_finished = released.append
        await answer(s, p)
        await s.hangup()
        assert s.state == "ENDED" and released == [s]
        assert events_of(s, "summary")[-1]["outcome"] == "hangup"
        assert p.hung_up == 1
    run(go())


def test_provider_no_input_and_dropped():
    async def go():
        s, p = make_session()
        await answer(s, p)
        await s.handle_provider_event(ProviderEvent("ended", {"reason": "no_input"}))
        assert events_of(s, "alert")[-1]["kind"] == "no_input"
        assert s.state == "ENDED" and events_of(s, "summary")[-1]["outcome"] == "failed"

        s2, p2 = make_session()
        await answer(s2, p2)
        await s2.handle_provider_event(ProviderEvent("dropped", {"reason": "dropped"}))
        assert events_of(s2, "summary")[-1]["outcome"] == "dropped"
    run(go())


def test_full_run_loop_with_dial_answer_and_redial_on_drop():
    """run(): dial -> answered -> HOLD -> dropped -> redial with cached path -> verified presses."""
    async def go():
        import app.session as sess
        sess.REDIAL_CACHE.clear()
        s, p = make_session("airline_refund_demo", "refund_status")
        task = asyncio.create_task(s.run())
        await settle()
        assert s.state == "DIALING" and p.dials == 1
        h1 = s.handle
        p.push(h1, ProviderEvent("ringing"))
        p.push(h1, ProviderEvent("answered"))
        await settle()
        assert s.state == "NAVIGATING"
        await prompt(s, AIR_WELCOME)
        await prompt(s, AIR_MAIN)
        await prompt(s, AIR_REFUND)
        await prompt(s, AIR_QUEUE)
        assert s.state == "HOLD"
        p.push(h1, ProviderEvent("dropped", {"reason": "dropped"}))
        await settle()
        assert p.dials == 2 and s.state == "DIALING"
        assert events_of(s, "alert")[-1]["kind"] == "redial"
        p.push(s.handle, ProviderEvent("answered"))
        await settle()
        assert s.state == "NAVIGATING"
        await prompt(s, AIR_WELCOME)
        await prompt(s, AIR_MAIN)
        await prompt(s, AIR_REFUND)
        steps = events_of(s, "menu_step")[-3:]
        assert [x["digit"] for x in steps] == ["1", "3", "2"]
        assert all(x["reason"].startswith("cached path") for x in steps)
        await prompt(s, AIR_QUEUE)
        assert s.state == "HOLD"
        await s.hangup()
        await asyncio.wait_for(task, 2)
        assert s.state == "ENDED"
    run(go())


def test_busy_retries_then_failed():
    async def go():
        s, p = make_session(sim_speed=10_000)
        task = asyncio.create_task(s.run())
        for _ in range(4):
            for _ in range(50):
                await asyncio.sleep(0.001)
                if s.handle is not None and s.handle.call_id == f"fake-{p.dials}" and \
                        p.queues[s.handle.call_id].empty():
                    break
            p.push(s.handle, ProviderEvent("busy", {"reason": "busy"}))
            await asyncio.sleep(0.02)
        await asyncio.wait_for(task, 3)
        assert s.state == "FAILED" and p.dials == 4
        assert events_of(s, "summary")[-1]["outcome"] == "failed"
    run(go())


def test_repeat_filter_requires_caption_label_match_in_captions_mode():
    """Same 1.5 s audio head but different caption text: not a repeat (api-core note 1)."""
    async def go():
        s, p = make_session("airline_refund_demo", "refund_status")
        await _to_hold(s, p)
        head = pcm_tag(200, 4.0)
        await prompt(s, "You are caller number 5 in the queue. Please stay on the line.", head, seconds=4.0)
        await prompt(s, "You are caller number 4 in the queue. Please stay on the line.", head, seconds=4.0)
        assert [r["count"] for r in events_of(s, "announcement_repeat")] == [1]   # digits normalised
        stt = s.cost.stt_seconds
        await prompt(s, "Your call is important to us; a different message entirely.", head, seconds=4.0)
        assert len(events_of(s, "announcement_repeat")) == 1
        assert s.cost.stt_seconds > stt
        assert events_of(s, "caption")[-1]["repeat"] is False
        assert s.state == "HOLD"
        assert s.queue_position == 4
    run(go())


def test_music_end_never_leaves_hold():
    async def go():
        from app.detectors.analyzer import MusicEnd
        s, p = make_session()
        await answer(s, p)
        await prompt(s, AIR_QUEUE)
        assert s.state == "HOLD"
        s.analyzer.next = [MusicEnd(t=s.analyzer.t)]
        await s.handle_frame(__import__("numpy").zeros(160, dtype="int16"))
        assert s.state == "HOLD"
        await s.handle_provider_event(ProviderEvent("caption", {"text": AIR_REFUND, "lang": "hi"}))
        assert s.state == "NAVIGATING"
    run(go())
