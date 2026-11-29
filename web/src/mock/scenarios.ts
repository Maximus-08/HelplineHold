import type { CallOutcome, ServerEvent, SnapshotEvent } from '../types/contracts';
import type { ScenarioName } from './data';

/** Event without the envelope the runner adds (`t`, `ts`). */
type Distribute<T> = T extends unknown ? Omit<T, 't' | 'ts'> : never;
export type EventInput = Distribute<Exclude<ServerEvent, SnapshotEvent>>;

export interface Ctx {
  /** Scenario clock in seconds. */
  readonly clock: number;
  emit(ev: EventInput): void;
  /** Wait `s` scenario seconds (real time / speed, or instantly while fast-forwarding). */
  sleep(s: number): Promise<void>;
  /** Resolves when the user does the thing (e.g. taps Done). */
  waitFor(what: 'auth_done'): Promise<void>;
  /** Waits for a hang up / take over (never resolves by itself). */
  idle(): Promise<void>;
  /** The caller hears the agent's digit as a tone, the clip as speech, etc. */
  audio: {
    speech(on: boolean): void;
    hold(on: boolean): void;
    digit(d: string): void;
  };
  state(): string | null;
  /** Remember outcome facts for the summary. */
  facts: { holdStart: number | null; holdEnd: number | null; holdWait: number; menuSteps: number; repeatsSkipped: number };
}

export type Scenario = (c: Ctx) => Promise<void>;

// ---- cost accounting for the replay (STT 0.49 INR/min, the Sarvam list price in SPEC 8b) ----
const STT_INR_PER_MIN = 0.49;

class Meter {
  billed = 0;
  naive = 0;
  tokensIn = 0;
  tokensOut = 0;
  constructor(private c: Ctx) {}
  /** a clip that is transcribed (billed and naive) */
  speech(seconds: number): void {
    this.billed += seconds;
    this.naive += seconds;
    this.tokensIn += Math.round(seconds * 11);
    this.tokensOut += Math.round(seconds * 2);
  }
  /** hold music, silence, or a repeat that we skipped: only the naive pipeline would pay */
  skipped(seconds: number): void {
    this.naive += seconds;
  }
  push(): void {
    this.c.emit({
      type: 'cost_update',
      stt_seconds: Math.round(this.billed * 10) / 10,
      naive_stt_seconds: Math.round(this.naive * 10) / 10,
      llm_tokens_in: this.tokensIn,
      llm_tokens_out: this.tokensOut,
      telephony_minutes: Math.round((this.c.clock / 60) * 100) / 100,
      inr_estimate: Math.round((this.billed / 60) * STT_INR_PER_MIN * 100) / 100,
      naive_inr_estimate: Math.round((this.naive / 60) * STT_INR_PER_MIN * 100) / 100,
      simulated: true,
    });
  }
}

async function say(c: Ctx, m: Meter, text: string, seconds: number, speaker: 'ivr' | 'agent' = 'ivr'): Promise<void> {
  c.emit({ type: 'caption', text, lang: 'hi', speaker, repeat: false });
  m.speech(seconds);
  m.push();
  c.audio.speech(true);
  await c.sleep(seconds);
  c.audio.speech(false);
}

async function press(
  c: Ctx,
  m: Meter,
  snippet: string,
  digit: string,
  label: string,
  reason: string,
): Promise<void> {
  m.skipped(0.8);
  await c.sleep(0.8); // wait for >= 700 ms of silence, then press
  c.emit({ type: 'menu_step', prompt_snippet: snippet, digit, option_label: label, reason });
  c.emit({ type: 'dtmf_sent', by: 'agent', digits: digit });
  c.audio.digit(digit);
  c.facts.menuSteps += 1;
  m.skipped(1.0);
  await c.sleep(1.0);
}

async function answered(c: Ctx): Promise<void> {
  await c.sleep(1.4);
  c.emit({ type: 'state_changed', state: 'NAVIGATING', prev: 'DIALING', reason: 'answered' });
}

