<!--
Helpline Hold Agent: presentation deck (sparse main slides + appendix handout).
Rules this deck follows: deck/PRESENTATION_NOTES.md. What to say: SPEAKER_NOTES.md.
Facts come only from SPEC.md, README.md, deck/deck.md, deck/SOURCES.md, docs/CONTRACTS.md.
Never add a number without a source. Unknowns stay as [needs source: ...].
Build: uv run --with playwright==1.58.0 --with markdown python deck/talk/build.py --png
Check: uv run --with pypdf python deck/talk/check.py
-->

<!-- class: title -->
<p class="eyebrow">India Runs on Voice · Scaler x Wispr Flow · Round 2</p>

# Helpline Hold Agent

<p class="lead">Say it in Hindi. Skip the hold. Talk to a human.</p>

<p class="promise">How it holds for you, and never touches your OTP.</p>

<p class="team">[Team name] · [Members]</p>

---

<p class="eyebrow">Problem &amp; solution</p>

# Reaching a human means sitting on hold, for hours

<div class="body">
<p class="big">15 billion+</p>
<p class="big-label">hours Indians spent on hold to customer service in 2023[S1]</p>
<p class="src">Survey of 4,500 Indian adults (ServiceNow with Lonergan Research), reported 31 Jul 2024.</p>
</div>

---

<p class="eyebrow">Problem &amp; solution</p>

# Searching for a helpline number can connect you to a scammer

<div class="body">
<p class="big">31,179</p>
<p class="big-label">fake customer-care numbers found in 2022[S3]</p>
<p class="quote">RBI: “Contact numbers on internet search engines may be fraudulent.”[S2]</p>
</div>

---

<p class="eyebrow">Problem &amp; solution</p>

# The menus are built for English readers; most users are not

<div class="body">
<p class="big">57 %</p>
<p class="big-label">of Indian internet users prefer content in Indian languages[S6]</p>
<p class="src">IAMAI-Kantar via Business Today, 16 Jan 2025. Some coverage reports this share for urban users only.</p>
</div>

---

<p class="eyebrow">Problem &amp; solution · the product in one sentence</p>

# Say it once in Hindi; the agent calls you in when a human answers

<div class="body">
<svg viewBox="0 0 1136 330" role="img" aria-label="Three steps: you speak, the agent waits, a human answers">
  <defs><marker id="ah1" markerUnits="userSpaceOnUse" markerWidth="22" markerHeight="22" refX="20" refY="11" orient="auto"><path d="M0,0 L22,11 L0,22 z" fill="#475569"/></marker></defs>
  <rect x="0" y="10" width="330" height="300" rx="20" fill="#eef2ff" stroke="#4338ca" stroke-width="3"/>
  <text x="26" y="62" font-size="34" font-weight="800">1 · You say</text>
  <text x="26" y="122" font-size="30" font-style="italic">“Mujhe airline se</text>
  <text x="26" y="162" font-size="30" font-style="italic">refund ka status</text>
  <text x="26" y="202" font-size="30" font-style="italic">pata karna hai”</text>
  <line x1="338" y1="160" x2="396" y2="160" stroke="#475569" stroke-width="5" marker-end="url(#ah1)"/>
  <rect x="403" y="10" width="330" height="300" rx="20" fill="#dbeafe" stroke="#1d4ed8" stroke-width="3"/>
  <text x="429" y="62" font-size="34" font-weight="800">2 · Agent</text>
  <text x="429" y="122" font-size="30">dials a verified</text>
  <text x="429" y="162" font-size="30">number, clears</text>
  <text x="429" y="202" font-size="30">menus, waits</text>
  <text x="429" y="242" font-size="30">on hold</text>
  <line x1="741" y1="160" x2="799" y2="160" stroke="#475569" stroke-width="5" marker-end="url(#ah1)"/>
  <rect x="806" y="10" width="330" height="300" rx="20" fill="#dcfce7" stroke="#15803d" stroke-width="3"/>
  <text x="832" y="62" font-size="34" font-weight="800">3 · Human</text>
  <text x="832" y="122" font-size="30">picks up; you</text>
  <text x="832" y="162" font-size="30">are bridged in</text>
  <text x="832" y="202" font-size="30">live</text>
