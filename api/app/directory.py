"""Helpline directory (API-1). Validated at startup; the api refuses to boot on invalid data.

dial() must only ever receive (helpline_id, number_id) pairs that exist here (SPEC §2.3, §7).
"""
from __future__ import annotations

import json
import os
import re
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

IST = timezone(timedelta(hours=5, minutes=30))
_HOURS_RE = re.compile(r"^(24x7|([01]\d|2[0-3]):[0-5]\d-([01]\d|2[0-3]):[0-5]\d)$")


class Number(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    e164: str = Field(pattern=r"^\+\d{8,15}$")
    type: str
    hours: str
    languages: list[str]
    source_url: str
    verified_on: date

    @field_validator("hours")
    @classmethod
    def _hours(cls, v: str) -> str:
        if not _HOURS_RE.match(v):
            raise ValueError(f"hours must be '24x7' or 'HH:MM-HH:MM' (IST), got {v!r}")
        return v

    @property
    def source_domain(self) -> str:
        return urlparse(self.source_url).hostname or self.source_url

    def open_at(self, when: datetime | None = None) -> bool:
        """True if the line is open at `when` (default now), hours interpreted in IST."""
        if self.hours == "24x7":
            return True
        start_s, end_s = self.hours.split("-")
        start, end = time.fromisoformat(start_s), time.fromisoformat(end_s)
        now = (when or datetime.now(tz=IST)).astimezone(IST).time()
        if start <= end:
            return start <= now < end
        return now >= start or now < end  # overnight window


class Goal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    label: str
    synonyms: list[str] = Field(min_length=1)


class Helpline(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    display_name: str
    category: str
    simulated: bool
    numbers: list[Number] = Field(min_length=1)
    aliases: list[str]
    goals: list[Goal] = Field(min_length=1)
    sandbox_tree: str | None = None

    @model_validator(mode="after")
    def _unique_ids(self) -> "Helpline":
        for kind, ids in (("number", [n.id for n in self.numbers]), ("goal", [g.id for g in self.goals])):
            if len(ids) != len(set(ids)):
                raise ValueError(f"duplicate {kind} ids in helpline {self.id}")
        return self

    def number(self, number_id: str) -> Number | None:
        return next((n for n in self.numbers if n.id == number_id), None)

    def goal(self, goal_id: str) -> Goal | None:
        return next((g for g in self.goals if g.id == goal_id), None)


class Directory(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int
    note: str | None = None
    helplines: list[Helpline] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique(self) -> "Directory":
        ids = [h.id for h in self.helplines]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate helpline ids")
        return self

    def get(self, helpline_id: str) -> Helpline | None:
        return next((h for h in self.helplines if h.id == helpline_id), None)

    def resolve(self, helpline_id: str, number_id: str) -> tuple[Helpline, Number] | None:
        """The only way to turn ids into a dialable number."""
        h = self.get(helpline_id)
        if h is None:
            return None
        n = h.number(number_id)
        return (h, n) if n else None


def default_path() -> Path:
    env = os.environ.get("HELPLINES_PATH")
    if env:
        return Path(env)
    # api/app/directory.py -> repo root data/ (local dev) or /app/data (container)
    here = Path(__file__).resolve()
    for cand in (here.parents[1] / "data" / "helplines.json", here.parents[2] / "data" / "helplines.json"):
        if cand.exists():
            return cand
    return here.parents[1] / "data" / "helplines.json"


def load_directory(path: Path | None = None) -> Directory:
    p = path or default_path()
    with open(p, encoding="utf-8") as f:
        return Directory.model_validate(json.load(f))
