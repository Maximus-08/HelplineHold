# Contracts (binding for every service)

Owner: tech lead. SPEC.md says *what* to build; this file pins down the *interfaces* so the
sandbox, api and web can be built in parallel. If you need to change anything here,
stop and report back instead of changing it silently. Requirement IDs (API-n, SBX-n, WEB-n)
refer to SPEC.md §6.

## 0. Repo layout and ownership

```
docker-compose.yml        lead       (3 services, one host port: ${WEB_PORT:-8080})
data/helplines.json       lead       (directory; api loads it, see §5)
docs/CONTRACTS.md         lead
sandbox/                  sandbox    (FastAPI :8100, Python 3.12)
  trees/*.yaml            lead wrote the content; sandbox owns the loader
  audio/*.wav             sandbox    (8 kHz mono PCM16, committed, < 10 MB total)
api/                      api        (FastAPI :8000, Python 3.12)
  app/g711.py, app/directory.py   lead (done)
web/                      web        (React + Vite + TS, built into nginx:alpine)
  web/nginx.conf          lead (keep the routes)
deck/                     deck
```

Base images: exactly `python:3.12-slim` (api, sandbox), `node:22-alpine` (web build stage),
`nginx:alpine` (web runtime). Multi-arch tags only. No Git LFS. No downloads at container
start; anything fetched at build time has a pinned URL and SHA-256.

Never commit `.env` or secrets. Nothing in compose requires one.

## 1. Audio formats

| Link | Encoding | Framing |
|---|---|---|
| api ↔ sandbox (carrier-like) | 8 kHz mono **μ-law**, base64 in JSON | 160 samples = 20 ms per `media` event |
| browser ↔ api, browser ↔ sandbox | 8 kHz mono **PCM16 little-endian**, raw WebSocket **binary** frames | any multiple of 320 bytes (160 samples) |

Constants: `SAMPLE_RATE = 8000`, `FRAME_SAMPLES = 160`, `FRAME_MS = 20`.
μ-law silence byte is `0xFF`. Both Python services use a G.711 codec copied from
`api/app/g711.py` (numpy, no `audioop`).

**Time.** Detectors in the api measure *audio time* (frames received × 20 ms), never wall
time. `SIM_SPEED` (default 1) divides: sandbox frame pacing, sandbox timeouts and hold
durations, api outbound pacing, api wall-clock timers. Detectors are unaffected by it.

## 2. api ↔ sandbox call protocol (MockIVRProvider)

The api opens one WebSocket per call to `ws://ivr-sandbox:8100/ws/call` (env
`SANDBOX_WS_URL`). Text frames only, JSON. Field names follow the carrier stream events
(Plivo/Twilio) where one exists.

### api → sandbox

```json
{"event": "dial", "to": "+9118005550101", "tree": "airline_refund", "scenario": {}}
{"event": "media", "streamId": "<id>", "media": {"payload": "<base64 μ-law>"}}
{"event": "sendDTMF", "digit": "3"}
{"event": "hangup"}
```

- `dial` is the first message. `tree` comes from the directory entry's `sandbox_tree`.
  `scenario` holds optional chaos knobs (§2.3); `{}` means none.
- `media` from the api carries **everything the far end hears**: in-band DTMF tones
  (the default way the mock presses keys, SBX-3), the disclosure clip, and the user's
  mic audio after HANDOFF/TAKEOVER. Paced in real time (÷ SIM_SPEED).
- `sendDTMF` is the out-of-band path real providers use (Plivo). The sandbox must accept
  it too, but the mock provider uses in-band tones by default so the DSP is real.

### sandbox → api

```json
{"event": "ringing"}
{"event": "start", "streamId": "<id>", "start": {"callId": "<id>",
   "mediaFormat": {"encoding": "audio/x-mulaw", "sampleRate": 8000, "channels": 1}}}
{"event": "media", "streamId": "<id>", "sequenceNumber": "12",
   "media": {"timestamp": "240", "payload": "<base64 μ-law, 160 bytes>"}}
{"event": "caption", "streamId": "<id>", "text": "Refund ki jaankari ke liye 3 dabayein.", "lang": "hi"}
{"event": "stop", "streamId": "<id>", "reason": "hangup" }
```

- `start` = the call was answered. After `start`, the sandbox sends a **continuous** `media`
  stream, one frame every 20 ms (÷ SIM_SPEED), silence (`0xFF`) between clips, until `stop`.