</svg>
</div>

---

<p class="eyebrow">How a call flows</p>

# The agent drives the call until a person, or a password, appears

<div class="body">
<svg viewBox="0 0 1136 360" role="img" aria-label="Call states NAVIGATING, HOLD, AUTH_WALL, HANDOFF">
  <defs><marker id="ah2" markerUnits="userSpaceOnUse" markerWidth="22" markerHeight="22" refX="20" refY="11" orient="auto"><path d="M0,0 L22,11 L0,22 z" fill="#475569"/></marker></defs>
  <rect x="0" y="0" width="254" height="96" rx="16" fill="#dbeafe" stroke="#1d4ed8" stroke-width="4"/>
  <text x="127" y="60" font-size="30" font-weight="800" text-anchor="middle" style="fill:#1d4ed8">NAVIGATING</text>
  <line x1="258" y1="48" x2="290" y2="48" stroke="#475569" stroke-width="5" marker-end="url(#ah2)"/>
  <rect x="294" y="0" width="254" height="96" rx="16" fill="#fef3c7" stroke="#d97706" stroke-width="4"/>
  <text x="421" y="60" font-size="30" font-weight="800" text-anchor="middle" style="fill:#92400e">HOLD</text>
  <line x1="552" y1="48" x2="584" y2="48" stroke="#475569" stroke-width="5" marker-end="url(#ah2)"/>
  <rect x="588" y="0" width="254" height="96" rx="16" fill="#fee2e2" stroke="#b91c1c" stroke-width="4"/>
  <text x="715" y="60" font-size="30" font-weight="800" text-anchor="middle" style="fill:#b91c1c">AUTH_WALL</text>
  <line x1="846" y1="48" x2="878" y2="48" stroke="#475569" stroke-width="5" marker-end="url(#ah2)"/>
  <rect x="882" y="0" width="254" height="96" rx="16" fill="#dcfce7" stroke="#15803d" stroke-width="4"/>
  <text x="1009" y="60" font-size="30" font-weight="800" text-anchor="middle" style="fill:#15803d">HANDOFF</text>
  <text x="127" y="150" font-size="30" text-anchor="middle">presses only</text>
  <text x="127" y="190" font-size="30" text-anchor="middle">offered keys</text>
  <text x="421" y="150" font-size="30" text-anchor="middle">skips repeat</text>
  <text x="421" y="190" font-size="30" text-anchor="middle">announcements</text>
  <text x="715" y="150" font-size="30" text-anchor="middle">freezes; you</text>
  <text x="715" y="190" font-size="30" text-anchor="middle">type the code</text>
  <text x="1009" y="150" font-size="30" text-anchor="middle">says who it is,</text>
  <text x="1009" y="190" font-size="30" text-anchor="middle">bridges you in</text>
  <rect x="0" y="262" width="1136" height="78" rx="16" fill="#f1f5f9" stroke="#cbd5e1" stroke-width="2"/>
  <text x="568" y="313" font-size="30" font-weight="600" text-anchor="middle">From any state: Take over or Hang up, one tap</text>
</svg>
</div>

---

<p class="eyebrow">Safety</p>

# Three rules the code will not let it break

<div class="body">
<div class="cards c3">
<div class="card" style="border-color:#b91c1c;background:#fee2e2"><h3>Never types your OTP</h3><p>OTP prompts freeze automation</p></div>
<div class="card accent"><h3>Never pretends to be you</h3><p>It says: “automated assistant”</p></div>
<div class="card" style="border-color:#15803d;background:#dcfce7"><h3>Dials only verified numbers</h3><p>Typed numbers are rejected</p></div>
</div>
</div>

