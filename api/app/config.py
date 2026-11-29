"""Runtime settings from the environment (owner: api-runtime).

Every timer that is about wall-clock time is divided by SIM_SPEED (CONTRACTS §1);
detectors use audio time and are unaffected.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

VERSION = "0.1.0"


def _env_bool(name: str, default: bool) -> bool:
    v = os.environ.get(name)
    if v is None or v.strip() == "":
        return default
    return v.strip().lower() in {"1", "true", "yes", "on"}


def _env_float(name: str, default: float) -> float:
    v = os.environ.get(name)
    if v is None or v.strip() == "":
        return default
    try:
        f = float(v)
    except ValueError as e:
        raise RuntimeError(f"{name} must be a number, got {v!r}") from e
    if f <= 0:
        raise RuntimeError(f"{name} must be > 0, got {v!r}")
    return f


class ConfigError(RuntimeError):
    """Raised at startup when the environment cannot produce a working api."""


@dataclass
class Settings:
    telephony_provider: str = "mock"
    sandbox_ws_url: str = "ws://localhost:8100/ws/call"
    sim_speed: float = 1.0
    demo: bool = True
    version: str = VERSION
    # SPEC §5 timers, in real seconds (divided by sim_speed where they are used)
    ring_timeout_s: float = 30.0
    retry_delays_s: tuple[float, ...] = (10.0, 30.0, 60.0)
    call_cap_s: float = 60 * 60.0
    cap_warning_s: float = 55 * 60.0
    cost_update_every_s: float = 5.0          # audio time
    redial_cache_ttl_s: float = 7 * 24 * 3600.0
    max_redials: int = 2
    extra: dict = field(default_factory=dict)

    @property
    def sim_speed_json(self) -> int | float:
        return int(self.sim_speed) if float(self.sim_speed).is_integer() else self.sim_speed

    def wall(self, seconds: float) -> float:
        """Real seconds -> wall seconds to actually wait under SIM_SPEED."""
        return seconds / self.sim_speed


_REAL_PROVIDER_ENV = {
    "plivo": ("PLIVO_AUTH_ID", "PLIVO_AUTH_TOKEN", "PUBLIC_BASE_URL"),
    "twilio": ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "PUBLIC_BASE_URL"),
}


def load_settings() -> Settings:
    provider = (os.environ.get("TELEPHONY_PROVIDER") or "mock").strip().lower()
    if provider not in ("mock", "plivo", "twilio"):
        raise ConfigError(f"TELEPHONY_PROVIDER must be mock, plivo or twilio; got {provider!r}")
    if provider in _REAL_PROVIDER_ENV:
        missing = [k for k in _REAL_PROVIDER_ENV[provider] if not os.environ.get(k)]
        if missing:
            raise ConfigError(
                f"TELEPHONY_PROVIDER={provider} needs {', '.join(_REAL_PROVIDER_ENV[provider])} "
                f"(missing: {', '.join(missing)}). PUBLIC_BASE_URL must be a public https URL the "
                f"carrier can reach for webhooks and the media stream. The default build needs none "
                f"of this: unset TELEPHONY_PROVIDER to use the mock IVR sandbox."
            )
        raise ConfigError(
            f"TELEPHONY_PROVIDER={provider}: the real-provider adapter is not part of the Round 2 "
            f"build (zero-cost rule, SPEC §3). Use TELEPHONY_PROVIDER=mock."
        )
    return Settings(
        telephony_provider=provider,
        sandbox_ws_url=os.environ.get("SANDBOX_WS_URL") or "ws://localhost:8100/ws/call",
        sim_speed=_env_float("SIM_SPEED", 1.0),
        demo=_env_bool("DEMO", True),
    )
