<!--
Helpline Hold Agent: Round 2 pitch deck source.
Format: slides are separated by a line containing only three dashes.
Optional first line of a slide: an HTML comment "class: <name>" sets the slide layout.
Footnote markers like [S3] render as superscripts and point to the Sources slides.
Never add a number without a source. Unknowns stay as [needs source: ...].
Built by deck/build.py into deck/deck.pdf; checked by deck/check.py.
-->

<!-- class: title -->
# Helpline Hold Agent

<p class="kicker">India Runs on Voice · Scaler x Wispr Flow hackathon · Round 2 · 30 Nov 2026</p>

<p class="lead">Say it in Hindi. We sit through the IVR and the hold music. You come in only when a human answers.</p>

<div class="row">
<div class="pill">Hindi / Hinglish voice request</div>
<div class="pill">Dials only verified numbers</div>
<div class="pill">Stops cold at any OTP / PIN</div>
<div class="pill">Honest handoff to a human</div>
<div class="pill">Runs with docker compose up, ₹0</div>
</div>

<p class="meta">[Team name] · [Members]</p>

---

# Problem & solution

<div class="cols" markdown="1">
<div class="col" markdown="1">

## Problem

- Reaching a human at a big company means menus, then hold. Indians spent **over 15 billion hours on hold** to customer service in 2023 (survey of 4,500 adults).[S1]
- **66 %** say they would consider switching company if an issue is not fixed within three working days.[S1]
- Searching for a helpline is itself a risk. RBI warns: "Contact numbers on internet search engines may be fraudulent."[S2] One threat-intel firm found **31,179** fake customer-care numbers in 2022, mostly targeting banking and finance.[S3] Kerala Police (Oct 2026) and Cyberabad Police have issued the same warning.[S4][S5]
- Menus are built for English readers. **57 %** of internet users prefer content in Indian languages.[S6]

</div>
<div class="col" markdown="1">

## Solution

An agent that makes the call for you, and steps out when a person answers.

1. You say: *"Mujhe airline se refund ka status pata karna hai."*
2. It picks the helpline from a **verified directory** (official source URL + verified date) and asks you to confirm.
3. It presses menu keys, waits on hold, ignores repeat announcements.
4. At any **OTP / PIN** prompt it freezes and alerts you. You type it. The agent never sees it.
5. When a human picks up, it says one fixed line, "this is an automated assistant connecting a customer", and bridges you in.

It does not resolve the issue or speak for you. It gets you to the right human.

</div>
</div>

---

# Who we serve

<div class="cols" markdown="1">
<div class="col" markdown="1">

## User

An Indian consumer who needs a human at a large company: airline refund, PF transfer, credit-card dispute.

- More comfortable in Hindi or Hinglish than in English menus. Rural India has **488 million** active internet users.[S6]
- Can't sit on hold for long at work.
- Older and first-time smartphone users are a core segment, not an edge case. India had **138 million** people aged 60+ in 2021, projected **194 million** by 2031 (10.1 % to 13.1 % of the population).[S7]

</div>
<div class="col" markdown="1">

## Job to be done

> "Get me to a human at &lt;company&gt; about &lt;issue&gt;, without me sitting through the IVR and the hold queue. Call me in when someone actually answers."

## What it does not do

- Does not resolve, negotiate, or argue the case.
- Does not speak for the user to a human.
- Does not dial numbers typed by the user or found on the web.

</div>
</div>

---

# Demo flow: one call, end to end

<div class="steps">
<div class="step"><b>1 · Intake</b><span>User taps the mic and speaks Hindi (Chrome Web Speech, hi-IN). A text box is always there.</span></div>
<div class="step"><b>2 · Confirm</b><span>"Calling Airline refund (simulated) about refund status. Number from &lt;official site&gt;, verified 2026-11-29." Nothing dials without a tap.</span></div>
<div class="step"><b>3 · NAVIGATING</b><span>Hears each prompt, waits for the pause, presses 1, then 3. Breadcrumb shows every step.</span></div>
<div class="step"><b>4 · HOLD</b><span>Detects hold music from the audio. Repeat announcements are skipped: no speech-to-text spent on them.</span></div>
<div class="step"><b>5 · AUTH_WALL</b><span>"Enter the OTP sent to your registered mobile." Automation freezes; chime + notification; user types the digits.</span></div>
<div class="step"><b>6 · HANDOFF</b><span>Agent greeting detected. Fixed disclosure line plays; user is bridged live.</span></div>
</div>