const CAP = {
  welcomeAirline:
    'Namaskar, SkyWay Airlines mein aapka swagat hai. Hindi ke liye 1 dabayein. English ke liye 2 dabayein.',
  mainAirline:
    'Nayi booking ke liye 1 dabayein. Booking cancel karne ke liye 2 dabayein. Refund ki jaankari ke liye 3 dabayein. Customer care executive se baat karne ke liye 9 dabayein.',
  refundMenu:
    'Refund ki sthiti jaanne ke liye 1 dabayein. Refund ke baare mein executive se baat karne ke liye 2 dabayein. Pichhle menu ke liye star dabayein.',
  queueAirline:
    'Aapki call humare liye mahatvapurn hai. Kripya line par bane rahein, aapki call agle uplabdh executive ko transfer ki ja rahi hai.',
  holdBusy: 'Sabhi executives abhi vyast hain. Kripya line par bane rahein.',
  agentGreetingAirline: 'Namaste, SkyWay Airlines se main Priya bol rahi hoon. Main aapki kya madad kar sakti hoon?',
  agentLine1: 'Ji, zaroor. Kripya apna PNR number bataiye.',
  agentLine2:
    'Dhanyavaad. Aapka refund process ho chuka hai. Paanch se saat din mein paisa aapke account mein aa jayega.',
  welcomeCard:
    'Apex Bank credit card helpline mein aapka swagat hai. Hindi ke liye 1 dabayein. English ke liye 2 dabayein.',
  mainCard:
    'Card ka balance aur bill jaanne ke liye 1 dabayein. Card block karne ke liye 2 dabayein. Kisi transaction par vivad ya shikayat ke liye 3 dabayein. Anya sevaon ke liye 9 dabayein.',
  otp: 'Aapki suraksha ke liye, apne registered mobile number par bheja gaya OTP darj karein.',
  otpOk: 'Dhanyavaad. Aapki pehchaan ho gayi hai.',
  disputeMenu:
    'Naye vivad ke baare mein executive se baat karne ke liye 1 dabayein. Pehle se darj vivad ki sthiti ke liye 2 dabayein.',
  queueCard: 'Aapki call humare liye mahatvapurn hai. Kripya line par bane rahein.',
  agentGreetingCard: 'Namaste, Apex Bank se main Rahul bol raha hoon. Main aapki kya madad kar sakta hoon?',
  agentCard1: 'Ji, main aapka transaction dekh raha hoon. Kripya transaction ki tareekh bataiye.',
  welcomePf:
    'Bhavishya Nidhi helpline mein aapka swagat hai. Hindi ke liye 1 dabayein. English ke liye 2 dabayein.',
  mainPf:
    'PF balance jaanne ke liye 1 dabayein. PF transfer ya nikasi ke liye 2 dabayein. KYC update ke liye 3 dabayein. Anya jaankari ke liye 0 dabayein.',
  transferMenu:
    'Transfer claim ki sthiti ke liye 1 dabayein. Naya transfer claim shuru karne ke liye 2 dabayein.',
  newTransfer: 'Naya transfer claim online portal par darj karein. Aapko mukhya menu par wapas bheja ja raha hai.',
  otherPf: 'Anya jaankari ke liye kripya hamari website dekhein. Aapko mukhya menu par wapas bheja ja raha hai.',
};

/** Hold phase shared by airline and card: ticks, one announcement, repeats, then a person answers. */
async function holdPhase(
  c: Ctx,
  m: Meter,
  opts: { seconds: number; repeatAt: number[]; greeting: string; agentLines: [string, number][] },
): Promise<void> {
  c.emit({ type: 'state_changed', state: 'HOLD', prev: 'NAVIGATING', reason: 'hold music for 5 s' });
  c.facts.holdStart = c.clock;
  c.audio.hold(true);
  let repeats = 0;
  for (let w = 0; w <= opts.seconds; w++) {
    const queue = w >= 14 ? 2 : w >= 6 ? 4 : null;
    c.facts.holdWait = w;
    c.emit({ type: 'hold_tick', wait_s: w, repeats, queue_position: queue });
    if (w === 2) {
      // the first announcement is transcribed once
      c.emit({ type: 'caption', text: CAP.holdBusy, lang: 'hi', speaker: 'ivr', repeat: false });
      c.emit({
        type: 'human_score',
        score: 0.2,
        reasons: ['new announcement, no greeting words (+0.2)'],
        decision: 'none',
      });
      m.speech(3.5);
      m.push();
    } else if (opts.repeatAt.includes(w)) {
      repeats += 1;
      c.facts.repeatsSkipped += 1;
      c.emit({ type: 'announcement_repeat', count: repeats, similarity: repeats === 1 ? 0.97 : 0.96 });
      c.emit({
        type: 'human_score',
        score: 0.0,
        reasons: [`matches a stored announcement (similarity ${repeats === 1 ? '0.97' : '0.96'})`],
        decision: 'none',
      });
      c.emit({ type: 'caption', text: CAP.holdBusy, lang: 'hi', speaker: 'ivr', repeat: true });
      m.skipped(1);
      m.push();
    } else {
      m.skipped(1);
      if (w % 2 === 0) m.push();
    }
    await c.sleep(1);
  }
  // a person picks up: the greeting matches no stored prompt
  c.audio.hold(false);
  c.emit({
    type: 'human_score',
    score: 0.5,
    reasons: ['no stored prompt matches (+0.3)', 'after hold (+0.2)'],
    decision: 'possible',
  });
  c.emit({ type: 'alert', kind: 'possible_human', message: 'Checking whether a person has answered.' });
  await c.sleep(1.5);
  c.emit({
    type: 'human_score',
    score: 1.0,
    reasons: [
      'no stored prompt matches (+0.3)',
      "greeting 'namaste' (+0.3)",
      'after hold (+0.2)',
      'question, then 1.5 s silence (+0.2)',
    ],
    decision: 'handoff',
  });
  c.facts.holdEnd = c.clock;
  c.emit({ type: 'state_changed', state: 'HANDOFF', prev: 'HOLD', reason: 'human detected (score 1.0)' });
  c.emit({ type: 'caption', text: opts.greeting, lang: 'hi', speaker: 'agent', repeat: false });
  c.audio.speech(true);
  await c.sleep(4);
  c.audio.speech(false);
  for (const [text, gap] of opts.agentLines) {
    await c.sleep(gap);
    c.emit({ type: 'caption', text, lang: 'hi', speaker: 'agent', repeat: false });
    c.audio.speech(true);
    await c.sleep(4);
    c.audio.speech(false);
  }
  await c.idle();
}

