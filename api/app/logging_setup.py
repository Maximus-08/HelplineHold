"""Structured logging + digit redaction (SPEC §7 "AUTH_WALL digits redacted in the logger itself").

The session never passes user keypad digits to a logger. The RedactFilter is the second
line of defence: it runs on every handler (ours, uvicorn's), and
  - blanks any record attribute whose name suggests digits/keypad/payload,
  - scrubs any standalone run of 4+ digits from the message and string extras
    (OTP / PIN / card numbers), and any `digits=...` / "digits": "..." fragment,
  - but never touches a UUID (call ids) inside text, nor the `call_id` / `client_id` fields.
Nothing in this module writes audio anywhere.
"""
from __future__ import annotations

import json
import logging
import re
import sys
import time

_SENSITIVE_KEYS = {"digits", "keypad", "user_digits", "pin", "otp", "payload", "dtmf_digits"}
_RUN_RE = re.compile(r"(?<![\w.:/-])\d(?:[\s-]?\d){3,18}(?![\w.:/])")
_UUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
_ID_KEYS = {"call_id", "client_id"}  # opaque ids, never digits the user typed
_KV_RE = re.compile(r"""(["']?(?:digits|keypad|otp|pin)["']?\s*[:=]\s*)(["']?)[0-9*#\s-]+\2""", re.I)

_STD_ATTRS = set(vars(logging.LogRecord("x", 0, "x", 0, "x", None, None))) | {"message", "asctime", "taskName"}


def _scrub_part(text: str) -> str:
    text = _KV_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}[redacted]{m.group(2)}", text)
    return _RUN_RE.sub("[redacted]", text)


def scrub(text: str) -> str:
    """Redact digit runs, leaving UUIDs intact (they are ids, and a run inside one is not a code)."""
    out, pos = [], 0
    for m in _UUID_RE.finditer(text):
        out.append(_scrub_part(text[pos:m.start()]))
        out.append(m.group(0))
        pos = m.end()
    out.append(_scrub_part(text[pos:]))
    return "".join(out)


class RedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        # Scrub the template and each argument separately (uvicorn's formatters need args intact).
        if isinstance(record.msg, str):
            record.msg = scrub(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(scrub(a) if isinstance(a, str) else a for a in record.args)
        elif isinstance(record.args, dict):
            record.args = {k: (scrub(v) if isinstance(v, str) else v) for k, v in record.args.items()}
        for k, v in list(vars(record).items()):
            if k in _STD_ATTRS or k in _ID_KEYS:
                continue
            if k.lower() in _SENSITIVE_KEYS:
                setattr(record, k, "[redacted]")
            elif isinstance(v, str):
                setattr(record, k, scrub(v))
        if record.exc_text:
            record.exc_text = scrub(record.exc_text)
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        out = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created)) + f".{int(record.msecs):03d}Z",
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        for k, v in vars(record).items():
            if k in _STD_ATTRS or k.startswith("_"):
                continue
            out[k] = v
        if record.exc_info:
            out["exc"] = scrub(self.formatException(record.exc_info))
        return json.dumps(out, default=str, ensure_ascii=False)


_installed = False


def install_redaction(logger_names=("", "uvicorn", "uvicorn.error", "uvicorn.access")) -> None:
    """Attach a RedactFilter to every handler of the named loggers (idempotent)."""
    for name in logger_names:
        for h in logging.getLogger(name).handlers:
            if not any(isinstance(f, RedactFilter) for f in h.filters):
                h.addFilter(RedactFilter())


def setup_logging(level: int = logging.INFO) -> None:
    global _installed
    root = logging.getLogger()
    if not _installed:
        h = logging.StreamHandler(sys.stdout)
        h.setFormatter(JsonFormatter())
        root.addHandler(h)
        root.setLevel(level)
        _installed = True
    install_redaction()