Everything in this demo runs locally from `docker compose up`, with no API keys and no phone line. A local IVR simulator plays the phone network and the company; a second browser tab plays the human support agent.

---

# How it works

<div class="arch">
<div class="zone">
<div class="zone-title">Browser</div>
<div class="box">User tab /<br><small>voice + text intake, live tracker, Take over, masked keypad</small></div>
<div class="box">Simulated agent tab /agent<br><small>plays the human who picks up</small></div>
</div>
<div class="arrow">WebSocket →</div>
<div class="zone">
<div class="zone-title">docker compose network (one exposed port, 8080)</div>
<div class="box">web: nginx + React<br><small>serves app, proxies /api and /ws</small></div>
<div class="box strong">api: FastAPI<br><small>intent matcher, call state machine, hold / human / auth detectors, DTMF guard, TelephonyProvider</small></div>
<div class="box">ivr-sandbox<br><small>3 Indian-style IVR trees, hold loop, DTMF decoding, agent pickup</small></div>
</div>
<div class="arrow">later →</div>
<div class="zone dashed">
<div class="zone-title">Production path (not in Round 2)</div>
<div class="box">Plivo (India voice)</div>
<div class="box">Cloud STT: Sarvam / Deepgram</div>
<div class="box">LLM for unknown menus</div>
</div>
</div>

- The simulator speaks the carriers' wire format (8 kHz μ-law, 20 ms frames, start / media / dtmf / stop events), so a real provider swaps transport, not the pipeline.
- Keypresses are real DTMF tones, generated by the api and decoded in the sandbox. Hold detection is real signal processing (voice-activity detection + energy + audio fingerprint).

---

# Call state machine

<div class="states">
<div class="state">INTAKE → CONFIRM</div>
<div class="sarrow">→</div>
<div class="state">DIALING</div>
<div class="sarrow">→</div>
<div class="state key">NAVIGATING</div>
<div class="sarrow">⇄</div>
<div class="state key">HOLD</div>
<div class="sarrow">→</div>
<div class="state key stop">AUTH_WALL</div>
<div class="sarrow">→</div>
<div class="state key">HANDOFF</div>
</div>

| Event | What the agent does |
|---|---|
| Prompt ends (≥ 700 ms silence) | Presses at most one option that was actually offered in this prompt |
| Same menu heard twice / three times | Tries the "other queries / agent" option, then asks the user to take over |
| Music ≥ 5 s or a hold phrase ("sabhi executives vyast hain") | Enters HOLD, saves the menu path for a verified redial |
| Repeat announcement (audio fingerprint match) | Ignored: no STT, no LLM, no state change |
| OTP / PIN / CVV / Aadhaar phrase | AUTH_WALL: automation frozen, user alerted, user types |
| Human greeting detected (score ≥ 0.7) | Disclosure line, then bridge the user |
| User taps Take over / Hang up | Immediate, from every state |

---

# Safety guardrails

The five benefit commitments are product rules enforced in code, each with a test.

| Commitment | Rule in code | Proved by |
|---|---|---|
| 1 · Never handles credentials | Auth lexicon (OTP, PIN, TPIN, CVV, card number, Aadhaar, password, Hindi forms) triggers AUTH_WALL. A DTMF guard below all decision logic allows automation ≤ 2 keys per prompt, only offered options, only in NAVIGATING / HOLD. | OTP scenario: zero automated digits after the prompt. Unit test: a 6-digit automated send raises. 50-phrase fuzz set, 100 % recall target. |
| 2 · Never impersonates the user | Audio to a human can only be the pre-recorded disclosure clip. No generated speech to humans in v1. | Test asserts the only audio sent after human detection is the disclosure clip. |
| 3 · Dials only verified numbers | dial() accepts directory ids, never a raw number. Each entry carries an official source URL and verified-on date. | API test: a raw number returns 422. |
| 4 · User stays in control | Take over and Hang up in every state; one active call per user; no bulk dialing; 60 min cap. | End-to-end test: Take over from each state. |
| 5 · Minimum data | No audio written to disk; transcripts in memory for the session only; digits typed at AUTH_WALL are redacted in the logger itself and never sent to an LLM. | Grep container logs after the OTP scenario for the digits used. |

Fail safe on doubt: low-confidence intent, an unknown menu or a loop makes the agent ask the user instead of guessing.

---

# Addressable market