---

<p class="eyebrow">Demo moment 1 · AUTH_WALL</p>

# At an OTP prompt, automation stops and only you can type

<div class="body">
<div class="shot-row">
<div class="shot" style="height:387px"><img src="../../docs/screenshots/auth-wall.png" alt="OTP needed screen: automation paused, masked keypad for the user" style="margin-top:-233px"></div>
<div class="shot-text">
<p>The keypad goes to you.</p>
<p class="strong">The OTP never appears in any log.</p>
<p>CI checks it on every push.</p>
</div>
</div>
</div>

---

<p class="eyebrow">Demo moment 2 · HANDOFF</p>

# When a person answers, it says what it is and steps aside

<div class="body">
<div class="shot-row">
<div class="shot" style="height:387px"><img src="../../docs/screenshots/handoff.png" alt="Person on the line screen with the call tape" style="margin-top:-40px"></div>
<div class="shot-text">
<p>Human detector score:</p>
<p class="strong" style="font-size:44px">0.80 → handoff</p>
<p>Then one disclosure line, and you are live.</p>
</div>
</div>
</div>

---

<p class="eyebrow">Architecture</p>

# Swap the simulator for a phone carrier and the pipeline stays the same

<div class="body">
<svg viewBox="0 0 1136 330" role="img" aria-label="Architecture: browser, web, api, ivr-sandbox, later a carrier">
  <defs><marker id="ah3" markerUnits="userSpaceOnUse" markerWidth="22" markerHeight="22" refX="20" refY="11" orient="auto"><path d="M0,0 L22,11 L0,22 z" fill="#475569"/></marker></defs>
  <rect x="0" y="20" width="230" height="290" rx="18" fill="#ffffff" stroke="#0f172a" stroke-width="3"/>
  <text x="115" y="68" font-size="30" font-weight="800" text-anchor="middle">Browser</text>
  <rect x="20" y="96" width="190" height="84" rx="12" fill="#f1f5f9" stroke="#cbd5e1" stroke-width="2"/>
  <text x="115" y="148" font-size="30" text-anchor="middle">You</text>
  <rect x="20" y="198" width="190" height="84" rx="12" fill="#f1f5f9" stroke="#cbd5e1" stroke-width="2"/>
  <text x="115" y="250" font-size="30" text-anchor="middle">Agent tab</text>
  <line x1="234" y1="165" x2="276" y2="165" stroke="#475569" stroke-width="5" marker-end="url(#ah3)"/>
  <rect x="282" y="110" width="170" height="110" rx="14" fill="#f1f5f9" stroke="#0f172a" stroke-width="2"/>
  <text x="367" y="156" font-size="30" font-weight="800" text-anchor="middle">web</text>
  <text x="367" y="196" font-size="28" text-anchor="middle">nginx</text>
  <line x1="456" y1="165" x2="498" y2="165" stroke="#475569" stroke-width="5" marker-end="url(#ah3)"/>
  <rect x="504" y="20" width="300" height="290" rx="18" fill="#eef2ff" stroke="#4338ca" stroke-width="4"/>
  <text x="654" y="72" font-size="32" font-weight="800" text-anchor="middle">api</text>
  <text x="654" y="132" font-size="30" text-anchor="middle">state machine</text>
  <text x="654" y="182" font-size="30" text-anchor="middle">audio detectors</text>
  <text x="654" y="232" font-size="30" text-anchor="middle">DTMF guard</text>
  <line x1="808" y1="100" x2="852" y2="100" stroke="#475569" stroke-width="5" marker-end="url(#ah3)"/>
  <rect x="858" y="20" width="278" height="150" rx="18" fill="#ffffff" stroke="#0f172a" stroke-width="3"/>
  <text x="997" y="70" font-size="30" font-weight="800" text-anchor="middle">ivr-sandbox</text>
  <text x="997" y="112" font-size="28" text-anchor="middle">simulated phone</text>
  <text x="997" y="148" font-size="28" text-anchor="middle">network, 3 IVRs</text>
  <line x1="808" y1="250" x2="852" y2="250" stroke="#94a3b8" stroke-width="4" stroke-dasharray="8 6"/>
  <rect x="858" y="190" width="278" height="120" rx="18" fill="#ffffff" stroke="#475569" stroke-width="3" stroke-dasharray="10 8"/>
  <text x="997" y="238" font-size="28" font-weight="700" text-anchor="middle">later: Plivo</text>
  <text x="997" y="278" font-size="28" text-anchor="middle">+ Sarvam STT</text>
