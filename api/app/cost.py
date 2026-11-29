"""Cost meter (API-14). Prices from api/data/pricing.json (each with its source URL).

stt_seconds        = durations of non-repeat speech segments: what a streaming STT with the
                     hold pause (API-6/7) would bill.
naive_stt_seconds  = all call audio: what streaming everything to STT would bill.
telephony_minutes  = call duration (carrier bills the whole call either way, in 30 s pulses).
LLM tokens         = 0 in rules mode.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path


def default_pricing_path() -> Path:
    here = Path(__file__).resolve()
    for cand in (here.parents[1] / "data" / "pricing.json", Path("/app/data/pricing.json")):
        if cand.exists():
            return cand
    return here.parents[1] / "data" / "pricing.json"


@dataclass(frozen=True)
class Pricing:
    stt_inr_per_min: float
    tel_inr_per_min: float
    llm_usd_per_mtok_in: float
    llm_usd_per_mtok_out: float
    usd_inr: float

    @classmethod
    def load(cls, path: Path | None = None) -> "Pricing":
        with open(path or default_pricing_path(), encoding="utf-8") as f:
            d = json.load(f)
        return cls(
            stt_inr_per_min=float(d["stt"]["inr_per_min"]),
            tel_inr_per_min=float(d["telephony"]["inr_per_min"]),
            llm_usd_per_mtok_in=float(d["llm"]["usd_per_mtok_in"]),
            llm_usd_per_mtok_out=float(d["llm"]["usd_per_mtok_out"]),
            usd_inr=float(d["fx"]["usd_inr"]),
        )


DEFAULT_PRICING = Pricing(0.49, 0.38, 0.10, 0.50, 88.0)


class CostMeter:
    def __init__(self, pricing: Pricing = DEFAULT_PRICING) -> None:
        self.p = pricing
        self.stt_seconds = 0.0
        self.call_seconds = 0.0        # audio time on the line (all attempts)
        self.llm_tokens_in = 0
        self.llm_tokens_out = 0

    def add_stt(self, seconds: float) -> None:
        if seconds > 0:
            self.stt_seconds += seconds

    def _tel_inr(self) -> float:
        pulses = math.ceil(self.call_seconds / 30.0) if self.call_seconds > 0 else 0
        return pulses * 0.5 * self.p.tel_inr_per_min

    def _llm_inr(self) -> float:
        usd = (self.llm_tokens_in * self.p.llm_usd_per_mtok_in
               + self.llm_tokens_out * self.p.llm_usd_per_mtok_out) / 1e6
        return usd * self.p.usd_inr

    def snapshot(self) -> dict:
        naive = self.call_seconds
        tel = self._tel_inr()
        llm = self._llm_inr()
        return {
            "stt_seconds": round(self.stt_seconds, 2),
            "naive_stt_seconds": round(naive, 2),
            "llm_tokens_in": self.llm_tokens_in,
            "llm_tokens_out": self.llm_tokens_out,
            "telephony_minutes": round(self.call_seconds / 60.0, 3),
            "inr_estimate": round(self.stt_seconds / 60.0 * self.p.stt_inr_per_min + tel + llm, 2),
            "naive_inr_estimate": round(naive / 60.0 * self.p.stt_inr_per_min + tel + llm, 2),
            "simulated": True,
        }