Bottom-up, written as a formula. Every input is either sourced or marked as a gap.

<div class="formula">Calls per year = Users × Share who phone a helpline in a year × Helpline calls per caller per year × Share of calls with a long IVR + hold</div>
<div class="formula">Revenue per year = Calls per year × Price per connected call</div>

| Input | Value | Source |
|---|---|---|
| Active internet users, India | on track to pass 900 million by 2025 | IAMAI-Kantar[S6] |
| Share preferring Indian-language content | 57 % | IAMAI-Kantar[S6] |
| Telephone subscriptions (Sep 2026), for reach | 1,367.93 million; 1,013.87 million broadband (excl. M2M) | TRAI[S8] |
| Share of users who phone a company helpline in a year | [needs source: survey of helpline call incidence in India] | gap |
| Helpline calls per caller per year | [needs source: contact frequency per person] | gap |
| Share of calls with long IVR + hold | [needs source: hold-time distribution for Indian helplines] | gap |
| Price per connected call | Hypothesis, see Go-to-market | team decision |

<p class="note">Upper bound of the language-first user base from sourced inputs only: 900 million × 57 % ≈ 513 million people. Caveat: press coverage reports the 57 % for users, and some outlets attribute it to urban users only.[S6] We do not quote a TAM in rupees until the three gaps are filled.</p>

---

# Addressable market: demand signals and cross-check

<div class="cols" markdown="1">
<div class="col" markdown="1">

## People already escalating past helplines

These are formal complaints, a floor on the pain, not the size of it.

| Channel | Volume | Source |
|---|---|---|
| National Consumer Helpline | 14,26,046 grievances, Jan to Oct 2025 | Rajya Sabha reply[S9] |
| EPFO (PF) | about 2 million grievances in FY 2024-25; 350 million+ member accounts | EPFO via Business Today[S10] |
| Airline refund complaints (airline-reported) | 4,386 in 2025, up from 1,315 in 2024 | MoS Civil Aviation[S11] |
| AirSewa portal (all airline issues) | 64,641 grievances, Jan to Jun 2026 | Lok Sabha reply[S12] |

</div>
<div class="col" markdown="1">

## Top-down cross-check

| Market | Size | Source |
|---|---|---|
| Call-centre services delivered from India (includes work for overseas clients) | USD 4,446 million (2025) | Ken Research[S13] |
| India contact-centre software | USD 2.2 billion (2026) | IMARC[S14] |

Companies already spend billions answering calls. We sit on the caller's side as a thin layer, so this is context, not our revenue.

## B2B2C line

Value to a brand of fewer abandoned, repeated calls: cost per handled call in an Indian contact centre is [needs source: per-call cost, India, with methodology].

</div>
</div>

---

# Third-party dependencies (voice providers, models, APIs)

## Part A · What the Round 2 build runs on: ₹0, no keys, no card

| Need | What we use | Cost / licence | Availability risk | Fallback |
|---|---|---|---|---|
| Boot | Docker + Compose v2; python:3.12-slim, node:22, nginx:alpine | Free | Docker Hub rate-limits anonymous pulls; legacy compose v1 mis-parses | Exactly 3 multi-arch base images; long-standing compose features only |
| Voice intake | Chrome Web Speech API (hi-IN) | Free | Reliable only in Chrome; may need internet; Firefox off, Safari needs Siri | Text box, always visible |
| Voice activity | Silero VAD (ONNX, ~2 MB, committed) | MIT | Low once vendored | Energy + spectral-flatness heuristic |
| IVR transcripts | Sandbox captions (stand-in for a perfect STT); optional local faster-whisper profile | Free / MIT | faster-whisper small: Hindi WER 38.4 on FLEURS; adds GBs | Caption mode is the default |
| Prompts, agent lines, disclosure | Recorded by the team | Own voices | None | espeak-ng Hindi at build time |
| Wispr Flow | Team's dictation tool while building [confirm]; not a runtime dependency | n/a | API access is by approval ("exclusive access") | Runtime STT stays as above |

---

# Third-party dependencies (voice providers, models, APIs): production path

Prices as checked on 2026-11-29, excluding GST.