</svg>
<p style="margin-top:20px">Same audio format as real carriers: 8 kHz μ-law, 20 ms frames.</p>
</div>

---

<p class="eyebrow">Cost per call</p>

# Not transcribing hold music cuts the estimated cost of a call by 47 %

<div class="body">
<svg viewBox="0 0 1136 300" role="img" aria-label="Cost per call: naive 31.32 rupees, with hold pause 16.50 rupees">
  <text x="0" y="62" font-size="30" font-weight="700">Transcribe all</text>
  <rect x="280" y="10" width="349" height="80" fill="#c7d2fe" stroke="#4338ca" stroke-width="2"/>
  <text x="454" y="62" font-size="28" text-anchor="middle">STT ₹17.64</text>
  <rect x="629" y="10" width="271" height="80" fill="#e2e8f0" stroke="#475569" stroke-width="2"/>
  <text x="764" y="62" font-size="28" text-anchor="middle">Carrier ₹13.68</text>
  <text x="916" y="64" font-size="38" font-weight="800">₹31.32</text>
  <text x="0" y="192" font-size="30" font-weight="700">Pause on hold</text>
  <rect x="280" y="140" width="56" height="80" fill="#c7d2fe" stroke="#4338ca" stroke-width="2"/>
  <rect x="336" y="140" width="271" height="80" fill="#e2e8f0" stroke="#475569" stroke-width="2"/>
  <text x="471" y="192" font-size="28" text-anchor="middle">Carrier ₹13.68</text>
  <text x="623" y="194" font-size="38" font-weight="800" style="fill:#15803d">₹16.50 (−47 %)</text>
  <text x="280" y="262" font-size="28">↑ STT ₹2.82</text>
</svg>
<p>Measured in one run of the real stack: <b>53 % fewer</b> seconds transcribed.</p>
<p class="src">Assumed 36-minute call (5 min menus, 30 min hold, 1 min pickup) on Plivo ₹0.38/min + Sarvam ₹0.49/min; arithmetic in the Appendix (SPEC §8d).[S15][S17]</p>
</div>

---

<p class="eyebrow">Addressable market</p>

# We size the market bottom-up; no rupee figure until the gaps are filled

<div class="body">
<div class="mkt diagram">
<div class="op"></div><div class="k">Internet users</div><div class="v">900 M+</div>
<div class="op">×</div><div class="k">Share who call a helpline yearly</div><div class="v">[needs source]</div>
<div class="op">×</div><div class="k">Helpline calls per caller</div><div class="v">[needs source]</div>
<div class="op">×</div><div class="k">Share of calls with a long hold</div><div class="v">[needs source]</div>
<div class="op">×</div><div class="k">Price per connected call</div><div class="v">to test</div>
</div>
<p class="src">900 million+ active internet users by 2025: IAMAI-Kantar.[S6] Formula, inputs and demand signals in the Appendix.</p>
</div>

---

<p class="eyebrow">Third-party dependencies (voice providers, models, APIs)</p>

# Round 2 costs ₹0; production adds paid voice, each with a fallback

