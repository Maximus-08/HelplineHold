# Speaker notes: Helpline Hold Agent talk deck

Deck: `deck/talk/talk.pdf` (18 presented slides + Appendix A1-A11, which is a handout, never presented).
Rules behind these notes: `deck/PRESENTATION_NOTES.md`.

How to use this file:

- **Video (3 min).** Read the *Video* line for each slide, about 10 s per slide, ~430 words total.
  Don't read the slide text aloud; the slide shows the claim, you add the colour [W].
- **Live (~12 min).** Use the *Live* paragraph. About 40 s per slide, slower on 6, 8, 9 and 11.
  Pause after each section label ("verbal punctuation" [W]). Leave the Contributions slide up during Q&A.
- Numbers you say aloud must be the ones on the slide or in the Appendix. Don't improvise market sizes:
  the three market inputs are still `[needs source]`.
- Before recording, fill `[Team name]` and `[Members]` on slide 1 and resolve the `[confirm]` on Wispr Flow (A6).

---

## 1 · Helpline Hold Agent (title, empowerment promise)

**Video (10 s).** "If you've ever sat on hold to a helpline: in the next three minutes you'll see an agent that does the waiting for you, in Hindi, and never touches your OTP."

**Live.** Introduce the team by name here, not at the end [W]. Then the promise: "By the end of this you'll know how an agent can sit through an IVR and a hold queue for you, hand you over the moment a real person answers, and why it can never type your OTP." No joke at the start [W].

## 2 · Reaching a human means sitting on hold, for hours

**Video (10 s).** "Indians spent over fifteen billion hours on hold to customer service in 2023. That's a survey of 4,500 adults."

**Live.** Ask: "When did you last call your bank or an airline?" Let the number land. Optional extra from A1: 66 % would consider switching company if an issue isn't fixed in three working days.

## 3 · Searching for a helpline number can connect you to a scammer

**Video (10 s).** "And finding the number is itself a risk. One firm found 31,179 fake customer-care numbers in 2022. The RBI warns that numbers on search engines may be fraudulent."

**Live.** Kerala Police repeated this warning in October 2026, Cyberabad Police earlier (A1). This is why our agent only dials numbers from a verified directory.

## 4 · The menus are built for English readers; most users are not

**Video (8 s).** "And the menus assume English. 57 % of Indian internet users prefer Indian languages."

**Live.** Caveat honestly: some coverage reports the 57 % for urban users only. Mention older users: 138 million people aged 60+ in 2021 (A1).

## 5 · Say it once in Hindi; the agent calls you in when a human answers

**Video (12 s).** "So: you say what you need, in Hindi or Hinglish. The agent dials a verified number, clears the menus, waits on hold, and calls you in when a person picks up."

**Live.** This is the product in one sentence; say it slowly and read the Hinglish example aloud. Fence the idea [W]: "It doesn't argue your case or speak for you. It gets you to the right human."

## 6 · The agent drives the call until a person, or a password, appears

**Video (12 s).** "Four states. Navigating: it presses only keys the menu offered. Hold: it skips repeated announcements. Auth wall: at any OTP it freezes and you type. Handoff: it says what it is and bridges you in. You can take over at any moment."

**Live.** Walk left to right using the colours by name: "the blue box, the amber box, the red box, the green box" (no laser pointer [W]). Detail if asked (A2): a prompt ends after 700 ms of silence; hold is music for 5 s or a hold phrase; a human greeting needs a score of 0.7.

## 7 · Three rules the code will not let it break

**Video (10 s).** "Three rules, enforced in code with tests: it never types your OTP, never pretends to be you, and dials only verified numbers."

**Live.** "Three rules" is a seam; count them on your fingers. Mechanism (A3): a DTMF guard below all decision logic allows at most 2 keys per prompt, only offered options, so a 6-digit automated send is impossible and unit-tested; a raw phone number to the dial API returns 422.

## 8 · Demo moment 1: at an OTP prompt, automation stops and only you can type

**Video (12 s).** "Here's the credit-card call. The helpline asks for an OTP; the agent stops cold and hands you the keypad. The OTP never appears in any log, and CI checks that on every push."

**Live.** If demoing live, run the Apex Bank card scenario here. This is the "symbol" of the talk [W]: the red "OTP needed" screen (the AUTH_WALL state).

## 9 · Demo moment 2: when a person answers, it says what it is and steps aside

**Video (10 s).** "Airline call. After hold, a person says namaste. The human detector scores 0.80, above the 0.7 threshold, so it plays one line, 'an automated assistant connecting a customer', and you're live."