| Dependency | Role | Cost | Availability / risk | Fallback |
|---|---|---|---|---|
| Plivo (India) | Domestic calls, audio stream, sendDTMF | ₹0.38/min in 30 s pulses; number ₹200/month[S17] | Needs an Indian registered business (GST / COI / Udyam) | Twilio |
| Twilio | International route into India | $0.0496/min mobile, $0.0699/min landline + $0.0044/min streaming[S18] | Can't reach Indian 1800 toll-free; no keypress on an open stream; trial calls verified numbers only | Simulator |
| Exotel | Not used | From ₹9,999 for 5 months[S20] | No documented DTMF send on its stream | Dropped |
| Sarvam Saaras v4 | Hindi / Hinglish STT, 8 kHz telephony | ₹0.49/min, per second[S15] | 20 concurrent streams; HTTP 402 when credit runs out | Deepgram |
| Deepgram Nova-3 | Alternative STT | $0.0048/min (promo, was $0.0077)[S16] | Promo price can end | Google STT ($0.016/min)[S22] |
| Claude Haiku 5.5 | Unknown-menu decisions (optional) | $0.10 / $0.50 per million tokens in/out[S21] | Needs internet; must fit a 1.5 s decision budget | Rules engine (default) |

---

# Cost per call

Assumed call: 5 min of menus, 30 min on hold (a 15 s announcement every 30 s), 1 min around pickup. Total 36 min. Round 2 itself spends ₹0.

| Line | Naive: stream everything to STT | With hold pause (music detection + repeat filter) |
|---|---|---|
| STT minutes billed | 36 | about 5.75 (menus 5 + first announcement 0.25 + pickup 0.5) |
| Sarvam STT at ₹0.49/min | ₹17.64 | ₹2.82 (−84 %) |
| Deepgram STT at $0.0048/min | $0.173 | $0.028 |
| LLM: 10 decisions × ~600 in / 50 out tokens, Haiku 5.5 | < $0.001 | < $0.001 |
| Carrier: Plivo domestic at ₹0.38/min | ₹13.68 | ₹13.68, unchanged |
| Carrier: Twilio to an Indian landline ($0.0699 + $0.0044) | $2.67 | $2.67, unchanged |
| **Total on Plivo + Sarvam** | **₹31.32** | **₹16.50 (−47 %)** |

<p class="note">The hold pause saves STT and LLM spend, not carrier minutes. Carrier minutes are billed for the whole call and become the largest line once the filter is on. Next lever: use "press 2 for a callback" menus, so the agent hangs up and waits for the company to call back.</p>

---

# Production path and real-call blockers

| # | Blocker | Our decision |
|---|---|---|
| B1 | A student team can't open a domestic Indian voice account: Plivo and Exotel require an Indian registered business.[S17][S20] | Start KYC through a registered entity (incubator or proprietorship) only if live calls matter for Round 3. Otherwise the simulator stays the demo. |
| B2 | Indian 1800 toll-free numbers can't be reached from the international route.[S19] | On Twilio, dial only geographic +91 numbers; the directory already stores number type. |
| B3 | Only licensed providers may connect internet telephony to the Indian PSTN.[S23] | Always use a licensed provider; never our own SIP or GSM gateway. |
| B4 | Twilio can't press keys without restarting the audio stream. | Accept a short gap per keypress on Twilio; Plivo has none. |
| B5 | Robocall rules (TCCCPR) target commercial senders.[S23] Our reading is that a consumer's own agent is outside them; no regulator has said so. | One call per user, no bulk dialing, legal advice before launch. |
| B6 | DPDP Act's household exemption doesn't cover us; consent must be specific; data erased after use.[S23] | Round 2 stores nothing. Launch: consent at intake, delete transcripts at session end. |
| B7 | Call-recording consent law is unsettled. | Don't record. The disclosure line keeps us honest with the human agent. |

---

# Real vs simulated

<div class="cols" markdown="1">
<div class="col" markdown="1">

## Real (running code you can read)

- Call state machine and every transition
- Hold / music detection on the audio stream
- Repeat-announcement filter and the cost meter
- DTMF tone generation and decoding
- OTP / PIN hard stop and the DTMF guard
- Handoff audio bridge and the disclosure line
- Intent matching (Devanagari, Roman Hindi, English)

</div>
<div class="col" markdown="1">

## Simulated (and labelled in the UI)

- The phone network and the company: a local IVR simulator
- IVR transcripts: sandbox captions, shown by a "Transcripts: sandbox captions" badge
- The human agent: scripted lines in a second browser tab
- Hold length shortened for the video

No real phone calls in Round 2: no paid services, no free trials, no keys. The mode badge shows which providers are mock or live.

</div>
</div>

---

