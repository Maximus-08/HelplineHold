"""Shared helpers for the api-core tests (no tests in this module).

Importing it also puts api/ on sys.path, so `import app` works under plain `pytest`
without a conftest (the core test files import this module first).
"""
from __future__ import annotations

import importlib.util
import json
import sys
import wave
from pathlib import Path

import numpy as np

API_DIR = Path(__file__).resolve().parents[1]
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

REPO = Path(__file__).resolve().parents[2]
SANDBOX_AUDIO = REPO / "sandbox" / "audio"
SAMPLES = SANDBOX_AUDIO / "_samples"
TREES = REPO / "sandbox" / "trees"


def read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as w:
        assert w.getframerate() == 8000 and w.getnchannels() == 1 and w.getsampwidth() == 2
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.int16)


def clip(tree: str, cid: str) -> np.ndarray | None:
    p = SANDBOX_AUDIO / tree / f"{cid}.wav"
    return read_wav(p) if p.exists() else None


def labels(name: str = "airline_call") -> dict | None:
    p = SAMPLES / f"{name}.labels.json"
    return json.loads(p.read_text()) if p.exists() else None


def sandbox_hold_loop() -> np.ndarray | None:
    """The sandbox's synthesized hold melody, loaded from its source without clashing with
    our own `app` package. None if the sandbox code is absent."""
    pkg_dir = REPO / "sandbox" / "app"
    if not (pkg_dir / "hold_music.py").exists():
        return None
    name = "_sbx_app"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, pkg_dir / "__init__.py",
                                                      submodule_search_locations=[str(pkg_dir)])
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    hm = importlib.import_module(f"{name}.hold_music")
    return hm.hold_loop()


def hold_music(seconds: float) -> np.ndarray | None:
    p = SAMPLES / "hold_music_30s.wav"
    loop = read_wav(p) if p.exists() else sandbox_hold_loop()
    if loop is None:
        return None
    n = int(seconds * 8000)
    reps = int(np.ceil(n / len(loop)))
    return np.tile(loop, reps)[:n]


def frames(pcm: np.ndarray, n: int = 160):
    pcm = np.asarray(pcm, dtype=np.int16)
    pad = (-len(pcm)) % n
    if pad:
        pcm = np.concatenate([pcm, np.zeros(pad, np.int16)])
    for i in range(0, len(pcm), n):
        yield pcm[i:i + n]


def ulaw_roundtrip(pcm: np.ndarray) -> np.ndarray:
    from app.g711 import ulaw_decode, ulaw_encode
    return ulaw_decode(ulaw_encode(pcm)).astype(np.int16)


def tree(name: str) -> dict:
    import yaml
    return yaml.safe_load((TREES / f"{name}.yaml").read_text(encoding="utf-8"))


TREE_NAMES = ("airline_refund", "pf_transfer", "credit_card")


def all_captions() -> dict[tuple[str, str], str]:
    """{(tree, clip_id): caption} for every clip in every tree, plus common.yaml."""
    out = {}
    for name in TREE_NAMES + ("common",):
        for cid, c in tree(name)["clips"].items():
            out[(name, cid)] = c["caption"]
    return out


def agent_clip_ids(name: str) -> set[str]:
    t = tree(name)
    if "agent" not in t:
        return set()
    return {t["agent"]["greeting"], *t["agent"].get("lines", [])}


def node_prompts(name: str, node_type: str) -> set[str]:
    return {n["prompt"] for n in tree(name)["nodes"].values() if n["type"] == node_type and "prompt" in n}


def ivr_captions() -> dict[tuple[str, str], str]:
    """Every machine-spoken caption: all clips minus the agent greeting/lines."""
    agents = {(t, c) for t in TREE_NAMES for c in agent_clip_ids(t)}
    return {k: v for k, v in all_captions().items() if k not in agents}
