# ivr-sandbox

Simulated Indian helplines: the phone network, the company IVR and the call centre, in one
FastAPI service on `:8100`. Interfaces are pinned in `docs/CONTRACTS.md` §1, §2, §4.

| Endpoint | What |
|---|---|
| `GET /healthz` | 200 only if every tree validates and every referenced clip WAV loads; else 503 with `errors` |
| `GET /directory` | `[{e164, tree, display_name}]`, the simulated companies' "official contact page" |
| `WS /ws/call` | api ↔ sandbox call protocol (μ-law 20 ms frames, captions, DTMF) |
| `WS /ws/agent` | the `/agent` tab (queue, pickup, scripted lines, PCM16 audio both ways) |
| `GET /debug/calls` | active + last 20 calls; sensitive input shown as `[redacted xN]` |

Env: `SIM_SPEED` (default 1) divides frame pacing, so all IVR timing (timeouts, hold,
announcement interval, gaps, all measured in call-audio time) shrinks by the same factor in
wall time. `DEMO` (default 1, same as the api) uses the trees' `demo_*` hold durations and
rings an open `/agent` tab as soon as a call enters hold (click-to-pick-up); `DEMO=0` uses
the full hold lengths.

## Layout

```
app/main.py        FastAPI app, /ws/call session (ringing -> start -> media ... -> stop)
app/engine.py      call engine: pacer (drift-corrected, monotonic schedule), tree walk, hold, agent leg
app/dtmf.py        streaming Goertzel DTMF decoder (+ tone generator for tests/tools)
app/agents.py      /ws/agent hub
app/trees.py       pydantic tree loader/validator (schema: trees/README.md)
app/hold_music.py  hold melody synthesized in code
app/audio.py       WAV I/O, clip store
app/g711.py        shared μ-law codec (byte-identical with api/app/g711.py; do not edit)
trees/*.yaml       IVR content (lead)
audio/<tree>/<clip>.wav, audio/common/<clip>.wav   prompt audio, 8 kHz mono PCM16, committed
audio/manifest.json   caption sidecar: file -> caption, lang, tts text, voice
audio/_samples/    detector-tuning samples (not in the image)
tools/gen_audio.py    regenerates all clips (+ api/assets disclosure clips, + samples)
tools/call_client.py  CLI that dials a tree; prints captions; type digits to press them
```

## Run / test

```bash
uv venv sandbox/.venv && uv pip install --python sandbox/.venv/bin/python -r sandbox/requirements-dev.txt
cd sandbox
SIM_SPEED=10 DEMO=1 .venv/bin/python -m pytest -q          # tests (conftest sets these too)
DEMO=1 .venv/bin/uvicorn app.main:app --port 18100         # local server
.venv/bin/python tools/call_client.py airline_refund --script 1,3,2 --save /tmp/call.wav
docker build -t hha-sandbox . && docker run --rm --name hha-sbx-dev -p 18100:8100 -e DEMO=1 hha-sandbox
```

`call_client.py`: type digits + Enter to send in-band tones, `o3` for an out-of-band
`sendDTMF`, `q` to hang up. `--script 1,3,2` presses each group after the next prompt ends;
`--scenario '{"drop_at_s": 5}'` passes chaos knobs; `--max-s 90` hangs up after 90 s of call audio.

## Audio

`tools/gen_audio.py` renders each clip's `tts` text with the Kokoro-82M neural TTS (weights and
voices Apache-2.0, ungated) in Docker: it builds a local image `hha-kokoro:0.9.4` once from
`tools/Dockerfile.kokoro` (pinned CPU torch + kokoro 0.9.4) and caches the model download in
`tools/.hf-cache/` (gitignored). Voices are Kokoro names: each tree's `voices.ivr`, and
`voices.agent` for `agent_*` clips (Hindi: `hf_alpha`, `hf_beta`, `hm_omega`, `hm_psi`);
`lang: en` clips and the disclosure lines use the voices set at the top of the script. Kokoro's
Hindi phonemizer runs espeak-ng inside that image (GPL-3.0, build-time only). Prompts are
pre-rendered and committed, so nothing synthesises speech during a call; on a laptop CPU the
10.8 s airline main menu renders in about 3.8 s and a full run of all 41 clips takes about
2 minutes. It then resamples to 8 kHz mono, trims edge silence, squeezes inner pauses to ≤ 400 ms (contract:
< 500 ms) and peak-normalises to -3 dBFS. It also writes `api/assets/disclosure_{hi,en}.wav`
+ `api/assets/clips.json`, and `audio/_samples/`.

**Human recordings are drop-in replacements.** Record the clip's `caption` text (or its
Devanagari `tts`), convert with `ffmpeg -i in.m4a -ar 8000 -ac 1 -sample_fmt s16 out.wav`,
and save it under the same name (e.g. `audio/airline_refund/main.wav`). Keep pauses inside a
clip under 500 ms and trim leading/trailing silence (the engine adds the ≥ 1 s gaps between
clips). Then run `tools/gen_audio.py --only-missing` (never the plain form, which would
overwrite recordings) and check `/healthz`. The healthcheck fails if a file is missing or
is not 8 kHz mono PCM16.

Hold music (`app/hold_music.py`) is synthesized at startup: a C-Am-F-G sine/triangle-ish pad
with constant-sum cross-fades plus a slow pentatonic melody, 16 s seamless loop, peak
-12 dBFS. No speech-like 3-8 Hz envelope modulation. Original, zero copyright risk.

## Behaviour notes

- Captions carry `text` + `lang` only, sent with the first frame of each speech clip.
- ≥ 1.2 s silence between consecutive clips; hold announcements pause the music, with 1 s
  of silence either side.
- `barge_in: false` menus ignore digits during the prompt and count `barge_in_violations`.
- Input nodes with `sensitive: true` log only "N digits received (redacted)". Digit values
  are only ever logged for menu choices; never for input nodes, hold or the agent leg.
- DTMF decoding (`app/dtmf.py`) runs on the inbound sample stream regardless of arrival
  timing (a stall mid-tone does not split it). One digit per tone: the same digit re-arms
  only after the tone's power has dropped by 10 dB for ~40 ms, so speech over a tone cannot
  double it. `sendDTMF` also works.
- Agent leg: with an `/agent` tab connected the call rings there (DEMO: as soon as it is in
  hold; otherwise after `hold_seconds`) and waits for Pick up; if no tab is connected (or all
  tabs leave) it auto-picks up after `hold_seconds` and plays the scripted lines 6 s apart.
  After pickup: 1.5 s silence, greeting, then the tab's mic is mixed into the call and each
  `next_line` plays the next scripted line. Inbound api audio is forwarded to the tab.
  A tab that closes or sends `hangup` ends the call (`stop.reason = hangup`). A `pickup`
  the sandbox refuses (another tab got it first, or it stopped ringing) is answered with
  `pickup_refused`.
- Chaos: `drop_at_s` = seconds after entering hold (`stop.reason = dropped`). It fires once
  per `(tree, seed, drop_at_s)` per 10 minutes, so the api's redial with the same scenario
  gets through. `menu_reorder` is not implemented (pre-rendered prompts speak fixed digits).
  `no_input_disconnect: false` makes menus repeat forever instead of hanging up.