<div class="body">
<p class="free">Today: browser speech, local simulator, no keys, ₹0</p>
<div class="deps diagram">
<div class="h"></div><div class="h">Production</div><div class="h"></div><div class="h">Fallback</div>
<div class="role">Phone calls</div><div class="prim">Plivo ₹0.38/min <span class="tag">needs KYC</span></div><div class="arr">→</div><div class="fb">Twilio</div>
<div class="role">Speech-to-text</div><div class="prim">Sarvam ₹0.49/min</div><div class="arr">→</div><div class="fb">Deepgram</div>
<div class="role">Odd menus</div><div class="prim">Claude Haiku 5.5</div><div class="arr">→</div><div class="fb">Rules engine</div>
</div>
<p class="src">KYC: Plivo needs an Indian registered business. Prices checked 29 Nov 2026, excl. GST.[S15][S17][S21] Full table in the Appendix.</p>
</div>

---

<p class="eyebrow">Go-to-market</p>

# Start with one painful queue, reached through families

<div class="body">
<div class="cards c3">
<div class="card"><h3>Wedge</h3><p>PF: about 2 million grievances a year[S10]</p></div>
<div class="card"><h3>Channel</h3><p>Adult children set it up for their parents</p></div>
<div class="card"><h3>Price</h3><p>Pay only when a human answers: about ₹50 (to test)</p></div>
</div>
<p class="src">Alternative wedge: airline refund complaints tripled to 4,386 in 2025.[S11] Price hypothesis = 3 × the ₹16.50 production cost per call. Details in the Appendix.</p>
</div>

---

<p class="eyebrow">Real vs simulated</p>

# The agent is real; only the phone network is simulated

<div class="body">
<div class="cards c2">
<div class="card real"><h3>Real code</h3><ul><li>Call state machine</li><li>Hold-music detection</li><li>Keypad tones</li><li>OTP hard stop</li><li>Handoff bridge</li></ul></div>
<div class="card sim"><h3>Simulated (labelled)</h3><ul><li>Phone network and companies</li><li>IVR transcripts (captions)</li><li>The human agent</li></ul></div>
</div>
</div>

---

<p class="eyebrow">Proof</p>

# It runs from a cold clone, for ₹0, and the tests show it

<div class="body">
<div class="cards c2">
<div class="card"><div class="num">3 / 3</div><p>end-to-end scenarios pass</p></div>
<div class="card"><div class="num">406 + 87</div><p>unit tests (api + sandbox)</p></div>
<div class="card"><div class="num">0</div><p>times the OTP shows up in any log</p></div>
<div class="card"><div class="num">₹0</div><p>to run: <code>docker compose up</code></p></div>
</div>
</div>

---

<p class="eyebrow">Roadmap to Round 3</p>

# Next two weeks: pick the wedge with real users, then get carrier-ready

<div class="body">
<div class="timeline diagram">
<div class="tl done"><div class="when">30 Nov</div><p>Round 2 build and video</p></div>
<div class="tl"><div class="when">2–6 Dec</div><p>20 user interviews; PF helpline flow</p></div>
<div class="tl"><div class="when">7–12 Dec</div><p>Carrier adapters; local Hindi STT</p></div>
<div class="tl"><div class="when">13 Dec</div><p>Finale: the same live demo</p></div>
</div>
</div>

---

<p class="eyebrow">Helpline Hold Agent</p>

# Contributions

<div class="body">
<ul class="contrib">
<li data-n="1">Waits on hold for you, in Hindi</li>
<li data-n="2">Hard stop at every OTP, in code</li>
<li data-n="3">−47 % estimated cost per call</li>
<li data-n="4">Runs for ₹0: <code>docker compose up</code></li>
</ul>
</div>

---

<!-- class: appx -->
<p class="eyebrow">Appendix A1 · reference handout</p>

# Problem & solution: the evidence

<div class="cols" markdown="1">
<div class="col" markdown="1">

## Problem

