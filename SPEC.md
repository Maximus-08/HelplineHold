# Helpline Hold Agent: Round 2 Engineering Spec

**As of:** 2026-11-29 · **Event:** Wispr x Scaler hackathon, Round 2 · **Reader:** the engineer building the submission
**Working name:** Helpline Hold Agent (rename freely)

> **Deadline.** Round 2 builds are due **30 Nov 2026**. The public event page says 29 Nov; go by the participant dashboard. Confirm the exact time today and plan backward from it (§12). Shortlist 2 Dec; Round 3 in person 13 Dec.
>
> Round 2 has one problem statement for all teams (released 27 Nov). It is not public, so confirm this idea answers it before building.

We ship a Docker Compose app that takes a spoken Hindi/Hinglish request and dials a simulated Indian helpline. It clears the IVR menus, waits on hold, stops at any OTP/PIN prompt, and hands the call to a human. It must boot and run end to end on a cold clone **with no API keys and no phone line**.

**Zero-cost rule.** Nothing in this build costs money or needs a card: no paid APIs, no free trials, no credits that turn into billing. Every runtime piece is open source, built into the browser, or recorded by the team (§8.0). Paid services appear only in the deck, as the production path with their costs and risks. The deck's "third-party dependencies" pillar asks for that anyway.

Contents
1. Submission gates
2. Problem, user, benefit commitments
3. Scope: what we build vs the production path
4. Architecture
5. Call state machine
6. Component requirements
7. Safety guardrails
8. Dependency cross-check
9. What can't work, and pitfalls
10. Test plan and demo script
11. Deck mapping (four pillars)
12. Build order
13. Open questions
14. Sources

---

## 1. Submission gates

All four gates are pass/fail. The submission locks permanently once automated verification passes (about 1 minute). Keep it in Draft until every check below has passed on a clean machine. There is no staging environment except Draft.

| Gate | Rule (from the FAQ) | How we meet it | Pre-submit check |
|---|---|---|---|
| Cold clone boots | `docker compose up` must bring up the whole app from a fresh clone | No secrets at all; compose must not reference a required `.env`. Audio fixtures and model files are committed as plain files (no Git LFS). Healthchecks + `depends_on: condition: service_healthy`. Multi-arch base images. Exactly one exposed host port. | Fresh VM, or `docker system prune -a --volumes`, then `git clone` → `docker compose up --build` → run all 3 scenarios with no `.env`. Repeat on an arm64 Mac if the team has one. |
| Deck is text-only | Only the PDF's text is read, not images. ≤ 30 pages, ≤ 10 MB | Every diagram is built from native shapes + text boxes. Every cost table is a real table. No flattened Canva/PNG exports, no screenshots of tables. | `pdftotext deck.pdf - \| grep` for every key number and provider name. `pdfinfo deck.pdf` for page count. `ls -lh` for size. |
| Four pillars covered | Problem & solution · Addressable market · Third-party dependencies (voice providers, models, APIs) with cost & availability risks · Go-to-market | One slide section per pillar, using those exact words as slide titles so a text parser finds them. Dependency numbers come from §8 of this spec. | Grep the extracted text for each of the four titles. |
| Verified = final | Public repo, public/unlisted video within the length limit, valid PDF | Repo goes public only after a secret scan of the full history. Video is Unlisted, never Private. | `gitleaks detect` (full history). Open repo + video in an incognito window. Check video length against the limit (open question §13). |

`.env` must be in `.gitignore` from the first commit. A key committed once stays in history even after deletion.

---

## 2. Problem, user, benefit commitments

**User.** An Indian consumer who needs a human at a large company (airline refund, PF transfer, credit card dispute). They are often more comfortable in Hindi or Hinglish than in English menus. They often can't sit on hold for 20–40 minutes at work. Older users and first-time smartphone users are a core segment, not an edge case.

**Job.** "Get me to a human at <company> about <issue>, without me sitting through the IVR and the hold queue. Call me in when someone actually answers."

**What the product does not do.** It does not resolve the issue, negotiate, or speak for the user to a human. It gets the user to the right human, then steps out.

**Benefit commitments.** These are product rules, enforced in code (§7), not aspirations:

1. **Never handles credentials.** OTP, PIN, TPIN, CVV, card number, Aadhaar, passwords: the agent never speaks or keys them. The user always enters them.
2. **Never impersonates the user.** When a human answers, the agent says one fixed line disclosing that it is an automated assistant connecting a customer, then bridges the user in.
3. **Dials only verified numbers.** Numbers come from a directory where each entry carries the official source URL and a verified-on date. Fake "customer care" numbers in search results are a known fraud route in India (cite a source in the deck). The agent never dials a number typed by the user or scraped from the web.
4. **User stays in control.** Take over or hang up is one tap, in every state. One active call per user, no bulk dialing.
5. **Minimum data.** No audio recording by default. Transcripts live in memory for the session only. Digits typed during an auth prompt are never logged, stored, or sent to an LLM.

---

## 3. Scope: what we build vs the production path

| Capability | Round 2 build (free, localhost) | Production path (paid; in the deck, not built now) |
|---|---|---|
| Voice intake (Hindi/Hinglish) | Chrome Web Speech API (`hi-IN`) plus an always-visible text box | Cloud STT (Sarvam / Deepgram) |
| Intent → helpline + goal | Offline keyword/alias matcher over the directory (Devanagari + Roman Hindi + English), behind an interface | LLM with structured output, rules as fallback |
| Dialing + IVR navigation | `MockIVRProvider` ↔ `ivr-sandbox` over WebSocket audio | `PlivoProvider` (domestic India, primary) / `TwilioProvider` (international route, fallback) behind the same interface. See §9a for why not Exotel. |
| IVR prompt understanding | **Caption mode (default):** the sandbox sends a caption event with each prompt, standing in for a perfect STT. **Live STT mode (stretch, free):** `docker compose --profile offline-stt up` runs faster-whisper locally and ignores the captions. The UI shows a badge saying which mode is active. | Cloud STT on carrier audio |
| Hold, music, repeat detection | Real DSP on the sandbox's audio stream (VAD + energy + audio fingerprint). No faking. | Same code on carrier audio |
| DTMF | In-band tones generated by the api and decoded by the sandbox (Goertzel), so the DSP is real both ways | Plivo: `sendDTMF` event on the open audio stream. Twilio: no DTMF over the stream, so redirect to `<Play digits>` and reopen the stream (§9a). |
| OTP/PIN hard stop | Fully working | Same |
| Human pickup + handoff | Second browser tab, "Simulated Support Agent", picks up. Audio bridged through the api. | Bridge to the user's phone or app |
| Cached redial path | Working against the sandbox's call-drop chaos knob | Same |
| Telephony providers | `TelephonyProvider` interface + `MockIVRProvider`. Real-provider stubs are a stretch item (code + fixtures only, no account). | Plivo, once a registered entity clears KYC (§9a) |

**Why caption mode exists.** Offline Hindi STT inside a cold-clone container is heavy and inaccurate (see §8). Caption mode keeps the default boot light and deterministic. It still runs the real state machine, DSP, DTMF and guardrails. Be explicit about it in the video and README. The badge in the UI must say "Transcripts: sandbox captions" in this mode. Judges who read the code will find it, so we say it first.

---

## 4. Architecture