- `caption` (our extension, not a carrier event) stands in for a perfect STT. It is sent
  **when a speech clip starts playing**, for every speech clip: menu prompts, messages,
  hold announcements, the agent greeting and scripted agent lines. It carries `text` and
  `lang` only. **It must never reveal node ids, node types, or whether the speaker is a
  human.** The api has to work that out from audio + text, exactly as with real STT.
  The tester's live mic audio on `/agent` has no caption.
- `stop.reason`: `hangup` (sandbox ended normally), `dropped` (chaos drop), `no_input`
  (IVR gave up after repeats), `busy`, `remote_hangup` (api sent `hangup`).
- Within one clip, pauses between sentences are < 500 ms. Between two clips there is
  ≥ 1 s of silence. (The api ends a prompt at ≥ 700 ms trailing silence.)

### 2.3 Chaos knobs (`scenario`, all optional, seeded)

```json
{"seed": 1, "menu_reorder": false, "drop_at_s": null, "no_input_disconnect": true}
```

Could-tier (SPEC §12). Implement `drop_at_s` (call drop during HOLD, `stop.reason="dropped"`)
and `menu_reorder` only if time allows. The menu loop is built into the PF tree, not a knob.

### 2.4 Sandbox IVR behaviour (SBX-1..8)

- **menu**: play prompt (caption at start). Then wait `timeout_s` for a digit. No input →
  replay the prompt, up to `max_repeats` (default 2), then play `no_input_goodbye` and
  `stop` with `no_input`. Invalid digit → play `invalid_option`, replay the prompt.
- **barge_in: false** (strict): digits decoded *while the prompt is playing* are ignored
  and counted as `barge_in_violations` for that call. `barge_in: true`: a digit during the
  prompt stops it and is accepted.
- **message**: play, then go to `next`.
- **input** (`digits: 6`, `sensitive: true`): play prompt, collect exactly N digits within
  `timeout_s`, then go to `next`. Any 6 digits are accepted. **Never log sensitive digits**,
  not even at debug level. Log "6 digits received (redacted)".
- **hold**: loop the hold melody (synthesized in code). Every `announce_every_s` play the
  next announcement (cycling the list). Agent pickup (SBX-6): if an `/agent` tab is
  connected, the call rings there and waits for **Pick up**; if no agent tab is connected,
  auto pick up after `hold_seconds`. In `DEMO=1` use the `demo_*` durations.
- **agent** (after pickup): 1.5 s silence, play the greeting clip (with caption), then relay
  the agent tab's mic into the call. Scripted mode: each `next_line` from the tab plays the
  next line clip (with caption). With no agent tab (auto pickup), play the scripted lines
  automatically, 6 s apart, then wait. Audio arriving from the api (disclosure line, user mic)
  is forwarded to the agent tab.
- DTMF decoding (Goertzel) runs on all inbound `media`; out-of-band `sendDTMF` is accepted.
- **Debug endpoint** (for tests, not used by api logic): `GET /debug/calls` →
  `[{"call_id","tree","node","state","digits_log":["1","3","[redacted x6]"],"barge_in_violations":0,"started_at"}]`.

## 3. Browser ↔ api

### REST (via nginx, same origin)

| Method + path | Body / response |
|---|---|
| `GET /healthz` | `{"ok": true}` |
| `GET /api/config` | `{"telephony":"mock","transcripts":"captions","intent":"rules","demo":true,"sim_speed":1,"version":"0.1.0"}` (WEB-8) |
| `GET /api/helplines` | `[{"id","display_name","category","simulated":true,"goals":[{"id","label"}],"numbers":[{"id","e164","type","hours","languages","source_url","source_domain","verified_on","open_now":true}]}]` |
| `POST /api/intent` | req `{"text": "mujhe refund chahiye"}` → `{"candidates":[{"helpline_id","display_name","goal","goal_label","confidence"}],"needs_pick": false}`. Top 3, sorted. `needs_pick` is true when the top confidence < 0.6 (API-2). |
| `POST /api/calls` | req `{"client_id","helpline_id","number_id","goal"}` (extra fields forbidden: a raw `number`/`e164` → **422**). Unknown helpline/number/goal → 422. That client already has an active call → **409**. OK → `201 {"call_id"}`. |
| `GET /api/calls/{call_id}` | snapshot, same shape as the WS `snapshot` event |

