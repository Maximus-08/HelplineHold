"""Keypad digits never reach logs (SPEC §7 "Minimum data")."""
from __future__ import annotations

import asyncio
import io
import logging

from app.logging_setup import JsonFormatter, RedactFilter, scrub
from app.providers.base import ProviderEvent
from test_rt_fakes import answer, make_session, prompt

OTP = "482913"


def _capture():
    buf = io.StringIO()
    h = logging.StreamHandler(buf)
    h.setFormatter(JsonFormatter())
    h.addFilter(RedactFilter())
    root = logging.getLogger()
    root.addHandler(h)
    old = root.level
    root.setLevel(logging.DEBUG)
    return buf, h, old


def test_keypad_digits_never_logged():
    buf, h, old = _capture()
    try:
        async def go():
            s, p = make_session("credit_card_demo", "card_dispute")
            await answer(s, p)
            await prompt(s, "Aapki suraksha ke liye, apne registered mobile number par bheja gaya OTP darj karein.")
            assert s.state == "AUTH_WALL"
            assert await s.keypad(OTP) is None              # one message with all six
            for d in OTP:                                  # and six one-digit messages
                assert await s.keypad(d) is None
            assert await s.keypad("48x913") is not None   # rejected input is not logged either
            await s.auth_done()
            await s.handle_provider_event(ProviderEvent("caption", {"text": "Dhanyavaad.", "lang": "hi"}))
            await s.hangup()
            return s
        s = asyncio.run(go())
        out = buf.getvalue()
        assert "keypad input sent (redacted)" in out
        assert OTP not in out and "48x913" not in out
        assert OTP not in str(s.bus.history)
    finally:
        logging.getLogger().removeHandler(h)
        logging.getLogger().setLevel(old)


def test_filter_redacts_even_if_someone_logs_digits():
    buf, h, old = _capture()
    try:
        log = logging.getLogger("careless")
        log.info("user typed %s", OTP)
        log.info("keypad", extra={"digits": OTP})
        log.info("payload {'digits': '4829 13'} card 4111 1111 1111 1111")
        out = buf.getvalue()
        assert OTP not in out and "4111" not in out and "4829" not in out
    finally:
        logging.getLogger().removeHandler(h)
        logging.getLogger().setLevel(old)
    # ordinary short numbers and times survive
    assert scrub("state NAVIGATING t=12.34 digit 3") == "state NAVIGATING t=12.34 digit 3"


def test_call_id_uuid_survives_but_bare_code_is_redacted():
    call_id = "48291374-5b2c-4d1e-9f00-123456789abc"  # 8 and 9 digit runs inside the UUID
    buf, h, old = _capture()
    try:
        log = logging.getLogger("careless")
        log.info("call %s: user typed 482913", call_id, extra={"call_id": call_id})
        log.info(f"session {call_id} ended", extra={"call_id": call_id, "note": f"id {call_id}"})
        out = buf.getvalue()
        assert out.count(call_id) == 5, out
        assert "typed 482913" not in out and "user typed [redacted]" in out
    finally:
        logging.getLogger().removeHandler(h)
        logging.getLogger().setLevel(old)
    assert scrub(f"{call_id} 482913") == f"{call_id} [redacted]"