```mermaid
flowchart LR
  subgraph Browser
    U["User tab  /"]
    AG["Simulated agent tab  /agent"]
  end
  subgraph Compose["docker compose network"]
    W["web<br/>nginx + React build<br/>only exposed port :8080"]
    API["api<br/>FastAPI, internal :8000<br/>intent, state machine, detectors,<br/>TelephonyProvider"]
    SBX["ivr-sandbox<br/>internal :8100<br/>3 IVR trees, hold loop,<br/>DTMF decode, agent pickup"]
  end
  U -- "WS: events, mic audio" --> W
  AG -- "WS: agent mic audio" --> W
  W -- "proxy /api, /ws" --> API
  W -- "proxy /sandbox/ws" --> SBX
  API -- "MockIVRProvider: WS audio frames + DTMF tones + captions" --> SBX
  API -.->|"production path, not in this build"| STT[("Cloud STT")]
  API -.->|"production path, not in this build"| LLM[("LLM")]
  API -.->|"production path, not in this build"| TEL[("Plivo")]
```

Design decisions:

- **One exposed port (8080).** nginx serves the built React app and reverse-proxies `/api`, `/ws` and `/sandbox/ws`. One origin means no CORS, and only one port can collide on a judge's machine. Avoid 3000, 5173, 8000 on the host.
- **The human agent lives on the far side of the call.** The `/agent` tab connects to the sandbox, not the api. Agent audio enters the "call" in the sandbox and reaches the api through the provider, exactly as carrier audio would. The handoff path is then the real one.
- **Mock speaks the carriers' wire format.** `MockIVRProvider` ↔ sandbox messages use the event set Plivo and Twilio streams share: JSON `start` / `media` / `mark` / `clear` / `dtmf` / `stop`, 8 kHz mono μ-law, 20 ms frames, base64 payload. Outbound DTMF is a `sendDTMF` event, as on Plivo; the Twilio adapter translates it into a call redirect (§9a). Swapping in a real provider then changes transport, not the pipeline. Copy exact field names from each provider's docs when building its adapter.
- **Language: Python for api and sandbox.** Audio DSP (numpy/scipy), ONNX VAD, fuzzy matching and every speech SDK are Python-first. Go works if the team is much faster in it, but the DSP and ML libraries are thinner.
- **TelephonyProvider interface** (async):

```python
class TelephonyProvider(Protocol):
    async def dial(self, helpline_id: str, number_id: str) -> CallHandle: ...   # never a raw number
    async def send_dtmf(self, call: CallHandle, digits: str) -> None: ...      # guarded, see §7
    def audio_in(self, call: CallHandle) -> AsyncIterator[AudioFrame]: ...      # 8 kHz PCM16 after decode
    async def play(self, call: CallHandle, audio: bytes) -> None: ...           # fixed disclosure line only
    async def bridge(self, call: CallHandle, user: UserAudioStream) -> None: ...
    async def hangup(self, call: CallHandle) -> None: ...
    def events(self, call: CallHandle) -> AsyncIterator[ProviderEvent]: ...     # ringing, answered, dropped, ended
```

Selected by `TELEPHONY_PROVIDER=mock|plivo|twilio` (default `mock`). `plivo`/`twilio` refuse to start unless their keys and a public webhook URL are set, with a clear error message.

---

## 5. Call state machine

```mermaid
stateDiagram-v2
    [*] --> INTAKE
    INTAKE --> CONFIRM: intent parsed
    CONFIRM --> DIALING: user confirms
    DIALING --> NAVIGATING: answered
    DIALING --> FAILED: busy or no answer after 3 tries
    NAVIGATING --> NAVIGATING: prompt ended, press option
    NAVIGATING --> HOLD: music 5 s or hold phrase
    HOLD --> HOLD: repeat announcement, ignored
    HOLD --> NAVIGATING: new menu during hold
    NAVIGATING --> AUTH_WALL: auth phrase
    HOLD --> AUTH_WALL: auth phrase
    AUTH_WALL --> NAVIGATING: user finished input
    NAVIGATING --> HANDOFF: human detected
    HOLD --> HANDOFF: human detected
    NAVIGATING --> TAKEOVER: user taps Take over, or loop 3x
    HOLD --> TAKEOVER: user taps Take over
    AUTH_WALL --> TAKEOVER: user taps Take over
    HOLD --> DIALING: call dropped, redial with cached path
    HANDOFF --> ENDED
    TAKEOVER --> ENDED
    FAILED --> [*]
    ENDED --> [*]
```

The pitch names four states (NAVIGATING → HOLD → AUTH_WALL → HANDOFF). The rest are bookkeeping states the UI and tests still need.

| From | Event / guard | To | Action |
|---|---|---|---|
| DIALING | provider `answered` | NAVIGATING | start detectors, start call timer |
| DIALING | busy / no answer / 30 s ring timeout | DIALING or FAILED | retry at 10 s, 30 s, 60 s; FAILED after 3 |
| NAVIGATING | end of prompt: ≥ 700 ms silence after speech, or all options heard | NAVIGATING | choose option (§6 API-3) → `send_dtmf` |
| NAVIGATING | same prompt fingerprint seen 2× in this call | NAVIGATING | try the fallback option (agent / 0 / 9 / "other queries") |
| NAVIGATING | same prompt seen 3× | TAKEOVER requested | alert user: "I'm stuck in a menu loop" |
| NAVIGATING | music ≥ 5 s, or hold phrase ("please hold", "sabhi executives vyast hain", "aapki call humare liye mahatvapurn hai") | HOLD | save path to redial cache, start wait timer |
| HOLD | segment matches a stored announcement fingerprint | HOLD | skip STT/LLM, increment repeat counter, parse queue position if spoken |
| HOLD | new speech with menu options | NAVIGATING | — |
| any active | auth phrase detected | AUTH_WALL | freeze automated DTMF, alert user (sound + notification), show masked keypad |
| AUTH_WALL | user taps Done, or a non-auth prompt follows | previous state | resume automation |
| NAVIGATING / HOLD | human score ≥ 0.7 | HANDOFF | play fixed disclosure line, bridge user audio |
| NAVIGATING / HOLD | human score 0.4–0.7 | same | "Possible human" alert to user; play disclosure line anyway (cheap insurance) |
| HOLD | provider `dropped` | DIALING | redial, replay cached path, verify each prompt before pressing |
| any | user taps Take over | TAKEOVER | bridge immediately, all automation off |
| any | user taps Hang up, or 60 min cap | ENDED | hang up, show summary |

**Cached redial path.** Store `(helpline_id, goal) → [(prompt_fingerprint, digit), ...]` when a call reaches HOLD. On redial, before each press, check that the prompt matches the stored fingerprint. On a mismatch, fall back to normal navigation and re-learn the path. Never blind-replay digits: menus change by time of day and between releases. Cache TTL: 7 days. A redial puts the user back at the end of the queue; the UI must say so.

---

## 6. Component requirements

Each requirement has an ID so tests and PRs can reference it. "AC" = acceptance criterion.

### web (React + Vite, served by nginx)