`client_id` is a UUID the browser keeps in `sessionStorage`.

### WebSocket `/ws/calls/{call_id}`

**Server → client, text frames**: JSON events, each with `type`, `t` (seconds since call
start, audio time when known) and `ts` (server epoch ms). The first frame after connect is
always `snapshot`.

| type | fields |
|---|---|
| `snapshot` | `state`, `helpline {id, display_name}`, `goal {id,label}`, `number {source_domain, verified_on}`, `history` (list of all events so far, minus audio), `modes` (as `/api/config`) |
| `state_changed` | `state`, `prev`, `reason` |
| `caption` | `text`, `lang`, `speaker`: `"ivr"` until a human is detected, then `"agent"`; `repeat` (bool, true when the repeat filter matched: UI shows it greyed as "skipped") |
| `menu_step` | `prompt_snippet` (≤ 80 chars), `digit`, `option_label`, `reason` (breadcrumb, WEB-3) |
| `dtmf_sent` | `by`: `"agent"` or `"user"`. For `agent`: `digits`. For `user`: `redacted: true`, `count` (never the digits) |
| `hold_tick` | every 1 s in HOLD: `wait_s`, `repeats`, `queue_position` (int or null) |
| `announcement_repeat` | `count`, `similarity` |
| `auth_wall` | `phrase` (the matched lexicon entry), `prompt_snippet` |
| `human_score` | `score`, `reasons` (list of strings), `decision`: `"none"` / `"possible"` / `"handoff"` |
| `alert` | `kind`: `"loop"` / `"possible_human"` / `"redial"` / `"cap_warning"` / `"no_input"` / `"off_hours"`, `message` |
| `cost_update` | `stt_seconds`, `naive_stt_seconds`, `llm_tokens_in`, `llm_tokens_out`, `telephony_minutes`, `inr_estimate`, `naive_inr_estimate`, `simulated: true` |
| `summary` | at ENDED/FAILED: `duration_s`, `hold_s`, `menu_steps`, `repeats_skipped`, `outcome` (`"handoff"`/`"takeover"`/`"hangup"`/`"failed"`/`"dropped"`) |
| `error` | `message` |

**Server → client, binary frames**: Listen-in audio (WEB-10), PCM16 8 kHz: the inbound call
audio (IVR, hold music, agent) mixed with our own outbound automated audio (DTMF tones,
disclosure line). Never the user's own mic.

**Client → server, text frames**:

```json
{"type": "takeover"}
{"type": "hangup"}
{"type": "keypad", "digits": "5"}
{"type": "auth_done"}
{"type": "listen", "on": true}
```

- `keypad`: user-typed digits, allowed in AUTH_WALL, TAKEOVER and HANDOFF. They bypass the
  automation guard (API-10), are sent as DTMF, and are **never logged, echoed or stored**.
  The server answers with `dtmf_sent {by:"user", redacted:true, count:n}`.
- `listen`: start/stop the binary Listen-in stream.

**Client → server, binary frames**: user mic, PCM16 8 kHz. The api bridges it into the call
only in HANDOFF and TAKEOVER; otherwise it drops it.

### Server states

`DIALING → NAVIGATING → HOLD → AUTH_WALL → HANDOFF`, plus `TAKEOVER`, `ENDED`, `FAILED`
(SPEC §5). `INTAKE` and `CONFIRM` exist only in the browser.

## 4. Browser `/agent` ↔ sandbox

WebSocket `/sandbox/ws/agent` (nginx strips `/sandbox`, so the sandbox serves `/ws/agent`).

**Sandbox → tab, text**:

```json
{"type": "queue", "calls": [{"call_id","display_name","state":"ringing","waiting_s":12}]}
{"type": "connected", "call_id": "...", "script": [{"index":0,"text":"Ji, kripya apna PNR number bataiye."}], "next_index": 0}
{"type": "line_played", "index": 0, "next_index": 1}
{"type": "ended", "call_id": "...", "reason": "remote_hangup"}
{"type": "pickup_refused", "call_id": "..."}   // only to a tab whose pickup lost (taken, not ringing)
```

`state` is `queued` (in hold, not yet ringing) or `ringing` (pickup available).

**Tab → sandbox, text**:

```json
{"type": "pickup", "call_id": "..."}
{"type": "next_line"}
{"type": "hangup"}
```

