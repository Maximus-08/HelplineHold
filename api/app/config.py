"""Runtime settings from the environment (owner: api-runtime).

Every timer that is about wall-clock time is divided by SIM_SPEED (CONTRACTS §1);
detectors use audio time and are unaffected.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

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
    ended_session_ttl_s: float = 10 * 60.0    # ended sessions are pruned from memory after this
    max_active_calls: int = 5                 # across all clients
    abandon_grace_s: float = 120.0            # no WebSocket client this long -> hang up ("user left")

    @property
    def sim_speed_json(self) -> int | float:
        return int(self.sim_speed) if float(self.sim_speed).is_integer() else self.sim_speed

    def wall(self, seconds: float) -> float:
        """Real seconds -> wall seconds to actually wait under SIM_SPEED."""
        return seconds / self.sim_speed


def load_settings() -> Settings:
    provider = (os.environ.get("TELEPHONY_PROVIDER") or "mock").strip().lower()
    if provider != "mock":
        raise ConfigError(f"TELEPHONY_PROVIDER={provider} is not available in this build; only mock")
    return Settings(
        telephony_provider=provider,
        sandbox_ws_url=os.environ.get("SANDBOX_WS_URL") or "ws://localhost:8100/ws/call",
        sim_speed=_env_float("SIM_SPEED", 1.0),
        demo=_env_bool("DEMO", True),
    )