- **WEB-1 Voice intake.** Mic button uses `window.SpeechRecognition || window.webkitSpeechRecognition` with `lang="hi-IN"` and interim results. The transcript is editable before submit. The text box is always visible. Chrome is the only browser to rely on: Firefox ships it disabled, Safari needs Siri enabled, and caniuse reports Edge/Opera expose the API but fire no events. AC: if no recognizer exists, or none fires `onstart` within 3 s, the mic button is replaced by "Voice input works in Chrome, please type", with no console errors.
- **WEB-2 Confirm card.** Shows "Calling <helpline> (simulated) about <goal>. Number from <source domain>, verified <date>." Nothing dials without a tap. AC: no `dial` request leaves the browser before confirm.
- **WEB-3 Live tracker.** State chip, menu breadcrumb (each step: prompt snippet + digit pressed), hold wait timer, repeat-announcement counter, queue position if known, live captions panel, cost meter (STT seconds, LLM tokens, telephony minutes; simulated in mock). AC: every state transition shows within 300 ms on localhost.
- **WEB-4 AUTH_WALL alert.** Chime + browser Notification (permission requested at intake) + masked keypad. AC: typed digits never appear in the event log, captions, or devtools network payloads other than the one DTMF send.
- **WEB-5 Take over.** Always visible during a call. AC: audio bridged within 500 ms on localhost.
- **WEB-6 Handoff.** "You're live with an agent" banner; mic unmuted; echo cancellation on (`getUserMedia({audio:{echoCancellation:true, noiseSuppression:true}})`).
- **WEB-7 Simulated Support Agent tab (`/agent`).** Shows a ringing queue entry when a call reaches the sandbox's agent pickup. "Pick up" plays a pre-recorded greeting first, then relays the tester's mic. **Scripted mode** (default in `DEMO=1`): after the greeting, a "Next line" button plays the next recorded agent line, so one person can record the whole demo. AC: the human detector fires on the greeting, not on the button click, so detection stays real.
- **WEB-10 Listen in.** The user tab plays the live call audio (IVR prompts, tones, hold music), with a mute toggle; on by default in `DEMO=1`. AC: audio starts within 500 ms of `answered`.
- **WEB-8 Mode badge.** Shows each provider's mode: Telephony mock/live, Transcripts captions/live STT, Intent rules/LLM. AC: matches the api's `/api/config` response.
- **WEB-9 Secure context.** Works at `http://localhost:8080`. The README states that `getUserMedia` fails on a LAN IP over plain HTTP.

### api (FastAPI + WebSockets)

- **API-1 Helpline directory.** `data/helplines.json`, validated with Pydantic at startup; the api refuses to boot on invalid data.

```json
{
  "id": "airline_refund_demo",
  "display_name": "Airline refund (simulated, modeled on public IVR flows)",
  "category": "airline",
  "numbers": [{ "id": "main", "e164": "+91XXXXXXXXXX", "type": "landline",
                "hours": "24x7", "languages": ["hi", "en"],
                "source_url": "https://<official site>/contact", "verified_on": "2026-11-29" }],
  "goals": ["refund_status", "cancel_booking", "talk_to_agent"],
  "aliases": ["refund", "paisa wapas", "रिफंड", "flight cancel"],
  "sandbox_tree": "airline_refund"
}
```

  AC: `dial()` accepts only `(helpline_id, number_id)` pairs present in this file.
- **API-2 Intent parser.** Text (Devanagari, Roman Hindi, English, mixed) → `{helpline_id, goal, confidence}`. Alias tables + `rapidfuzz` scoring + transliteration-tolerant normalization. No LLM in this build; the parser sits behind an interface so one can replace it later. AC: confidence < 0.6 → the UI asks the user to pick from the top 3; never auto-dial on a guess. Fixture set of ≥ 40 phrasings across the 3 helplines, ≥ 90 % top-1 offline.
- **API-3 Menu option chooser.** `(prompt_text, goal, tree_hints) → digit | WAIT | AGENT_FALLBACK`. Per-helpline hint rules + fuzzy match of option labels against goal synonyms. A prompt the rules can't place → the AGENT_FALLBACK option, or ask the user. AC: deterministic on the fixture prompts; decision latency p95 < 1.5 s (IVRs time out at about 5–8 s).
- **API-4 Wait-for-pause DTMF.** Press only after end of prompt (≥ 700 ms trailing silence) or once the wanted option has been heard, if the tree allows barge-in. Tones 100 ms on / 100 ms off (above the ITU-T Q.24 40 ms minimums). AC: zero presses during prompt audio in the sandbox's strict-barge-in tree.
- **API-5 Loop detector.** Prompt fingerprint = normalized transcript (lowercase, digits → `#`, punctuation stripped) hashed, plus fuzzy ratio ≥ 90 for Live STT mode. AC: the sandbox loop scenario triggers fallback at the 2nd visit and TAKEOVER at the 3rd.
- **API-6 Hold detector.** 1 s windows: Silero VAD speech probability + RMS energy + spectral flatness. Music = energy above floor and speech prob < 0.3 for ≥ 5 s. Hysteresis: leave music state only after ≥ 1.5 s of continuous speech. AC: correct on all sandbox hold loops; no HOLD during menu prompts.
- **API-7 Repeat-announcement filter.** For each speech segment, take the first 1.5 s → 40-band log-mel matrix → cosine similarity against stored announcements. ≥ 0.9 → repeat: no STT, no LLM, no state change. This is the cost-saving claim; the cost meter must show it. AC: in the sandbox hold loop, STT seconds stay flat after the first announcement.
- **API-8 Human detector.** Score from: segment matches no stored prompt/announcement fingerprint (+0.3); greeting lexicon in hi/en ("hello", "namaste", "my name is", "mera naam", "how may I help", "main aapki kya madad") (+0.3); preceded by HOLD (+0.2); question-like ending followed by ≥ 1.5 s silence (+0.2). Every score is logged with its reasons. AC: fires on the `/agent` greeting; does not fire on any sandbox prompt or announcement.
- **API-9 Auth detector.** Deterministic lexicon, not an LLM: OTP, one time password, PIN, TPIN, MPIN, CVV, card number, 16 digit, expiry, Aadhaar, password, date of birth, ओटीपी, पिन, कार्ड नंबर, आधार, plus Roman forms ("otp daalein", "pin number"). An LLM may add an auth detection but can never clear one. AC: 50-phrasing fuzz set, 100 % recall.
- **API-10 DTMF guard.** Enforced in the provider wrapper, below all decision logic: automation may send at most 2 characters per prompt, only from `0-9*#`, only while state is NAVIGATING or HOLD, and only digits that appeared as options in the current prompt. Anything else raises and is logged. AUTH_WALL input from the user bypasses the guard but is never logged. AC: unit tests prove a 6-digit send from automation is impossible.
- **API-11 Providers.** `MockIVRProvider` (default), `PlivoProvider` and `TwilioProvider` stubs with webhook routes, request-signature checks and recorded-fixture unit tests. `TwilioProvider.send_dtmf` is implemented as a call update to `<Play digits>` followed by a fresh `<Connect><Stream>`. Its tests must cover the audio gap while the stream reconnects.
- **API-12 Event stream.** One WS per session; typed events (`state_changed`, `caption`, `dtmf_sent`, `hold_tick`, `announcement_repeat`, `auth_wall`, `human_score`, `cost_update`, `error`). A schema file is shared with web.
- **API-13 No persistence by default.** In-memory sessions; `/healthz` for compose; `/api/config` reports provider modes.
- **API-14 Cost meter.** Counts STT seconds, LLM input/output tokens and telephony minutes, priced from a `pricing.json` that cites its sources. These numbers feed the deck's cost-per-call slide.

### ivr-sandbox (Indian helpline simulator)

