#!/usr/bin/env python3
"""Generate every prompt clip, the api's disclosure clips and the detector samples.

    sandbox/.venv/bin/python sandbox/tools/gen_audio.py            # everything
    sandbox/.venv/bin/python sandbox/tools/gen_audio.py --samples  # only audio/_samples

Pipeline per clip: espeak-ng (voice from the tree's `voices` hint, ~150 wpm, text = `tts`)
-> 8 kHz mono (polyphase resample) -> trim leading/trailing silence -> squeeze inner pauses
to < 500 ms -> peak-normalise to -3 dBFS -> PCM16 WAV.

espeak-ng runs locally if it is on PATH, otherwise inside a throwaway python:3.12-slim
container (apt-get install espeak-ng). Needs numpy + scipy on the host side (the dev venv).

A human recording saved under the same file name (8 kHz mono PCM16) is a drop-in
replacement; re-running this script overwrites it, so use --only-missing after recording.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly

SANDBOX = Path(__file__).resolve().parent.parent
REPO = SANDBOX.parent
sys.path.insert(0, str(SANDBOX))

from app.audio import read_wav, write_wav  # noqa: E402
from app.g711 import SAMPLE_RATE  # noqa: E402
from app.hold_music import HoldPlayer  # noqa: E402
from app.trees import AUDIO_DIR, load_all  # noqa: E402
from app import timing  # noqa: E402

RATE_WPM = 150
PEAK_DBFS = -3.0
MAX_INNER_PAUSE_S = 0.40   # contract: < 500 ms inside a clip
EDGE_PAD_S = 0.03
API_ASSETS = REPO / "api" / "assets"

DISCLOSURES = {
    "disclosure_hi": {
        "lang": "hi", "voice": "hi+m3",
        "tts": "नमस्ते, मैं एक ऑटोमेटेड सहायक हूँ। मैं एक ग्राहक को आपसे जोड़ रहा हूँ। कृपया एक पल रुकिए।",
        "caption": "Namaste, main ek automated sahayak hoon. Main ek grahak ko aapse jod raha hoon. "
                   "Kripya ek pal rukiye.",
    },
    "disclosure_en": {
        "lang": "en", "voice": "en-us+m3",
        "tts": "Hello, this is an automated assistant connecting a customer to you. One moment please.",
        "caption": "Hello, this is an automated assistant connecting a customer to you. One moment please.",
    },
}


def voice_for(hint: str, lang: str) -> str:
    """Tree hints are Hindi voices (e.g. hi+f2). English clips keep the variant on en-gb."""
    if lang == "en" and hint.split("+")[0] == "hi":
        variant = hint.split("+", 1)[1] if "+" in hint else ""
        return "en-gb" + (f"+{variant}" if variant else "")
    return hint


# ---------------------------------------------------------------- espeak-ng
def synth_all(jobs: list[dict]) -> dict[str, np.ndarray]:
    """jobs: [{key, voice, text}] -> {key: float audio at native rate, rate}"""
    tmp = Path(tempfile.mkdtemp(prefix="hha-espeak-"))
    try:
        lines = ["set -e"]
        for i, j in enumerate(jobs):
            (tmp / f"j{i:03d}.txt").write_text(j["text"], encoding="utf-8")
            lines.append(f"espeak-ng -v '{j['voice']}' -s {RATE_WPM} -w j{i:03d}.wav -f j{i:03d}.txt")
        (tmp / "run.sh").write_text("\n".join(lines) + "\n")
        if shutil.which("espeak-ng"):
            subprocess.run(["bash", "run.sh"], cwd=tmp, check=True)
        else:
            uid, gid = os.getuid(), os.getgid()
            inner = ("apt-get update -qq >/dev/null && "
                     "apt-get install -y -qq --no-install-recommends espeak-ng >/dev/null && "
                     f"cd /work && bash run.sh && chown -R {uid}:{gid} /work")
            subprocess.run(["docker", "run", "--rm", "-v", f"{tmp}:/work",
                            "python:3.12-slim", "bash", "-c", inner], check=True)
        out = {}
        for i, j in enumerate(jobs):
            with wave.open(str(tmp / f"j{i:03d}.wav"), "rb") as w:
                sr = w.getframerate()
                x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float64)
                if w.getnchannels() > 1:
                    x = x.reshape(-1, w.getnchannels()).mean(axis=1)
            out[j["key"]] = (x, sr)
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- DSP
def to_8k(x: np.ndarray, sr: int) -> np.ndarray:
    if sr == SAMPLE_RATE:
        return x
    g = np.gcd(sr, SAMPLE_RATE)
    return resample_poly(x, SAMPLE_RATE // g, sr // g)


def _silent_mask(x: np.ndarray, win: int) -> np.ndarray:
    n = len(x) // win
    rms = np.sqrt(np.mean(x[: n * win].reshape(n, win) ** 2, axis=1) + 1e-9)
    thr = max(rms.max() * 10 ** (-38 / 20), 30.0)
    return rms < thr


def clean(x: np.ndarray) -> np.ndarray:
    x = x - np.mean(x)
    win = int(0.01 * SAMPLE_RATE)
    silent = _silent_mask(x, win)
    voiced = np.flatnonzero(~silent)
    if voiced.size == 0:
        raise ValueError("clip is silent")
    pad = int(EDGE_PAD_S / 0.01)
    a = max(voiced[0] - pad, 0)
    b = min(voiced[-1] + 1 + pad, len(silent))
    x = x[a * win: b * win]
    silent = silent[a:b]
    # Squeeze inner pauses longer than MAX_INNER_PAUSE_S.
    keep = int(MAX_INNER_PAUSE_S / 0.01)
    chunks, i = [], 0
    while i < len(silent):
        j = i
        while j < len(silent) and silent[j] == silent[i]:
            j += 1
        seg = x[i * win: j * win]
        if silent[i] and (j - i) > keep:
            half = keep * win // 2
            seg = np.concatenate([seg[:half], seg[-half:]])
        chunks.append(seg)
        i = j
    x = np.concatenate(chunks)
    # 5 ms fades at the edges.
    f = int(0.005 * SAMPLE_RATE)
    x[:f] *= np.linspace(0, 1, f)
    x[-f:] *= np.linspace(1, 0, f)
    peak = np.max(np.abs(x))
    return np.round(x / peak * 32767 * 10 ** (PEAK_DBFS / 20)).astype(np.int16)


def max_inner_pause_s(pcm: np.ndarray) -> float:
    silent = _silent_mask(pcm.astype(np.float64), 80)
    best = run = 0
    for s in silent:
        run = run + 1 if s else 0
        best = max(best, run)
    return best * 0.01


# ---------------------------------------------------------------- samples
def render_samples() -> None:
    """_samples/hold_music_30s.wav and _samples/airline_call.wav (+ .labels.json)."""
    out_dir = AUDIO_DIR / "_samples"
    write_wav(out_dir / "hold_music_30s.wav", HoldPlayer().render(30.0))

    ts = load_all()
    t = ts.trees["airline_refund"]
    clip = lambda cid: read_wav(AUDIO_DIR / t.id / f"{cid}.wav")  # noqa: E731
    sr = SAMPLE_RATE
    parts: list[np.ndarray] = []
    labels: list[dict] = []
    pos = 0

    def add(pcm: np.ndarray, kind: str, name: str = ""):
        nonlocal pos
        parts.append(pcm.astype(np.int16))
        if kind != "silence":
            labels.append({"start_s": round(pos / sr, 3), "end_s": round((pos + len(pcm)) / sr, 3),
                           "kind": kind, "clip": name,
                           "caption": t.clips[name].caption if name in t.clips else ""})
        pos += len(pcm)

    def sil(s: float):
        add(np.zeros(int(s * sr), np.int16), "silence")

    sil(0.5)
    # Navigation: prompt, the caller waits ~0.7 s then sends a tone (on the other leg), the
    # IVR then needs a moment before the next prompt (>= 1 s silence between clips).
    for cid in ("welcome", "main", "refund_menu"):
        add(clip(cid), "speech", cid)
        sil(1.0 + 0.2 + timing.NEXT_PROMPT_GAP_S)
    add(clip("queue_msg"), "speech", "queue_msg")
    sil(timing.CLIP_GAP_S)
    # Hold with the tree's demo durations (DEMO=1 timing).
    hp = HoldPlayer()
    hold_total, every = t.hold.demo_hold_seconds, t.hold.demo_announce_every_s
    elapsed, k, next_ann = 0.0, 0, every
    while elapsed < hold_total:
        seg = min(next_ann, hold_total) - elapsed
        if seg > 0:
            add(hp.render(seg), "music", "hold_music")
            elapsed += seg
        if elapsed >= hold_total:
            break
        ann = t.hold.announcements[k % len(t.hold.announcements)]
        k += 1
        fade = hp.render(0.2).astype(np.float64) * np.linspace(1, 0, int(0.2 * sr))
        add(fade.astype(np.int16), "music", "hold_music")  # same 200 ms fade as the engine
        elapsed += 0.2
        sil(timing.ANNOUNCE_GAP_S)
        a = clip(ann)
        add(a, "speech", ann)
        sil(timing.ANNOUNCE_GAP_S)
        # Announcement time counts towards the hold clock, like the engine.
        elapsed += 2 * timing.ANNOUNCE_GAP_S + len(a) / sr
        next_ann = elapsed + every
    sil(timing.PICKUP_SILENCE_S)
    add(clip(t.agent.greeting), "speech", t.agent.greeting)
    sil(1.0)
    pcm = np.concatenate(parts)
    write_wav(out_dir / "airline_call.wav", pcm)
    (out_dir / "airline_call.labels.json").write_text(json.dumps(
        {"sample_rate": sr, "duration_s": round(len(pcm) / sr, 3),
         "note": "Ground truth segments; anything not listed is digital silence. "
                 "The last speech segment is the human agent greeting.",
         "segments": labels}, indent=1, ensure_ascii=False) + "\n")
    print(f"samples: hold_music_30s.wav 30.0 s, airline_call.wav {len(pcm) / sr:.1f} s")


# ---------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", action="store_true", help="only re-render audio/_samples")
    ap.add_argument("--only-missing", action="store_true",
                    help="skip clips whose WAV already exists (keeps human recordings)")
    args = ap.parse_args()
    if args.samples:
        render_samples()
        return

    ts = load_all()
    jobs, meta = [], {}
    for dir_name, cid, c, hint in ts.clip_refs():
        path = AUDIO_DIR / dir_name / f"{cid}.wav"
        voice = voice_for(hint, c.lang)
        meta[f"{dir_name}/{cid}.wav"] = {"caption": c.caption, "lang": c.lang, "tts": c.tts,
                                        "voice": voice}
        if args.only_missing and path.exists():
            continue
        jobs.append({"key": f"{dir_name}/{cid}", "voice": voice, "text": c.tts, "path": path})
    for cid, d in DISCLOSURES.items():
        path = API_ASSETS / f"{cid}.wav"
        if args.only_missing and path.exists():
            continue
        jobs.append({"key": f"api/{cid}", "voice": d["voice"], "text": d["tts"], "path": path})

    if jobs:
        print(f"synthesizing {len(jobs)} clips with espeak-ng ...")
        raw = synth_all(jobs)
        for j in jobs:
            x, sr = raw[j["key"]]
            pcm = clean(to_8k(x, sr))
            write_wav(j["path"], pcm)
            print(f"  {j['key']:<34} {len(pcm) / SAMPLE_RATE:5.2f} s  "
                  f"max pause {max_inner_pause_s(pcm):.2f} s  [{j['voice']}]")

    (AUDIO_DIR / "manifest.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False) + "\n")
    API_ASSETS.mkdir(parents=True, exist_ok=True)
    (API_ASSETS / "clips.json").write_text(json.dumps(
        {cid: {"file": f"{cid}.wav", "caption": d["caption"], "lang": d["lang"]}
         for cid, d in DISCLOSURES.items()}, indent=1, ensure_ascii=False) + "\n")
    render_samples()
    total = sum(p.stat().st_size for p in AUDIO_DIR.rglob("*.wav"))
    total += sum(p.stat().st_size for p in API_ASSETS.glob("*.wav"))
    print(f"total audio: {total / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
