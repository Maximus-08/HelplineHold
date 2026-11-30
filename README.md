# Helpline Hold Agent

Say what you need in Hindi or Hinglish ("Mujhe airline se refund ka status pata karna hai").
The agent dials the helpline, clears the IVR menus, waits on hold, and calls you in when a
human answers. It **never** types an OTP or PIN: at any credential prompt it stops cold and
hands the keypad to you.

Built for the Wispr x Scaler "India Runs on Voice" hackathon, Round 2.

## Run it (no keys, no phone line, ₹0)

```bash
git clone https://github.com/Maximus-08/HelplineHold.git && cd HelplineHold
docker compose up --build
```

Open **http://localhost:8080** in Chrome, and **http://localhost:8080/agent** in a second
window: that tab plays the human support agent at the far end of the call.

Requirements: Docker with Compose v2. Only host port 8080 is used (`WEB_PORT=9090 docker compose up`
to change it). First build takes a few minutes; after that it boots in seconds.

Try the three example requests on the start screen:

| Request | Simulated helpline | What it shows |
|---|---|---|
| "Mujhe airline se refund ka status pata karna hai" | SkyWay Airlines | IVR navigation, hold with repeated announcements skipped, human detected, honest handoff |
| "Mera PF transfer atka hua hai" | Provident Fund helpline | A menu that loops forever: fallback on the 2nd visit, hands control to you on the 3rd |
| "Credit card par galat charge laga hai, shikayat karni hai" | Apex Bank credit card | OTP prompt: automation freezes, you type the OTP on a masked keypad, then handoff |

If the `/agent` tab isn't open, the simulated agent picks up by itself after the hold
(about 95 s for the whole airline call). With the tab open, the call rings there once it
reaches hold and waits for you to press **Pick up**.

| Navigating the IVR | OTP: automation stops | Human detected, handoff |
|---|---|---|
| ![Navigating](docs/screenshots/navigating.png) | ![Auth wall](docs/screenshots/auth-wall.png) | ![Handoff](docs/screenshots/handoff.png) |

Screenshots from the real stack (not mock mode). The handoff screen shows two repeated hold
announcements skipped without transcription and the greeting recognised as a person (score 0.80).

## Real vs simulated

**Real (runs in this build):** the call state machine; speech, silence and hold-music
detection on the call audio (Silero VAD + energy + spectral flatness); the repeat-announcement
filter (audio fingerprints); DTMF tone generation and decoding (Goertzel); the auth hard stop
and the DTMF guard; human detection and the disclosure line; the handoff audio bridge;
offline intent parsing (Hindi, Hinglish, English).

**Simulated:** the phone network and the companies (the `ivr-sandbox` service plays three
IVR trees); the IVR transcripts (the sandbox sends a caption with each prompt, standing in for
speech-to-text, and the top bar says "Sandbox captions"); the human agent
(scripted, recorded lines). All three companies are fictional; not affiliated with anyone.

Why simulated: real calls to Indian helplines need a domestic telephony account, which
needs a registered Indian business (KYC). The production path is in the deck.

## Safety rules, enforced in code

1. **Never handles credentials.** OTP/PIN/CVV/Aadhaar prompts are caught by a deterministic
   lexicon. A DTMF guard *below* all decision logic lets automation send at most 2 keys per
   prompt, only keys the prompt offered, only while navigating or on hold. A 6-digit automated
   send is impossible (unit-tested).
2. **Never impersonates you.** When a human answers, the agent plays one fixed line saying it
   is an automated assistant connecting a customer, then bridges you in.
3. **Dials only verified numbers.** The api accepts directory ids, never a raw number (422).
4. **You stay in control.** Take over and Hang up are one tap in every state. One call at a time.
5. **Minimum data.** No audio is written to disk. Transcripts live in memory for the session.
   Digits you type are never logged, stored, or echoed.

## How it works

```
Browser (Chrome)                     docker compose network
  /        user app  ── WS ──► web (nginx :8080) ──► api (FastAPI)
  /agent   agent tab ── WS ──►       │                 │  intent, state machine, detectors,
                                     │                 │  DTMF guard, TelephonyProvider
                                     └───────────────► ivr-sandbox (FastAPI)
                                                        3 IVR trees, hold loop, DTMF decode,
                                                        agent pickup
```

The api talks to the sandbox in the same wire format real carrier media streams use
(JSON `start`/`media`/`stop`, 8 kHz μ-law, 20 ms frames), behind a `TelephonyProvider`
interface. Swapping in a real provider changes the transport, not the pipeline.

Call states: `DIALING → NAVIGATING → HOLD → AUTH_WALL → HANDOFF`, plus `TAKEOVER`, `ENDED`, `FAILED`.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `WEB_PORT` | `8080` | Host port |
| `DEMO` | `1` | Short hold (40 s), the "all executives are busy" announcement every 6 s of music |
| `SIM_SPEED` | `1` | Time compression for tests (CI uses 4) |
| `TELEPHONY_PROVIDER` | `mock` | Only `mock` runs in this build |

## Tests

```bash
docker compose up -d --build --wait
python3 api/scripts/scenario.py --base http://localhost:8080 --scenario all
```

CI (`.github/workflows/ci.yml`) runs exactly this on every push from a fresh checkout with no `.env`,
then greps every container log for the OTP the test typed (it must appear zero times).

Unit tests: `cd api && pytest` (406 tests: guard, lexicons, intent, chooser, detectors on the
sandbox's real audio, state machine, REST/WS) and `cd sandbox && pytest` (87 tests: trees, DTMF
decoding, call protocol, agent tab, OTP redaction).

The web app has a replay mode that needs no backend: `/?mock=airline`, `/?mock=card`, `/?mock=pf`.

## Troubleshooting

- **Microphone doesn't work:** browsers allow the mic only on `localhost` or HTTPS. Use
  `http://localhost:8080`, not a LAN IP. On a remote VM, use an HTTPS tunnel.
- **Voice input:** the Web Speech API works reliably only in Chrome and may need internet.
  The text box always works.
- **Windows + WSL2:** if `localhost:8080` doesn't load from Windows, check WSL localhost forwarding.
- **Echo or false detections with two tabs:** use headphones.

## Licences

Code: MIT. Silero VAD model: MIT. IVR prompts, agent lines and the disclosure line are
pre-rendered with the Kokoro-82M neural TTS (weights and voices Apache-2.0; run on CPU in Docker
by `sandbox/tools/gen_audio.py`, the 10.8 s main menu renders in about 3.8 s) and committed as
WAVs, so no TTS runs during a call. Kokoro's Hindi phonemizer uses espeak-ng (GPL-3.0), only as
a build tool. Prompts are replaceable with recordings, see `sandbox/README.md`. Hold music is
synthesized in code.
