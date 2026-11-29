"""API-10 DTMF guard: automation can never send credentials."""
from __future__ import annotations

import asyncio
import logging

import pytest

import test_core_helpers  # noqa: F401  (puts api/ on sys.path)
from app.guard import DtmfGuardError, GuardedProvider


class Sink:
    def __init__(self):
        self.sent: list[str] = []

    async def send_dtmf(self, call, digits):
        self.sent.append(digits)


def make(state="NAVIGATING", options=frozenset("0123456789*#")):
    box = {"state": state, "options": set(options)}
    sink = Sink()
    g = GuardedProvider(sink, lambda: box["state"], lambda: box["options"])
    return g, sink, box


def run(coro):
    return asyncio.run(coro)


def test_automation_happy_path():
    g, sink, _ = make(options={"3"})
    run(g.send_dtmf(None, "3", source="automation"))
    assert sink.sent == ["3"]


def test_six_digit_automated_send_raises():
    g, sink, _ = make()
    with pytest.raises(DtmfGuardError):
        run(g.send_dtmf(None, "482913", source="automation"))
    assert sink.sent == []


def test_third_char_in_one_prompt_raises_and_new_prompt_resets():
    g, sink, _ = make()
    run(g.send_dtmf(None, "1", source="automation"))
    run(g.send_dtmf(None, "2", source="automation"))
    with pytest.raises(DtmfGuardError):
        run(g.send_dtmf(None, "3", source="automation"))
    g.on_new_prompt()
    run(g.send_dtmf(None, "3", source="automation"))
    assert sink.sent == ["1", "2", "3"]


def test_two_chars_at_once_ok_three_not():
    g, sink, _ = make()
    run(g.send_dtmf(None, "12", source="automation"))
    g.on_new_prompt()
    with pytest.raises(DtmfGuardError):
        run(g.send_dtmf(None, "123", source="automation"))
    assert sink.sent == ["12"]


def test_digit_not_in_prompt_options_raises():
    g, sink, _ = make(options={"1", "2", "9"})
    with pytest.raises(DtmfGuardError):
        run(g.send_dtmf(None, "3", source="automation"))
    g2, _, _ = make(options=set())
    with pytest.raises(DtmfGuardError):
        run(g2.send_dtmf(None, "1", source="automation"))
    assert sink.sent == []


@pytest.mark.parametrize("state", ["AUTH_WALL", "HANDOFF", "TAKEOVER", "DIALING", "ENDED", "FAILED"])
def test_automation_blocked_outside_navigating_hold(state):
    g, sink, _ = make(state=state)
    with pytest.raises(DtmfGuardError):
        run(g.send_dtmf(None, "1", source="automation"))
    assert sink.sent == []


def test_automation_allowed_in_hold():
    g, sink, _ = make(state="HOLD", options={"0"})
    run(g.send_dtmf(None, "0", source="automation"))
    assert sink.sent == ["0"]


def test_charset_enforced_for_both_sources():
    g, sink, _ = make()
    for src in ("automation", "user"):
        with pytest.raises(DtmfGuardError):
            run(g.send_dtmf(None, "1a", source=src))
    assert sink.sent == []


def test_user_passes_in_auth_wall_and_is_not_counted():
    g, sink, box = make(state="AUTH_WALL", options=set())
    run(g.send_dtmf(None, "482913", source="user"))
    assert sink.sent == ["482913"]
    box["state"] = "NAVIGATING"
    box["options"] = {"1", "2"}
    run(g.send_dtmf(None, "1", source="automation"))
    run(g.send_dtmf(None, "2", source="automation"))   # user digits did not use up the budget


def test_rejections_logged_without_digits(caplog):
    g, _, _ = make(options={"1"})
    caplog.set_level(logging.DEBUG)
    for digits in ("482913", "7"):
        with pytest.raises(DtmfGuardError):
            run(g.send_dtmf(None, digits, source="automation"))
    recs = [r for r in caplog.records if r.name == "guard"]
    assert len(recs) == 2
    text = caplog.text
    assert "482913" not in text and "per_prompt_limit" in text and "not_an_option" in text
    assert "len=6" in text
    assert g.rejected == 2


def test_user_digits_never_logged(caplog):
    caplog.set_level(logging.DEBUG)
    g, sink, _ = make(state="AUTH_WALL", options=set())
    run(g.send_dtmf(None, "482913", source="user"))
    with pytest.raises(DtmfGuardError):
        run(g.send_dtmf(None, "48x913", source="user"))
    assert "482913" not in caplog.text and "48x913" not in caplog.text
    assert not [r for r in caplog.records if r.name == "guard"]
