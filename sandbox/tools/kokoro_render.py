"""Runs inside the hha-kokoro image (see gen_audio.py): /work/jobs.json -> /work/<i>.wav.

jobs.json: [{"voice": "hf_beta", "text": "..."}, ...]. The voice name's first letter is
Kokoro's language code (h = Hindi, a = US English, b = UK English), so one KPipeline per
language is built and shared by its voices. Output: 24 kHz mono PCM16, plus timings.json.
"""
import json
import time

import numpy as np
import soundfile as sf
from kokoro import KPipeline

REPO_ID = "hexgrad/Kokoro-82M"
SR = 24000

jobs = json.load(open("/work/jobs.json", encoding="utf-8"))
pipes: dict[str, KPipeline] = {}
timings = {"load_s": {}, "render_s": []}
for i, j in enumerate(jobs):
    lang = j["voice"][0]
    if lang not in pipes:
        t0 = time.perf_counter()
        pipes[lang] = KPipeline(lang_code=lang, repo_id=REPO_ID)
        timings["load_s"][lang] = round(time.perf_counter() - t0, 2)
    t0 = time.perf_counter()
    chunks = [np.asarray(a, dtype=np.float32) for _, _, a in pipes[lang](j["text"], voice=j["voice"], speed=1.0)
              if a is not None]
    dt = time.perf_counter() - t0
    audio = np.concatenate(chunks)
    sf.write(f"/work/{i:03d}.wav", audio, SR, subtype="PCM_16")
    timings["render_s"].append(round(dt, 3))
    print(f"  rendered {i + 1}/{len(jobs)} [{j['voice']}] {len(audio) / SR:5.2f} s audio in {dt:5.2f} s",
          flush=True)
json.dump(timings, open("/work/timings.json", "w"))