# Go-to-market

<div class="cols" markdown="1">
<div class="col" markdown="1">

## Wedge: one high-pain category, Hindi first

- **PF / EPFO grievances**: the volume wedge, about 2 million grievances a year and 350 million+ member accounts.[S10]
- **Airline refunds**: the spike wedge. Airline-reported refund complaints more than tripled to 4,386 in 2025.[S11] Already built as our first simulator tree.
- Pick one after 20 user interviews in Hindi-belt cities (team decision, before Round 3).

## Channels

- **Family**: "call for my parents". 138 million people were 60+ in 2021.[S7] Adult children set it up, parents speak to it.
- **Consumer-rights groups** and the consumer-helpline ecosystem, where 14,26,046 grievances arrived in ten months of 2025.[S9]
- **Digital-literacy NGOs** training first-time smartphone users. [needs source: named partner organisations to approach]

</div>
<div class="col" markdown="1">

## Pricing hypothesis (to test, not a fact)

- Charge only when a human is reached: pay per connected call.
- Price floor: 3× the production cost of ₹16.50, so about ₹50 per connected call.
- Family plan: one payer, several parents' phones. Price [needs source: willingness-to-pay interviews].
- B2B2C later: brands pay to receive pre-routed, pre-verified callers.

## What we will measure

- Share of calls that reach a human
- Minutes of hold the user did not sit through
- Credential incidents: target zero, enforced in code

</div>
</div>

---

# Roadmap to Round 3 (13 Dec)

| When | What |
|---|---|
| 30 Nov | Round 2 submission: cold-clone boot, airline tree end to end, OTP hard stop, honest handoff, video, this deck |
| 2 Dec | Shortlist announced |
| 2 to 6 Dec | 20 user interviews (parents of team members first) to pick the wedge and test the price; second tree (PF transfer) with menu-loop detection |
| 7 to 12 Dec | Optional local Hindi STT profile (faster-whisper); speech-input IVR node; Plivo / Twilio adapters with recorded fixtures (no account needed); start KYC only if a registered entity can hold it |
| 13 Dec | Finale, in person: same two-window live demo, recorded video as backup |

Still zero-cost. Real helpline calls happen only after B1 (KYC) clears and the team decides to spend.

---

# Team

| Role | Name | Owns |
|---|---|---|
| Tech lead | [Members] | api, state machine, detectors, guardrails |
| Sandbox and audio | [Members] | IVR simulator, recordings, DTMF decoding |
| Web, video, deck | [Members] | user and agent tabs, demo video, this deck |

[Team name] · [confirm before export: team used Wispr Flow for dictation while building]

---

<!-- class: sources -->
# Sources (1 of 2)

All pages accessed 29 Nov 2026.

- [S1] ServiceNow customer-experience research with Lonergan Research, 4,500 Indians aged 18+, ISO 20252, weighted to MoSPI population estimates. Reported by The Hans India, 31 Jul 2024: 15 billion+ hours on hold in 2023; 66 % would consider switching. https://thehansindia.com/business/indians-lost-over-15-billion-hours-on-hold-to-customer-service-in-2023-resulting-in-55-billion-in-economic-loss-output-895934
- [S2] Reserve Bank of India, press release "Consumer Awareness - Cyber Threats and Frauds", 28 Jan 2022. https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=53185
- [S3] CloudSEK finding (IANS via OrissaPost): 31,179 fraudulent customer-care numbers in 2022; banking and finance most targeted. https://www.orissapost.com/fake-customer-care-numbers-of-top-brands-now-defrauding-indian-consumers/amp/
- [S4] Kerala Police advisory, Outlook India, 3 Oct 2026. https://www.outlookindia.com/national/don-t-trust-customer-care-numbers-from-web-searches-keralam-police
- [S5] Cyberabad Police advisory on fake customer-care numbers, The News Minute, 18 Jan 2020. https://www.thenewsminute.com/telangana/googling-customer-care-numbers-be-warned-scammers-says-hyd-police-advisory-116363
- [S6] IAMAI-Kantar "Internet in India" report, via Business Today, 16 Jan 2025: 900 million+ users by 2025; 488 million rural; 57 % prefer regional-language content. https://www.businesstoday.in/amp/technology/news/story/indias-internet-revolution-key-insights-from-kantar-and-iamai-report-461043-2025-01-16
- [S7] NSO (MoSPI) "Elderly in India 2021", via ThePrint, 6 Aug 2021: 138 million (2021) to 194 million (2031). https://theprint.in/india/indias-elderly-population-to-rise-41-over-next-decade-to-touch-194-mn-in-2031-govt-report/710476/
- [S8] TRAI Press Release No. 140/2026, 27 Oct 2026, subscription data for Sep 2026. https://trai.gov.in/sites/default/files/2026-10/PR_No140of2026.pdf
- [S9] Rajya Sabha written reply, MoS Consumer Affairs, via Free Press Journal, 3 Dec 2025. https://www.freepressjournal.in/tech/nch-website-receives-over-142-lakh-grievances-disposes-of-more-than-13-lakh-in-2025-govt
- [S10] EPFO grievance figures, Business Today, 11 Jul 2025. https://www.businesstoday.in/personal-finance/retirement-planning/story/epfo-plans-to-improve-grievance-redressal-says-no-complaint-should-remain-unattended-for-over-7-days-484254-2025-07-11
- [S11] MoS Civil Aviation reply in Rajya Sabha, via The Tribune, 20 Jul 2026: 1,508 / 961 / 1,315 / 4,386 refund complaints (2022 to 2025). https://www.tribuneindia.com/news/india/airline-refund-complaints-more-than-triple-to-4386-in-2025-govt-data/
- [S12] Civil Aviation Minister, Lok Sabha, via Free Press Journal, 17 Aug 2026. https://www.freepressjournal.in/mumbai/airsewa-portal-receives-over-64000-grievances-in-first-half-of-2026-resolves-998