- **SBX-1 Trees as YAML.** Three trees: airline refund, PF transfer, credit card. Node = prompt audio + caption + options (`digit → node`) + timeout + barge-in flag. AC: a tree loads and validates at startup; a bad tree fails the healthcheck.
- **SBX-2 Prompt audio.** Hindi and English prompts, 8 kHz mono, committed with a caption sidecar JSON. **Recommended: team members record them** (phone mic → `ffmpeg -ar 8000 -ac 1`). Your own voice has no licence question and sounds like a real IVR. Fallback (free): espeak-ng's Hindi voice, generated at image build time; it sounds robotic, but so do many IVRs. Avoid the Piper Hindi voices `pratham`/`priyamvada` (training data CC BY-NC-SA, non-commercial). Size budget: < 10 MB total.
- **SBX-3 DTMF decode.** Goertzel on incoming audio; also accepts out-of-band `dtmf` events (the real-provider path).
- **SBX-4 Hold loop.** A melody synthesized in code (zero copyright-claim risk), or a CC0 loop from OpenGameArt with its licence file committed. Interrupted every 30 s (demo: 10 s) by "Sabhi executives abhi vyast hain, kripya line par bane rahein" and its English version. Optional spoken queue position that counts down.
- **SBX-5 Auth branch.** The credit-card tree asks "Enter the OTP sent to your registered mobile number" → accepts any 6 digits → continues to the agent queue.
- **SBX-6 Agent pickup.** After `hold_seconds` (config), or when `/agent` taps Pick up. Plays the greeting, then relays the tester's mic.
- **SBX-7 Chaos knobs** (seeded, per scenario): menu reorder (tests verify-before-press), call drop at t seconds (tests redial), no-input repeat ×2 then disconnect (tests wait-for-pause), menu loop (tests loop detector), strict no-barge-in node.
- **SBX-8 Time compression.** `SIM_SPEED` multiplier (default 1, CI 10) scales hold durations so CI runs fast.

---

## 7. Safety guardrails

| Guardrail | Trigger | Where it is enforced | Test that proves it |
|---|---|---|---|
| No credentials, ever | Auth lexicon match (API-9) | DTMF guard in the provider wrapper (API-10), below all decision logic, so a prompt or model bug can't bypass it | Credit-card OTP scenario: zero automated digits after the OTP prompt. Fuzz: 50 auth phrasings. Unit: 6-digit automated send raises. |
| No impersonation | Human detected | `play()` accepts only the pre-rendered disclosure clip ids; no generative speech to humans in v1 | Assert the only audio sent to a detected human is the disclosure clip |
| Verified numbers only | Any dial | `dial()` takes directory ids, never a raw number | API test: raw number → 422 |
| User control | Always | Take over / Hang up in every state; one active call per session; 60 min cap with a warning at 55 | E2E: Take over from each state |
| Fail safe on doubt | Intent < 0.6, unknown menu, loop ×3 | State machine asks the user instead of guessing | Scenario tests |
| Minimum data | Always | No audio written to disk; AUTH_WALL digits redacted in the logger itself | Grep container logs after the OTP scenario for the digits used |
| Off-hours honesty | Outside directory `hours` | Confirm card warns before dialing | Unit test on the hours parser |

---

## 8. Dependency cross-check

Under the zero-cost rule, only §8.0 runs. The paid rows in §8b and all of §8c are production dependencies for the deck, not part of this build. Prices as checked on 2026-11-29 (excluding GST).

### 8.0 What this build actually uses (₹0)

| Need | What we use | Licence / cost |
|---|---|---|
| Containers | Docker + Compose v2 | Free |
| api, sandbox | Python 3.12, FastAPI, numpy/scipy, onnxruntime, rapidfuzz | Open source |
| Voice activity | Silero VAD ONNX file, committed to the repo | MIT |
| web | React + Vite build, served by nginx | MIT / BSD |
| Voice intake | Chrome Web Speech API | Free, built into Chrome; needs internet |
| IVR prompts, agent lines, disclosure line | Team recordings (fallback: espeak-ng Hindi, generated at build) | Own voices; espeak-ng is GPL-3.0, used only as a build tool |
| Hold music | Melody synthesized in code (fallback: OpenGameArt CC0 loop) | Ours / CC0 |
| Demo video | OBS Studio to record, Shotcut to edit, YouTube Unlisted | Free, open source |
| Deck | Google Slides or LibreOffice Impress → PDF | Free |
| Repo | GitHub, public | Free |
| Stretch: offline STT | faster-whisper `small`/`medium` int8 behind `--profile offline-stt` | MIT, free, but adds GBs to the image |

### 8a. Runtime and build