- Reaching a human at a big company means menus, then hold. Indians spent **over 15 billion hours on hold** to customer service in 2023 (survey of 4,500 adults).[S1]
- **66 %** say they would consider switching company if an issue is not fixed within three working days.[S1]
- Searching for a helpline is itself a risk. RBI warns: "Contact numbers on internet search engines may be fraudulent."[S2] One threat-intel firm found **31,179** fake customer-care numbers in 2022, mostly targeting banking and finance.[S3] Kerala Police (Oct 2026) and Cyberabad Police have issued the same warning.[S4][S5]
- Menus are built for English readers. **57 %** of internet users prefer content in Indian languages.[S6] Rural India has **488 million** active internet users.[S6]
- Older and first-time smartphone users are a core segment: India had **138 million** people aged 60+ in 2021, projected **194 million** by 2031 (10.1 % to 13.1 % of the population).[S7]

## Who we serve

An Indian consumer who needs a human at a large company (airline refund, PF transfer, credit-card dispute), more comfortable in Hindi or Hinglish than in English menus, and unable to sit on hold at work.

</div>
<div class="col" markdown="1">

## Solution

An agent that makes the call for you, and steps out when a person answers.

1. You say: *"Mujhe airline se refund ka status pata karna hai."* (Chrome Web Speech, hi-IN; a text box is always there.)
2. It picks the helpline from a **verified directory** (official source URL + verified date) and asks you to confirm. Nothing dials without a tap.
3. It presses menu keys, waits on hold, ignores repeat announcements.
4. At any **OTP / PIN** prompt it freezes and alerts you. You type it. The agent never sees it.
5. When a human picks up, it says one fixed line, "this is an automated assistant connecting a customer", and bridges you in.

## What it does not do

- Does not resolve, negotiate, or argue the case.
- Does not speak for the user to a human.
- Does not dial numbers typed by the user or found on the web.

</div>
</div>

---

<!-- class: appx -->
<p class="eyebrow">Appendix A2 · reference handout</p>

# Call state machine: what the agent does on each event

States: INTAKE → CONFIRM → DIALING → NAVIGATING ⇄ HOLD → AUTH_WALL → HANDOFF, plus TAKEOVER, ENDED, FAILED.

| Event | What the agent does |
|---|---|
| Prompt ends (≥ 700 ms silence) | Presses at most one option that was actually offered in this prompt |
| Same menu heard twice / three times | Tries the "other queries / agent" option, then asks the user to take over |
| Music ≥ 5 s or a hold phrase ("sabhi executives vyast hain") | Enters HOLD, saves the menu path for a verified redial |
| Repeat announcement (audio fingerprint match) | Ignored: no STT, no LLM, no state change |
| OTP / PIN / CVV / Aadhaar phrase | AUTH_WALL: automation frozen, user alerted, user types |
| Human greeting detected (score ≥ 0.7) | Disclosure line, then bridge the user |
| User taps Take over / Hang up | Immediate, from every state |

## Measured in the real stack (README, docs/screenshots)