---

<!-- class: sources -->
# Sources (2 of 2)

Dependency prices as checked 2026-11-29 (engineering spec, section 8); pages accessed 29 Nov 2026.

- [S13] Ken Research, India Call Center Market 2025-2032 (desk research + 284 respondents). https://www.kenresearch.com/industry-reports/india-call-center-market
- [S14] IMARC, India Contact Center Software Market. https://www.imarcgroup.com/india-contact-center-software-market
- [S15] Sarvam AI pricing (Saaras v4 STT ₹0.49/min; Bulbul TTS). https://docs.sarvam.ai/api-reference-docs/getting-started/pricing · rate limits: https://docs.sarvam.ai/api-reference-docs/ratelimits.md
- [S16] Deepgram pricing (Nova-3 streaming $0.0048/min). https://deepgram.com/pricing
- [S17] Plivo India pricing (₹0.38/min) https://www.plivo.com/voice/pricing/in/ · India calling and KYC https://plivo.com/docs/voice/concepts/india-calling · https://docs.plivo.com/docs/numbers/rent-india-numbers · stream sendDTMF https://www.plivo.com/docs/voice-agents/audio-streaming/concepts/stream-event-protocol
- [S18] Twilio India voice pricing https://www.twilio.com/en-us/voice/pricing/in · India guidelines https://www.twilio.com/en-us/guidelines/in/voice · Stream docs https://www.twilio.com/docs/voice/twiml/stream
- [S19] Twilio support: Indian toll-free numbers reachable only domestically. https://support.twilio.com/hc/en-us/articles/40728263317915
- [S20] Exotel KYC https://developer.exotel.com/docs/getting-started/kyc-verification · pricing https://exotel.com/pricing/business-phone-system/
- [S21] Anthropic Claude API model table, cached 2026-11-03: Haiku 5.5 $0.10 / $0.50 per million tokens (prompts up to 100K tokens), Sonnet 5.5 $2 / $10, Opus 5.5 $4 / $20. [needs source: confirm on Anthropic's public pricing page before export]
- [S22] Google Cloud Speech-to-Text pricing https://cloud.google.com/speech-to-text/pricing · AssemblyAI pricing https://www.assemblyai.com/pricing
- [S23] TRAI internet-telephony recommendation, Oct 2017 https://www.trai.gov.in/sites/default/files/2024-09/Recommendations_24_10_2017_0.pdf · TCCCPR 2018 https://www.trai.gov.in/sites/default/files/2025-01/RegulationUcc19072018.pdf · DPDP Act 2023 https://www.trai.gov.in/sites/default/files/2024-09/DPDT_11082024.pdf
- [S24] Wispr Flow API quickstart (access by approval). https://api-docs.wisprflow.ai/quickstart · Silero VAD https://github.com/snakers4/silero-vad · Whisper paper (Hindi WER) https://ar5iv.labs.arxiv.org/html/2212.04356
