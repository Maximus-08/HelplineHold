"""WAV I/O (stdlib `wave`, no scipy at runtime) and the clip store."""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

from .g711 import SAMPLE_RATE
from .trees import AUDIO_DIR, TreeSet, clip_path


class AudioError(Exception):
    pass


def read_wav(path: Path) -> np.ndarray:
    """Read an 8 kHz mono PCM16 WAV -> int16 array. Anything else is an error."""
    try:
        with wave.open(str(path), "rb") as w:
            if w.getnchannels() != 1 or w.getsampwidth() != 2 or w.getframerate() != SAMPLE_RATE:
                raise AudioError(
                    f"{path}: need 8 kHz mono PCM16, got {w.getframerate()} Hz, "
                    f"{w.getnchannels()} ch, {8 * w.getsampwidth()} bit")
            data = w.readframes(w.getnframes())
    except (wave.Error, EOFError) as e:
        raise AudioError(f"{path}: {e}") from e
    a = np.frombuffer(data, dtype="<i2").astype(np.int16)
    if a.size == 0:
        raise AudioError(f"{path}: empty")
    return a


def write_wav(path: Path, pcm: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(np.asarray(pcm, dtype="<i2").tobytes())


class ClipStore:
    """Loads every clip referenced by the trees. `missing` lists what could not be loaded."""

    def __init__(self, trees: TreeSet, audio_dir: Path = AUDIO_DIR):
        self.pcm: dict[tuple[str, str], np.ndarray] = {}
        self.missing: list[str] = []
        for dir_name, cid, _clip, _voice in trees.clip_refs():
            p = clip_path(dir_name, cid, audio_dir)
            try:
                self.pcm[(dir_name, cid)] = read_wav(p)
            except FileNotFoundError:
                self.missing.append(f"{dir_name}/{cid}.wav missing")
            except AudioError as e:
                self.missing.append(str(e))

    def get(self, dir_name: str, cid: str) -> np.ndarray:
        return self.pcm[(dir_name, cid)]