| Measurement | Result |
|---|---|
| End-to-end scenarios from a cold clone (airline hold + handoff, PF menu loop, credit-card OTP) | 3 / 3 pass; CI runs them on every push from a fresh checkout with no .env |
| Unit tests | 406 api tests (guard, lexicons, intent, chooser, detectors on the sandbox's real audio, state machine, REST/WS) + 87 sandbox tests (trees, DTMF decoding, call protocol, agent tab, OTP redaction) |
| OTP in logs | CI greps every container log for the OTP the test typed: it must appear zero times |
| Human detection, airline run | Greeting scored 0.80 (threshold 0.7): new audio (+0.3), greeting "namaste" (+0.3), after hold (+0.2) → HANDOFF |
| Repeat filter, same run | 2 repeated hold announcements skipped without transcription; 53 % fewer audio seconds transcribed |
| Prompt audio | IVR prompts are pre-rendered at build time with Kokoro-82M neural TTS: the 10.8 s main menu renders in 3.8 s on a laptop CPU, so a call has no TTS latency |

---

<!-- class: appx -->
<p class="eyebrow">Appendix A3 · reference handout</p>

# Safety guardrails: each commitment is a rule in code with a test

| Commitment | Rule in code | Proved by |
|---|---|---|
| 1 · Never handles credentials | Auth lexicon (OTP, PIN, TPIN, CVV, card number, Aadhaar, password, Hindi forms) triggers AUTH_WALL. A DTMF guard below all decision logic allows automation ≤ 2 keys per prompt, only offered options, only in NAVIGATING / HOLD. | OTP scenario: zero automated digits after the prompt. Unit test: a 6-digit automated send raises. 50-phrase fuzz set, 100 % recall target. |
| 2 · Never impersonates the user | Audio to a human can only be the pre-recorded disclosure clip. No generated speech to humans in v1. | Test asserts the only audio sent after human detection is the disclosure clip. |
| 3 · Dials only verified numbers | dial() accepts directory ids, never a raw number. Each entry carries an official source URL and verified-on date. | API test: a raw number returns 422. |
| 4 · User stays in control | Take over and Hang up in every state; one active call per user; no bulk dialing; 60 min cap. | End-to-end test: Take over from each state. |
| 5 · Minimum data | No audio written to disk; transcripts in memory for the session only; digits typed at AUTH_WALL are redacted in the logger itself and never sent to an LLM. | CI greps container logs after the OTP scenario for the digits used. |

Fail safe on doubt: low-confidence intent, an unknown menu or a loop makes the agent ask the user instead of guessing.

## Architecture

Browser (user tab `/`, simulated-agent tab `/agent`) → WebSocket → **web** (nginx + React, one exposed port 8080, proxies /api and /ws) → **api** (FastAPI: intent matcher, call state machine, hold / human / auth detectors, DTMF guard, TelephonyProvider) ↔ **ivr-sandbox** (3 Indian-style IVR trees, hold loop, DTMF decoding, agent pickup). The simulator speaks the carriers' wire format (8 kHz μ-law, 20 ms frames, start / media / dtmf / stop events), so a real provider swaps transport, not the pipeline. Keypresses are real DTMF tones; hold detection is real signal processing (Silero VAD + energy + spectral flatness + audio fingerprint).

---

<!-- class: appx -->
<p class="eyebrow">Appendix A4 · reference handout</p>

# Addressable market: formula and inputs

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

<!-- class: appx -->
<p class="eyebrow">Appendix A5 · reference handout</p>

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

<!-- class: appx -->
<p class="eyebrow">Appendix A6 · reference handout</p>

# Third-party dependencies (voice providers, models, APIs): the Round 2 build

What the Round 2 build runs on: ₹0, no keys, no card.

| Need | What we use | Cost / licence | Availability risk | Fallback |
|---|---|---|---|---|
| Boot | Docker + Compose v2; python:3.12-slim, node:22, nginx:alpine | Free | Docker Hub rate-limits anonymous pulls; legacy compose v1 mis-parses | Exactly 3 multi-arch base images; long-standing compose features only |
| Voice intake | Chrome Web Speech API (hi-IN) | Free | Reliable only in Chrome; may need internet; Firefox off, Safari needs Siri | Text box, always visible |
| Voice activity | Silero VAD (ONNX, ~2 MB, committed) | MIT | Low once vendored | Energy + spectral-flatness heuristic |
| IVR transcripts | Sandbox captions (stand-in for a perfect STT); optional local faster-whisper profile | Free / MIT | faster-whisper small: Hindi WER 38.4 on FLEURS; adds GBs | Caption mode is the default |
| IVR prompts | Pre-rendered with Kokoro-82M at build time (10.8 s main menu in 3.8 s on CPU) | Apache-2.0 weights; espeak-ng phonemizer GPL-3.0, build tool only | None at call time | Team recordings |
| Wispr Flow | Team's dictation tool while building [confirm]; not a runtime dependency | n/a | API access is by approval ("exclusive access") | Runtime STT stays as above |

---

<!-- class: appx -->
<p class="eyebrow">Appendix A7 · reference handout</p>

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

<!-- class: appx -->
<p class="eyebrow">Appendix A8 · reference handout</p>

# Third-party dependencies (voice providers, models, APIs): real-call blockers

| # | Blocker | Our decision |
|---|---|---|
| B1 | A student team can't open a domestic Indian voice account: Plivo and Exotel require an Indian registered business.[S17][S20] | Start KYC through a registered entity only if live calls matter for Round 3; otherwise the simulator stays the demo. |
| B2 | Indian 1800 toll-free numbers can't be reached from the international route.[S19] | On Twilio, dial only geographic +91 numbers; the directory stores number type. |
| B3 | Only licensed providers may connect internet telephony to the Indian PSTN.[S23] | Always use a licensed provider; never our own SIP or GSM gateway. |
| B4 | Twilio can't press keys without restarting the audio stream. | Accept a short gap per keypress on Twilio; Plivo has none. |
| B5 | Robocall rules (TCCCPR) target commercial senders.[S23] Our reading: a consumer's own agent is outside them; no regulator has said so. | One call per user, no bulk dialing, legal advice before launch. |
| B6 | DPDP Act's household exemption doesn't cover us; consent must be specific; data erased after use.[S23] | Round 2 stores nothing. Launch: consent at intake, delete transcripts at session end. |
| B7 | Call-recording consent law is unsettled. | Don't record. The disclosure line keeps us honest with the human agent. |

---

<!-- class: appx -->
<p class="eyebrow">Appendix A9 · reference handout</p>

# Cost per call: the arithmetic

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

<p class="note">The hold pause saves STT and LLM spend, not carrier minutes. Carrier minutes are billed for the whole call and become the largest line once the filter is on. Next lever: use "press 2 for a callback" menus, so the agent hangs up and waits for the company to call back. Measured in one real (simulated-network) airline run: 2 repeated hold announcements skipped and 53 % fewer audio seconds transcribed than naive streaming.</p>

---

<!-- class: appx -->
<p class="eyebrow">Appendix A10 · reference handout</p>

# Go-to-market: wedge, channels, pricing and roadmap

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

## Pricing hypothesis (to test, not a fact)

- Charge only when a human is reached: pay per connected call.
- Price floor: 3× the production cost of ₹16.50, so about ₹50 per connected call.
- Family plan: one payer, several parents' phones. Price [needs source: willingness-to-pay interviews].
- B2B2C later: brands pay to receive pre-routed, pre-verified callers.

</div>
<div class="col" markdown="1">

## What we will measure

- Share of calls that reach a human
- Minutes of hold the user did not sit through
- Credential incidents: target zero, enforced in code

## Roadmap to Round 3 (13 Dec)

| When | What |
|---|---|
| 30 Nov | Round 2 submission: cold-clone boot, airline tree end to end, OTP hard stop, honest handoff, video, this deck |
| 2 Dec | Shortlist announced |
| 2 to 6 Dec | 20 user interviews (parents of team members first) to pick the wedge and test the price; second tree (PF transfer) with menu-loop detection |
| 7 to 12 Dec | Optional local Hindi STT profile (faster-whisper); speech-input IVR node; Plivo / Twilio adapters with recorded fixtures (no account needed); start KYC only if a registered entity can hold it |
| 13 Dec | Finale, in person: same two-window live demo, recorded video as backup |

Still zero-cost. Real helpline calls happen only after B1 (KYC) clears and the team decides to spend.

## Team

[Team name] · [Members]

</div>
</div>

---

<!-- class: sources -->
<p class="eyebrow">Appendix A11 · reference handout</p>

# Sources

All pages accessed 29 Nov 2026. Dependency prices as checked 2026-11-29 (engineering spec, section 8).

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