**Live.** Explain the score from the screen (A2): new audio +0.3, a greeting word +0.3, after hold +0.2. Two repeated hold announcements were skipped in this run.

## 10 · Swap the simulator for a phone carrier and the pipeline stays the same

**Video (10 s).** "Under the hood: a browser, a FastAPI service with the state machine and detectors, and a simulated phone network that speaks the same 8 kHz audio format real carriers use."

**Live.** The dashed box is the production path: Plivo plus Sarvam speech-to-text replace the sandbox; the pipeline does not change. Keypresses are real DTMF tones, decoded in the sandbox.

## 11 · Not transcribing hold music cuts the estimated cost of a call by 47 %

**Video (10 s).** "That matters for cost. A 36-minute call costs about 31 rupees if you transcribe everything; pausing on hold brings it to 16.50, 47 % less. In one real run we transcribed 53 % fewer seconds."

**Live.** This is the surprise [W]: the saving comes from *not* listening. Be clear that ₹31.32 vs ₹16.50 is a modelled 36-minute call on Plivo + Sarvam (A9); the 53 % is a measurement from a short demo call (0:43 of 1:31 transcribed). Carrier minutes don't shrink; the next lever is callback menus.

## 12 · Addressable market: we size the market bottom-up; no rupee figure until the gaps are filled

**Video (10 s).** "Market: we size it bottom-up. Internet users, times who calls helplines, times how often, times how many wait long. Three of those inputs aren't sourced yet, so we don't quote a rupee number."

**Live.** Turn honesty into credibility. Demand floor from A5: 14,26,046 consumer-helpline grievances in Jan-Oct 2025; about 2 million EPFO grievances a year; airline refund complaints tripled to 4,386 in 2025.

## 13 · Third-party dependencies: Round 2 costs ₹0; production adds paid voice, each with a fallback

**Video (10 s).** "Today everything runs free: browser speech, a local simulator, no keys. In production: Plivo for calls, Sarvam for speech-to-text, each with a fallback."

**Live.** The biggest risk is KYC: Plivo needs an Indian registered business (A8, B1). Claude Haiku 5.5 is optional, only for unknown menus; the rules engine is the default.

## 14 · Go-to-market: start with one painful queue, reached through families

**Video (10 s).** "Go-to-market: start with one painful queue, like PF grievances, reach users through their adult children, and charge only when a human answers."

**Live.** The ₹50 price is a hypothesis (3 × the ₹16.50 cost), to be tested in 20 interviews. Alternative wedge: airline refunds.

## 15 · The agent is real; only the phone network is simulated

**Video (8 s).** "To be clear about what's real: the agent's code is real; the phone network, the companies and the human agent are simulated, and the app labels that."

**Live.** Why simulated: real Indian helpline calls need a domestic telephony account, which needs a registered business.

## 16 · It runs from a cold clone, for ₹0, and the tests show it

**Video (10 s).** "And it works: three of three end-to-end scenarios pass from a cold clone, 406 plus 87 unit tests, zero OTPs in any log, and it runs on docker compose up."

**Live.** Add: prompts are pre-rendered with the Kokoro-82M neural voice, Apache-2.0 (the 10.8-second main menu renders in 3.8 seconds on a laptop CPU), so there's no text-to-speech delay during a call.

## 17 · Next two weeks: pick the wedge with real users, then get carrier-ready

**Video (8 s).** "Next: 20 user interviews to pick the wedge, then carrier adapters and local Hindi speech recognition before the finale on 13 December."

**Live.** Still zero-cost; real helpline calls only after KYC clears.

## 18 · Contributions (leave up for Q&A)

**Video (10 s).** "So: an agent that waits on hold for you in Hindi, stops cold at every OTP, cuts the estimated cost of a call by 47 %, and runs today with docker compose up. Try it yourself."

**Live.** Restate the four contributions (they mirror slides 5, 7, 11 and 16) [W]. End with a salute, not "thank you" or "any questions?" [W]: "It's been a pleasure to show this to people who build voice products for India; we'd love to hear which helpline you'd point it at first." Then stop and wait; leave this slide up during questions.

---

Video total: 10+10+10+8+12+12+10+12+10+10+10+10+10+10+8+10+8+10 = 180 s. If a read runs long, drop slide 4 or 15 first (their facts are in the Appendix).

Source keys: [W] Winston, *How to Speak* (MIT); see `deck/PRESENTATION_NOTES.md` for the full list.