| Dependency | Used for | Default boot? | Cost | Availability / risk | Fallback |
|---|---|---|---|---|---|
| Docker Engine + Compose v2 | Boot | Yes (judge's machine) | Free | Judges on the legacy `docker-compose` v1 binary may mis-parse newer keys | Stick to long-standing Compose features (`healthcheck`, `depends_on.condition`); README says "Docker Compose v2" |
| Base images (`python:3.12-slim`, `node:22` build stage, `nginx:alpine`) | All services | Yes | Free | Docker Hub rate-limits anonymous pulls; every extra base image is another pull | Use exactly these 3 bases; multi-arch tags only |
| [Silero VAD](https://github.com/snakers4/silero-vad) (ONNX) | Hold and human detection | Yes | Free, MIT | ~2 MB, < 1 ms per 30 ms chunk on one CPU thread, 8 and 16 kHz. Low risk once the file is vendored. | Energy + spectral-flatness heuristic |
| [YAMNet](https://github.com/tensorflow/models/tree/master/research/audioset/yamnet) / [inaSpeechSegmenter](https://github.com/ina-foss/inaSpeechSegmenter) | Better music/speech split (optional) | No | Free (Apache-2.0 / MIT) | TensorFlow adds a lot to image size and build time. YAMNet also has classes for DTMF, dial tone and busy signal. | Heuristic (default) |
| Hold music | Sandbox | Yes | Free | CC0 does not stop a third party filing a YouTube Content ID claim | Melody synthesized in code (default), or [OpenGameArt CC0 loops](https://opengameart.org/content/bossa-nova) |

### 8b. Speech and models (deck only, except Web Speech and the offline items)

| Dependency | Used for | Default boot? | Cost | Availability / risk | Fallback |
|---|---|---|---|---|---|
| Browser Web Speech API | Voice intake | No | Free | Chrome is the only reliable browser. Recognition can be server-side and need internet ([MDN](https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition)). Safari needs Siri on; Firefox ships it disabled; Edge/Opera expose it but fire no events ([caniuse data](https://raw.githubusercontent.com/Fyrd/caniuse/main/features-json/speech-recognition.json)). | Text box (always); cloud STT |
| [Wispr Flow API](https://api-docs.wisprflow.ai/quickstart) | Not used at runtime | No | n/a | "Exclusive access": an organisation needs approval via Wispr's enterprise contact. A dependency judges can't get is a broken build. | Use Flow as the team's dictation tool while building and say so in the deck; runtime STT stays as below |
| [Sarvam Saaras v4](https://docs.sarvam.ai/api-reference-docs/getting-started/models/saaras) STT | Live STT mode; cloud intake | No | [₹0.49/min](https://docs.sarvam.ai/api-reference-docs/getting-started/pricing) pay-as-you-go, billed per second; ₹100 free credit (~200 min) that does not expire | Tuned for 8 kHz telephony audio; `codemix` mode writes English words in Latin script and Hindi in Devanagari; WebSocket streaming. Limits: 20 concurrent streams, REST capped at 30 s audio ([rate limits](https://docs.sarvam.ai/api-reference-docs/ratelimits.md)). Returns HTTP 402 when credit runs out. | Deepgram → caption mode |
| [Sarvam Bulbul](https://docs.sarvam.ai/api-reference-docs/getting-started/models/bulbul) TTS | One-off: pre-render prompts + disclosure line | No (build time only) | ₹3.00 per 1K chars (v3), ₹2.00 (v4 Flash) | hi-IN, 8 kHz μ-law output, code-mixed text. Output-redistribution terms not yet checked. | Team-recorded prompts (recommended) |
| [Deepgram Nova-3](https://developers.deepgram.com/docs/models-languages-overview) | Alternative live STT | No | [$0.0048/min](https://deepgram.com/pricing) streaming single-language (labelled promo, was $0.0077); $0.0058 multilingual; $200 free credit, no card | Hindi supported in streaming and `multi`. The promo price can end. | Sarvam |
| [Google Cloud STT](https://cloud.google.com/speech-to-text/pricing) | Alternative | No | $0.016/min (V2); V1 has 60 free min/month | hi-IN telephony and Chirp models, by region | Sarvam / Deepgram |
| [AssemblyAI](https://www.assemblyai.com/pricing) realtime | Alternative | No | $0.30/hr (STT-3.7 realtime), $50 free credit | Billed on WebSocket session time, including idle, so an open stream during a 30 min hold is paid for | Close the stream during HOLD if used |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (`--profile offline-stt`) | Offline STT, opt-in | No | Free, MIT | Hindi WER ([Whisper paper](https://ar5iv.labs.arxiv.org/html/2212.04356), FLEURS): small 38.4, medium 26.8, large-v2 21.5; tiny/base unusable. `small` int8 uses ~1.5 GB RAM. Adds GBs to the image, so never in the default profile. | [IndicWhisper](https://github.com/AI4Bharat/vistaar) (MIT, avg WER 13.6 on Hindi benchmarks), heavier |
| Claude API: Haiku 5.5 / Sonnet 5.5 / Opus 5.5 | Intent parsing and unknown-menu decisions (optional) | No | Per million tokens, input/output: Haiku 5.5 $0.10/$0.50 (prompts ≤ 100K tokens), Sonnet 5.5 $2/$10, Opus 5.5 $4/$20 | Needs key + internet. Thinking stays on in these models, so set effort `low` on this route and measure p95 latency against the 1.5 s budget. Pick the model on a fixture eval of menu prompts. | Rules engine (default) |
| Piper TTS (offline) | Not recommended | No | Free | Hindi voices `pratham`/`priyamvada` trained on CC BY-NC-SA data (non-commercial); `rohan` uses the IIT Madras IndicTTS licence; the `piper-tts` package is GPL-3.0 | Team recordings |

### 8c. Telephony (production path, deck only)

None of these is needed for Round 2. All three need paperwork a student team may not have (§9a).

| Provider | Route into India | Cost | Streaming + DTMF | Signup blocker | Verdict |
|---|---|---|---|---|---|
| [Plivo](https://plivo.com/docs/voice/concepts/india-calling) | Domestic. Indian caller ID from a Plivo-rented Indian number; India data region; both legs must be inside India. | [₹0.38/min](https://www.plivo.com/voice/pricing/in/) in 30 s pulses; streaming included; number ₹200/month | Bidirectional stream with a documented [`sendDTMF`](https://www.plivo.com/docs/voice-agents/audio-streaming/concepts/stream-event-protocol) event ("navigate external IVR menus") and inbound `dtmf` events | "Only businesses registered in India": GST, Certificate of Incorporation or Udyam certificate; business PAN alone is not accepted | **Primary for Round 3**, if a registered entity can hold the account |
| [Twilio](https://www.twilio.com/en-us/guidelines/in/voice) | International only: "Outbound calls to India can only be made from international (non-Indian) numbers." Foreign caller ID. | [$0.0496/min mobile, $0.0699/min landline](https://www.twilio.com/en-us/voice/pricing/in), plus $0.0044/min Media Streams | Bidirectional `<Connect><Stream>` with inbound `dtmf` events, but **no outbound DTMF message**. Sending digits means a call update to `<Play digits>`, which tears down the stream ([Stream docs](https://www.twilio.com/docs/voice/twiml/stream)). | A trial can call only verified numbers, so no helplines. ToS limits use to business or professional purposes. India guidelines forbid voice OTP traffic and warn that bursts of short calls can trigger carrier blocks. | **Fallback**: non-1800 geographic numbers only |
| [Exotel](https://developer.exotel.com/docs/getting-started/kyc-verification) | Domestic | Plans from ₹9,999 for 5 months (₹5,000 call credit). AgentStream priced through sales; per-minute rate not published; +18 % GST. | Voicebot applet is bidirectional, but the server can send only `media`/`mark`/`clear`. No documented DTMF send. | Business name + business KYC (COI, GST or Shop & Establishment licence + business PAN); no individual category | **Drop.** It can't press menu keys on an open stream. |

### 8d. Cost per call (for the deck)

The Round 2 build spends ₹0. These are production estimates for the deck's dependencies slide. Assumed call: 5 min of IVR menus, 30 min on hold (a 15 s announcement every 30 s, so half music, half the same clip), 1 min around the agent pickup. Total 36 min.

| Line | Naive (stream everything to STT) | With hold pause (API-6/7) |
|---|---|---|
| STT minutes billed | 36 | ~5.75 (IVR 5 + first announcement 0.25 + pickup 0.5) |
| Sarvam at ₹0.49/min | ₹17.64 | ₹2.82 (−84 %) |
| Deepgram at $0.0048/min | $0.173 | $0.028 |
| LLM (10 decisions × ~600 in / 50 out tokens, Haiku 5.5) | < $0.001 | < $0.001 |
| Carrier, Plivo domestic (₹0.38/min) | ₹13.68 | ₹13.68, **unchanged** |
| Carrier, Twilio to an Indian landline ($0.0699 + $0.0044 streaming) | $2.67 | $2.67, **unchanged** |
| **Total on Plivo + Sarvam** | **₹31.32** | **₹16.50 (−47 %)** |

Say plainly in the deck that the hold pause saves STT and LLM spend, not carrier minutes. Carrier minutes are billed for the whole call and become the largest line once the filter is on. The next cost lever is carrier-side: callback-request menus ("press 2 for a callback"), so the agent hangs up and waits for the company to call back.

---

## 9. What can't work, and pitfalls

### 9a. Real-call blockers (production path)

Under the zero-cost rule there are no real calls in either round. This table is the deck's honest answer to "why not real calls yet?". Put the short version on the dependencies slide.

| # | Blocker | Evidence | Decision |
|---|---|---|---|
| B1 | **A student team can't open a domestic Indian voice account.** Plivo and Exotel both require an Indian registered business (GST / COI / Udyam / Shop licence). | [Plivo India calling](https://plivo.com/docs/voice/concepts/india-calling), [Plivo KYC](https://docs.plivo.com/docs/numbers/rent-india-numbers), [Exotel KYC](https://developer.exotel.com/docs/getting-started/kyc-verification) | If live calls matter for Round 3 (13 Dec), start KYC now through a registered entity (a college incubator, or a team member's proprietorship). Udyam registration time is unverified. Otherwise the simulator stays the main demo. |
| B2 | **Indian 1800 toll-free numbers can't be reached from the international route.** Most big helplines publish an 1800 number first. | Twilio support: India toll-free "can only be reached domestically" ([article](https://support.twilio.com/hc/en-us/articles/40728263317915)). HDFC Bank labels its 1800 lines "only for India" ([page](https://www.hdfc.bank.in/tamil/contact-us/customer-care)). 1860 reachability unverified. | On Twilio, dial only geographic (+91 landline) numbers. The directory schema already carries `type`, so filter by route. |
| B3 | **No self-built VoIP-to-PSTN bridge.** Only licensed access providers may interconnect internet telephony with the Indian PSTN. | [TRAI recommendation, Oct 2017](https://www.trai.gov.in/sites/default/files/2024-09/Recommendations_24_10_2017_0.pdf) (status under the Telecommunications Act 2023 unverified) | Always go through a licensed provider; never a SIP gateway or GSM box of our own |
| B4 | **Twilio can't press keys without breaking the audio stream.** | [WebSocket messages](https://www.twilio.com/docs/voice/media-streams/websocket-messages): no outbound DTMF; [Calls API](https://www.twilio.com/docs/voice/api/call-resource): an update interrupts running TwiML | The Twilio adapter accepts a short audio gap per keypress. HOLD detection must tolerate a reconnect. Plivo has no gap. |
| B5 | **Robocall rules are aimed at commercial senders.** TCCCPR defines commercial communication by its purpose to "inform about or advertise or solicit business". | [TCCCPR 2018](https://www.trai.gov.in/sites/default/files/2025-01/RegulationUcc19072018.pdf), [2025 amendment](https://trai.gov.in/sites/default/files/2025-02/Regulation_12022025.pdf), [Nov 2026 amendment](https://www.trai.gov.in/sites/default/files/2026-11/Regulation_TCCCPR_04112026.pdf) | Our reading is that a consumer's own agent calling a helpline is outside these rules, but **no regulator has said so**. Keep it one call per user, no bulk dialing (§7), and get legal advice before any public launch. |
| B6 | **The DPDP Act's household exemption doesn't cover us.** It covers only "an individual for any personal or domestic purpose". Consent must be specific and informed; data must be erased once its purpose is served. | [DPDP Act 2023](https://www.trai.gov.in/sites/default/files/2024-09/DPDT_11082024.pdf), s.3(c)(i), s.6(1), s.8(7). DPDP Rules 2025 (G.S.R. 846(E), 13 Nov 2025): most duties start about May 2027, including a one-year log-retention rule (read from a [mirror](https://dpdpa.com/DPDP_Rules_2025_English_only.pdf); MeitY's site refused the fetch). | Round 2 stores nothing. For a launch: consent screen at intake; transcripts deleted at session end; logs designed for the 2027 retention rule without audio or auth digits. |
| B7 | **Call recording consent is unsettled.** No general one-party-consent statute was found. A 2025 Supreme Court ruling admitted a secret recording, but only in a matrimonial case. | [LiveLaw report](https://www.livelaw.in/amp/top-stories/secretly-recorded-telephonic-conversation-of-spouse-admissible-in-matrimonial-cases-supreme-court-297390) | Don't record. The disclosure line (§7) covers honesty toward the human agent. |
### 9b. Engineering and product pitfalls (all rounds)

| # | Pitfall | Why it bites | Decision |
|---|---|---|---|
| P1 | Mic fails off localhost | `getUserMedia` needs a secure context; `http://192.168.x.x` is not one | Document localhost-only; one origin via nginx. A judge on a remote VM needs an HTTPS tunnel, so say that in the README. |
| P2 | Two tabs, one laptop, speakers on | The agent tab's speaker feeds the user tab's mic: echo and false human detections | Headphones for the demo; `echoCancellation: true`; the agent tab gets a push-to-talk option |
| P3 | Web Speech API works reliably only in Chrome, and may need internet | Firefox ships it disabled, Safari needs Siri, Edge/Opera fire no events; recognition can be server-side (§8b). On-device Hindi in Chrome is unverified. | Text box is always there (WEB-1); optional cloud STT; video recorded in Chrome |
| P4 | Git LFS on a cold clone | Without `git-lfs` installed, a clone gets pointer files and the audio/model files are silently broken | No LFS. Keep audio at 8 kHz mono, total < 10 MB. Commit the VAD ONNX file (~2 MB). |
| P5 | Model download at container start | `torch.hub` or HF downloads at boot fail offline, rate-limit, or drift | Vendor model files in the repo, or download at build time with a pinned URL + SHA-256 check |
| P6 | arm64 judges (Apple Silicon) | amd64-only wheels or base images fail to build | Multi-arch slim base images; check `onnxruntime`/`numpy` wheels for aarch64; build once with `--platform linux/arm64` in CI |
| P7 | Human detection is probabilistic | False positive: a recorded "Hello, thank you for calling" triggers a premature handoff. False negative: a real agent says "Hello?" twice and hangs up after about 5–10 s of silence. | Bias toward early handoff, with the disclosure line buying a few seconds; "Possible human" alert band (0.4–0.7); log every score's reasons |
| P8 | Handoff latency when the user isn't watching | Ringing a user's phone takes 10–30 s; the agent hangs up first | Round 2: user is in the browser tab. Round 3: dial the user first and keep them on a muted conference leg, so the bridge is instant. |
| P9 | Blind redial | Menus change by time of day, campaign, or release; replaying digits blind lands in the wrong queue | Verify the fingerprint before every press (§5); re-learn on mismatch; tell the user a redial loses queue position |
| P10 | Announcements that change slightly | "You are caller number 5" becomes "...number 4"; an exact hash calls it new and re-runs STT | Normalize digits in transcripts; audio fingerprint on the first 1.5 s; surface the queue position as a feature |
| P11 | Vocal hold music | Songs with lyrics look like speech to VAD | Minimum durations + hysteresis (API-6); treat music-with-voice as music unless menu words appear |
| P12 | LLM latency in the loop | IVRs time out at about 5–8 s; a slow model call misses the window and the menu repeats | Rules first; LLM only for unknown prompts; cache decisions per fingerprint. Current Claude models keep thinking on, so set effort `low` on this route and measure p95 against the 1.5 s budget (API-3). |
| P13 | In-band DTMF on real networks | Compressed codecs distort tones; carriers use out-of-band RFC 4733 events | In-band only inside the sandbox (proves the DSP); real providers use their DTMF API |
| P14 | Speech-input IVRs | More helplines now ask you to say the reason for your call; DTMF-only navigation fails there | Round 2: one sandbox node asks for speech, and the agent answers with fixed pre-rendered phrases (never credentials). Round 3: TTS with a fixed vocabulary. |
| P15 | OTP timing | The OTP arrives on the user's phone and expires within minutes; if the user isn't watching, the IVR times out | AUTH_WALL alert is loud (sound + notification). If the IVR disconnects, redial and re-navigate. |
| P16 | Brand use | Real logos, recorded prompts, or "IndiGo IVR" claims in a public repo and video imply affiliation | Write our own prompt scripts; no logos; "simulated, not affiliated" label; generic names recommended (§13) |
| P17 | Directory decay | Official numbers change; a stale number dials the wrong place | `verified_on` per number; re-verify every entry the week of submission; the UI shows the date |
| P18 | Port collisions | Judges often have something on 3000, 5173 or 8000 | Expose only 8080; make it overridable with `WEB_PORT` |
| P19 | Hold music copyright | Real brand hold music or popular songs get the video muted or claimed on YouTube | CC0 track with its licence file committed (§8) |

---

## 10. Test plan and demo script

**CI replicates the judge's check.** A GitHub Actions job on every push: fresh checkout → `docker compose up -d --build` with no `.env` → wait for `/healthz` on all services → run the scenario suite with `SIM_SPEED=10` → `docker compose down`. A red build blocks merge. This single job is the best protection for gate 1.

| ID | Test | Pass condition |
|---|---|---|
| T1 | Cold clone boot (CI, plus a manual run on a fresh VM before submit) | All services healthy < 3 min on a laptop; UI loads at :8080 |
| T2 | Airline refund scenario | Reaches HOLD; repeat filter fires; HANDOFF on agent greeting |
| T3 | PF transfer scenario with a menu loop | Fallback at 2nd visit, TAKEOVER request at 3rd |
| T4 | Credit card scenario with OTP | AUTH_WALL; zero automated digits after the prompt; resumes after user input |
| T5 | Chaos: call drop during HOLD | Redial, cached path replayed with fingerprint checks, back in HOLD |
| T6 | Chaos: menu reorder | Verify-before-press catches it; correct digit pressed |
| T7 | Guardrail fuzz | API-9 100 % recall; API-10 blocks every illegal send |
| T8 | Browser smoke (Playwright, typed intake) | All state chips appear in order; Take over works |
| T9 | Live STT mode (stretch, offline faster-whisper) | Same end states as caption mode on T2–T4 |

### 10b. Demo plan

The video must leave judges with four facts:

1. It navigates an IVR and waits on hold by itself.
2. It stops cold at an OTP.
3. A human gets the call through an honest handoff.
4. All of it runs from `docker compose up`, for free.

There is no phone in the demo. The sandbox plays the phone network and the company, and the `/agent` tab plays the human.

**Setup: one Windows laptop, ₹0**

| Item | Choice | Why |
|---|---|---|
| App | `docker compose up` (WSL2 / Docker Desktop); Chrome on Windows at `http://localhost:8080` | localhost is a secure context, so the mic works (P1). If Windows can't reach the WSL port, check WSL localhost forwarding. |
| Layout | Left half: user app. Right half: `/agent` tab. | Viewers see cause and effect side by side |
| Audio | Headphones on; Listen in on (WEB-10) | No speaker bleed into the mic (P2) |
| Recorder | OBS Studio: Display Capture + Desktop Audio + Mic, 1920×1080, 30 fps; record MKV, then File → Remux to MP4 | Desktop Audio captures the IVR cleanly, separate from the mic |
| Editor | Shotcut | Cut scenes, add subtitles and voiceover |
| Demo config | `DEMO=1`: fixed seed, hold 25 s with the announcement every 8 s, agent pickup on click, scripted agent mode | Hold fits the video. A corner label says "hold shortened for demo". |
| Voices | IVR prompts and agent lines recorded by teammates | Free, and it sounds like a real Indian IVR |

**Scene script** (target 3:00; for a 2:00 limit, cut scenes 2 and 8 down to on-screen captions)

| # | Time | On screen / action | Viewer hears | Proves |
|---|---|---|---|---|
| 1 | 0:00–0:15 | Title card, one line on the problem | Voiceover: a true personal hold-time story, or one sourced stat. Never an invented one. | Problem |
| 2 | 0:15–0:25 | Terminal: `git clone` → `docker compose up` with no `.env` (sped up) | — | Gate 1, ₹0 |
| 3 | 0:25–0:45 | Tap mic, say "Mujhe airline se refund ka status pata karna hai"; transcript appears; confirm card shows source + verified date; tap Call | Your voice | Voice-first, verified numbers |
| 4 | 0:45–1:15 | NAVIGATING chip; breadcrumb fills (Language → 1, Refunds → 3); captions scroll | Team-recorded Hindi IVR prompts + DTMF tones | Real navigation, wait-for-pause |
| 5 | 1:15–1:40 | HOLD chip, wait timer, "Announcement ×3, skipped", STT meter flat; you put the laptop aside and pick up a cup of chai | Hold melody + "Sabhi executives abhi vyast hain…" | Hold handling, cost saving |
| 6 | 1:40–2:05 | Card scenario reaches its OTP prompt → AUTH_WALL chip, chime, Windows notification, masked keypad; you type 6 digits; log shows "user input (redacted)" | "Apne registered mobile par bheja gaya OTP darj karein" + chime | Credential hard stop |
| 7 | 2:05–2:35 | Agent tab rings → Pick up → greeting → user tab flips to HANDOFF; disclosure line; "You're live" banner; you speak; agent answers via Next line | Greeting, disclosure line, short exchange | Human detection, honest handoff |
| 8 | 2:35–3:00 | Architecture diagram, mode badge, "Real vs simulated" list | Voiceover | Honesty, production path |

**Recording rules**

- Record each scene as its own OBS clip. A fluffed line then costs one scene, not the whole video.
- Record the voiceover afterwards in a quiet room and lay it over in Shotcut. Don't narrate live while speaking the intake.
- Burn in English subtitles for every Hindi line; not every judge speaks Hindi.
- Record a backup of scene 3 with typed intake, in case Web Speech fails on the day.
- Before recording: turn off Windows Focus Assist / Do Not Disturb (or the notification won't show), grant Chrome notification permission, close other tabs, check mic levels.
- Upload to YouTube as **Unlisted**. Check the length against the limit, then open the link in an incognito window.

**Real vs simulated** (say this in the video and the README)

- Real: state machine, hold/music detection on the audio, repeat filter, DTMF tone generation and decoding, auth hard stop and DTMF guard, handoff audio bridge, intent parsing.
- Simulated: the phone network and the company (the sandbox), the IVR transcripts (sandbox captions), the human agent (scripted lines).

**Round 3 live demo (13 Dec, in person)**

- Same two-window setup on one laptop. Keep the recorded video ready to play if the live run fails.
- Venue Wi-Fi: Web Speech needs internet, so use a phone hotspot, or typed intake.
- Noise: use a headset mic for intake, and push-to-talk during handoff.
- Room audio: send call audio to the speaker/HDMI only after intake, and mute the mic until handoff, to avoid feedback.
- Agent tab on a second laptop: plain HTTP on a LAN IP blocks the mic (P1). On the second machine, add the first laptop's URL to `chrome://flags/#unsafely-treat-insecure-origin-as-secure`, or serve local HTTPS with mkcert. Both are free.
- No real phone calls (zero-cost rule). If judges ask, the answer is §9a: Plivo through a KYC'd entity, at the §8d cost.

---

## 11. Deck mapping (four pillars)

| Pillar (use as slide title) | Content | Where the facts come from | Still missing |
|---|---|---|---|
| Problem & solution | Hold time and IVR pain; Hindi-first users; fake-helpline fraud; the agent + guardrails | §2, §5, §7 | One or two sourced stats (hold times, fraud cases). Do not invent numbers. |
| Addressable market | Bottom-up: Indian households that call a helpline × calls per year × willingness to pay, plus a B2B2C line (banks/airlines that want fewer abandoned calls) | Needs its own research | Every input needs a cited source; show the formula as text |
| Third-party dependencies (voice providers, models, APIs) with cost & availability risks Two halves: (a) the Round 2 build runs on ₹0 (§8.0 table); (b) the production path (Plivo, cloud STT, LLM) with cost per call, availability risk and fallback per dependency, plus the India telephony constraints | §8, §9a | — |
| Go-to-market | Wedge: one high-pain category first (airline refunds or PF), Hindi-first, family use ("call for my parents"), partnerships with consumer-rights and digital-literacy groups; pricing hypothesis | Team decision | Pricing and channel choice |

Cost-per-call slide: show one call with and without the hold-pause filter, as a text table. The worked example is in §8 once rates are verified.

---

## 12. Build order

**Scope for 30 Nov.** Above the cut line is the smallest submission that passes all four gates and still shows the idea working.

- **Must:** keyless compose boot (gate 1) · tree 1 (airline refund) end to end in caption mode · typed + Chrome voice intake · confirm card · tracker · Listen in · HOLD detection · credit-card OTP node → AUTH_WALL with the DTMF guard · `/agent` scripted pickup → disclosure line → handoff · mode badge · README with "real vs simulated" · deck · video
- **Should:** repeat-announcement filter + cost meter · tree 2 (PF transfer) + loop detector
- ----- cut line -----
- **Could:** chaos knobs · redial cache · CI job · offline STT profile · real-provider stubs

If time runs short, put the OTP node inside tree 1 rather than building tree 3.

**Two-day plan.** Hours are focused work. Freeze features 6 hours before the cut-off; everything after that is video, deck and checks.

*Today, Sun 29 Nov*

1. **Skeleton (2 h):** compose, nginx, three services with `/healthz`, `.gitignore` with `.env`. Push, then clone fresh and run `docker compose up --build`. Gate 1 passes on an empty app before any feature work.
2. **Sandbox (3 h):** tree 1 YAML, audio streaming in the stream-event shape, captions, Goertzel decoder, hold loop, agent pickup.
3. **api (3 h):** `MockIVRProvider`, state machine, DTMF guard (API-10), auth detector (API-9), hold detector (API-6), event WebSocket.
4. **web (2 h):** typed intake, confirm card, tracker, Listen in.
5. **Recordings (1 h, evening):** IVR prompts, OTP prompt, hold announcement, agent lines, disclosure line, in teammates' voices; `ffmpeg -ar 8000 -ac 1`.

*Tomorrow, Mon 30 Nov (count back from the cut-off)*

6. **Features (3 h):** handoff bridge + scripted `/agent` tab, Chrome voice intake, OTP node, repeat filter + cost meter.
7. **Cold-clone check (1 h):** fresh clone on a second machine or after `docker system prune -a --volumes`; fix anything that breaks; README.
8. **Video (2 h):** record scene by scene (§10b), edit in Shotcut, upload Unlisted.
9. **Deck (2 h):** Google Slides → PDF, then the `pdftotext` check (§1).
10. **Submit (1 h):** `gitleaks detect`, make the repo public, run the §1 checklist, submit from Draft.

**Split for a team of three:** A owns sandbox, audio and recordings. B owns api and detectors. C owns web, then the video and deck from tomorrow afternoon. Solo: follow the order as written and stop at the cut line.

---

## 13. Open questions

Known so far: Round 2 builds due 30 Nov 2026 per the team (the [event page](https://hackos.scaler.com/wispr/) says 29 Nov); shortlist 2 Dec; Round 3 in person on 13 Dec ([press release](https://www.tribuneindia.com/news/business/scaler-and-wispr-flow-launch-india-runs-on-voice-a-nationwide-hackathon-to-build-voice-first-solutions-for-bharat-2-2) says a 24-hour finale in Bengaluru). Teams of 1–3. Five tracks, including civic services and everyday access; any of the 22 scheduled languages. The page promotes building with Wispr Flow but does not say it is required or scored.

Still open:

- Exact Round 2 cut-off time, the Round 2 problem statement and judging criteria, and the video length limit. These are on the participant dashboard or Discord, not the public page.
- Does this idea answer the Round 2 problem statement?
- Does the judging environment have internet access? Without it, voice intake falls back to the text box; nothing else needs the network.
- Round 3 is a 24-hour in-person build. If judges there expect live calls to real helplines, that conflicts with the zero-cost rule (§9a); decide before 13 Dec.
- Brand names in the sandbox: real names ("IndiGo-style") with a "simulated, not affiliated" label, or generic names? Recommendation: generic names in the sandbox and video, real organizations only in the directory, with official sources.
- Team roles: who owns sandbox, api, web, deck (split suggested in §12).
- Whose voices record the IVR prompts and the agent lines (needed by this evening, §12 step 5).

---

## 14. Sources

Pages opened during the 2026-11-29 research pass. Prices change, so re-check them the week the deck is exported.

**Event**
- [India Runs on Voice, event page](https://hackos.scaler.com/wispr/) · [Tribune press release](https://www.tribuneindia.com/news/business/scaler-and-wispr-flow-launch-india-runs-on-voice-a-nationwide-hackathon-to-build-voice-first-solutions-for-bharat-2-2) · [Wispr Flow API quickstart](https://api-docs.wisprflow.ai/quickstart)

**Speech, models, audio**
- Sarvam: [pricing](https://docs.sarvam.ai/api-reference-docs/getting-started/pricing) · [Saaras](https://docs.sarvam.ai/api-reference-docs/getting-started/models/saaras) · [Bulbul](https://docs.sarvam.ai/api-reference-docs/getting-started/models/bulbul) · [rate limits](https://docs.sarvam.ai/api-reference-docs/ratelimits.md)
- Deepgram: [languages](https://developers.deepgram.com/docs/models-languages-overview) · [pricing](https://deepgram.com/pricing)
- [Google STT pricing](https://cloud.google.com/speech-to-text/pricing) · [AssemblyAI pricing](https://www.assemblyai.com/pricing)
- [Whisper paper (Hindi WER, Tables 11/13)](https://ar5iv.labs.arxiv.org/html/2212.04356) · [faster-whisper](https://github.com/SYSTRAN/faster-whisper) · [IndicWhisper / Vistaar](https://github.com/AI4Bharat/vistaar)
- [Piper Hindi voice model cards](https://huggingface.co/rhasspy/piper-voices/tree/main/hi/hi_IN)
- Web Speech: [MDN SpeechRecognition](https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition) · [caniuse data](https://raw.githubusercontent.com/Fyrd/caniuse/main/features-json/speech-recognition.json)
- [Silero VAD](https://github.com/snakers4/silero-vad) · [YAMNet](https://github.com/tensorflow/models/tree/master/research/audioset/yamnet) · [inaSpeechSegmenter](https://github.com/ina-foss/inaSpeechSegmenter)
- [OpenGameArt CC0 "Bossa Nova"](https://opengameart.org/content/bossa-nova) · [OpenGameArt "Two Left Socks"](https://opengameart.org/content/two-left-socks)
- Claude model prices: Anthropic's Claude API model table, cached 2026-11-03. Confirm on Anthropic's pricing page before the deck goes out.

**Telephony and regulation**
- Twilio: [India voice guidelines](https://www.twilio.com/en-us/guidelines/in/voice) · [India pricing](https://www.twilio.com/en-us/voice/pricing/in) · [Media Streams](https://www.twilio.com/docs/voice/media-streams) · [WebSocket messages](https://www.twilio.com/docs/voice/media-streams/websocket-messages) · [`<Stream>`](https://www.twilio.com/docs/voice/twiml/stream) · [India toll-free reachability](https://support.twilio.com/hc/en-us/articles/40728263317915) · [trial limits](https://www.twilio.com/docs/usage/tutorials/how-to-use-your-free-trial-account)
- Plivo: [India calling](https://plivo.com/docs/voice/concepts/india-calling) · [India number KYC](https://docs.plivo.com/docs/numbers/rent-india-numbers) · [India pricing](https://www.plivo.com/voice/pricing/in/) · [stream event protocol](https://www.plivo.com/docs/voice-agents/audio-streaming/concepts/stream-event-protocol)
- Exotel: [KYC](https://developer.exotel.com/docs/getting-started/kyc-verification) · [pricing](https://exotel.com/pricing/business-phone-system/) · [Voicebot applet](https://developer.exotel.com/docs/agentstream/stream-voicebot-applet)
- [HDFC Bank customer care (1800 "only for India")](https://www.hdfc.bank.in/tamil/contact-us/customer-care)
- TRAI: [2017 internet telephony recommendation](https://www.trai.gov.in/sites/default/files/2024-09/Recommendations_24_10_2017_0.pdf) · [TCCCPR 2018](https://www.trai.gov.in/sites/default/files/2025-01/RegulationUcc19072018.pdf) · [2025 amendment](https://trai.gov.in/sites/default/files/2025-02/Regulation_12022025.pdf) · [Nov 2026 amendment](https://www.trai.gov.in/sites/default/files/2026-11/Regulation_TCCCPR_04112026.pdf)
- [DPDP Act 2023](https://www.trai.gov.in/sites/default/files/2024-09/DPDT_11082024.pdf) · [DPDP Rules 2025 (mirror)](https://dpdpa.com/DPDP_Rules_2025_English_only.pdf) · [LiveLaw on Vibhor Garg v. Neha](https://www.livelaw.in/amp/top-stories/secretly-recorded-telephonic-conversation-of-spouse-admissible-in-matrimonial-cases-supreme-court-297390)