**Binary both ways**: PCM16 8 kHz. Tab → sandbox = tester's mic (relayed into the call after
the greeting finishes). Sandbox → tab = caller-side audio (what the api sends: disclosure
line, user's voice).

## 5. Directory (`data/helplines.json`)

Loaded and validated by `api/app/directory.py` (Pydantic, `extra="forbid"`); the api refuses
to boot on invalid data (API-1). `dial()` accepts only `(helpline_id, number_id)` pairs from
this file. All three Round 2 entries are simulated and point at sandbox trees.

## 6. Prompt wording grammar (sandbox captions ↔ api chooser)

Menu captions follow these patterns, so the option parser (API-3) can read them:

- Hindi (Roman script): `<label> ke liye <d> dabayein.`
- English: `For <label>, press <d>.` / `To <label>, press <d>.`
- `<d>` is a digit `0-9`, or the words `star` / `hash`.

Captions are in Roman-script Hindi (Hinglish) so every judge can read them. The audio
is generated from a separate Devanagari `tts` field.

## 7. As built (2026-11-29): additions and interpretations

Everything above holds. These details were settled during the build:

- **Time in the sandbox.** Timeouts, hold length and announcement gaps count *call-audio* time
  (frames sent × 20 ms). Frames go out every 20 ms ÷ SIM_SPEED, so each duration shrinks once in
  wall time while the api's detectors still see the full length.
- **Detector constants.** End of prompt = 0.75 s trailing silence (`END_SILENCE_S`); music =
  5.2 s (`MUSIC_MIN_S`). Both still satisfy SPEC's "≥ 700 ms" and "≥ 5 s".
- **Repeat filter.** Applied only in HOLD, and only when the caption text also matches the stored
  entry (digits normalised). In HOLD, captions are held until the 1.5 s fingerprint decision.
- **Human detector.** A segment with no transcript is capped at 0.3 (a scrap of hold music the VAD
  calls speech must not raise "possible human").
- **Chooser says ASK_USER.** The api emits `error` ("Please take over and choose") and goes to
  TAKEOVER with that reason. There is no separate `alert` kind for it, nor for AUTH_WALL (the
  `auth_wall` event is the alert).
- **REST/WS.** `snapshot` also carries `call_id`. Unknown `GET /api/calls/{id}` → 404; unknown
  WS call → `error` then close code 4404. `dtmf_sent {by:"user"}.count` is per keypad message.
- **Sandbox call setup.** Unknown tree or number → `stop: busy` with `streamId: null` and no
  `ringing`. `sequenceNumber` starts at 0, `timestamp` = seq × 20 ms. `start.start` also carries
  `streamId`.
- **Chaos.** `drop_at_s` counts from entering HOLD and fires at most once per (tree, seed,
  drop_at_s) in 10 minutes, so the api's redial gets through. `menu_reorder` is not implemented
  (pre-rendered prompts speak fixed digits). The api reads optional JSON from `SANDBOX_SCENARIO`
  and passes it as `dial.scenario`; it strips `drop_at_s` on the redial.
- **Agent leg.** In DEMO the call rings on `/agent` as soon as it reaches HOLD. A tab that closes
  mid-call counts as the agent hanging up. If every tab leaves while ringing, auto pickup after
  `hold_seconds`. A pickup during an announcement cuts it short.
- **Keypad privacy.** While user keypad tones are sent, the call is marked private so those tones
  are kept out of Listen-in (the digits are never played back).
- **Limits (bug-fix pass).** `POST /api/calls` → **429** when 5 calls are already active overall
  (the per-client 409 is checked first). A call with no WebSocket client for 120 s (÷ SIM_SPEED)
  is hung up with reason "user left" (`state_changed` reason + `summary.outcome = "hangup"`).
  Ended sessions are dropped from memory after 10 minutes.
- **AUTH_WALL resume rule (tightened from SPEC §5).** Resume on `auth_done`, or on a following
  non-auth prompt **only if the user has typed at least one keypad digit** during this AUTH_WALL.
  Otherwise stay in AUTH_WALL (fail safe: a two-clip auth request like "Enter your TPIN." /
  "To speak to an executive, press 9" must not let automation press 9 while the user types).
- **Automation clearing.** Entering TAKEOVER or AUTH_WALL drops queued automated audio (tones and
  any disclosure in progress); entering HANDOFF drops queued automated tones but lets the
  disclosure line finish. User keypad tones are never dropped.