const airline: Scenario = async (c) => {
  const m = new Meter(c);
  await answered(c);
  await say(c, m, CAP.welcomeAirline, 5);
  await press(c, m, 'Hindi ke liye 1 dabayein.', '1', 'Hindi', 'Language: Hindi, same as the caller');
  await say(c, m, CAP.mainAirline, 8);
  await press(c, m, 'Refund ki jaankari ke liye 3 dabayein.', '3', 'Refund information', "Goal 'refund' matches this option");
  await say(c, m, CAP.refundMenu, 6);
  await press(
    c,
    m,
    'Refund ke baare mein executive se baat karne ke liye 2 dabayein.',
    '2',
    'Talk to an executive',
    'Status is only a recorded message; this option reaches a person',
  );
  await say(c, m, CAP.queueAirline, 5);
  m.skipped(5);
  await c.sleep(5);
  await holdPhase(c, m, {
    seconds: 24,
    repeatAt: [10, 18],
    greeting: CAP.agentGreetingAirline,
    agentLines: [
      [CAP.agentLine1, 6],
      [CAP.agentLine2, 6],
    ],
  });
};

const card: Scenario = async (c) => {
  const m = new Meter(c);
  await answered(c);
  await say(c, m, CAP.welcomeCard, 5);
  await press(c, m, 'Hindi ke liye 1 dabayein.', '1', 'Hindi', 'Language: Hindi, same as the caller');
  await say(c, m, CAP.mainCard, 9);
  await press(
    c,
    m,
    'Kisi transaction par vivad ya shikayat ke liye 3 dabayein.',
    '3',
    'Dispute a transaction',
    "Goal 'dispute' matches this option",
  );
  await say(c, m, CAP.otp, 4);
  c.emit({ type: 'auth_wall', phrase: 'OTP', prompt_snippet: 'apne registered mobile number par bheja gaya OTP darj karein' });
  c.emit({ type: 'state_changed', state: 'AUTH_WALL', prev: 'NAVIGATING', reason: "auth phrase: 'OTP'. Automation frozen." });
  await c.waitFor('auth_done');
  c.emit({ type: 'state_changed', state: 'NAVIGATING', prev: 'AUTH_WALL', reason: 'user finished input' });
  await say(c, m, CAP.otpOk, 2);
  await say(c, m, CAP.disputeMenu, 5);
  await press(
    c,
    m,
    'Naye vivad ke baare mein executive se baat karne ke liye 1 dabayein.',
    '1',
    'Talk to an executive (new dispute)',
    "Goal 'dispute' needs a person",
  );
  await say(c, m, CAP.queueCard, 3);
  m.skipped(5);
  await c.sleep(5);
  await holdPhase(c, m, {
    seconds: 10,
    repeatAt: [7],
    greeting: CAP.agentGreetingCard,
    agentLines: [[CAP.agentCard1, 6]],
  });
};

const pf: Scenario = async (c) => {
  const m = new Meter(c);
  await answered(c);
  await say(c, m, CAP.welcomePf, 5);
  await press(c, m, 'Hindi ke liye 1 dabayein.', '1', 'Hindi', 'Language: Hindi, same as the caller');
  await say(c, m, CAP.mainPf, 8);
  await press(c, m, 'PF transfer ya nikasi ke liye 2 dabayein.', '2', 'PF transfer or withdrawal', "Goal 'transfer' matches this option");
  await say(c, m, CAP.transferMenu, 5);
  await press(c, m, 'Naya transfer claim shuru karne ke liye 2 dabayein.', '2', 'Start a new transfer claim', "Goal 'transfer'");
  await say(c, m, CAP.newTransfer, 5);
  // visit 2 of the same menu: use the fallback option
  await say(c, m, CAP.mainPf, 8);
  await press(c, m, 'Anya jaankari ke liye 0 dabayein.', '0', 'Other information (fallback)', 'Same menu seen twice: trying the fallback option');
  await say(c, m, CAP.otherPf, 5);
  // visit 3: stop
  await say(c, m, CAP.mainPf, 8);
  c.emit({
    type: 'alert',
    kind: 'loop',
    message: 'The same menu came back 3 times, so I stopped pressing keys. Over to you.',
  });
  await c.sleep(1.2);
  c.emit({ type: 'state_changed', state: 'TAKEOVER', prev: 'NAVIGATING', reason: 'menu loop 3x' });
  await c.idle();
};

export const SCENARIOS: Record<ScenarioName, Scenario> = { airline, card, pf };

export function outcomeFor(state: string | null): CallOutcome {
  if (state === 'HANDOFF') return 'handoff';
  if (state === 'TAKEOVER') return 'takeover';
  return 'hangup';
}
