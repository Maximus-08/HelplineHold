import type { ServerState } from '../types/contracts';

/**
 * Presentation-only vocabulary for call states: the words a caller uses (DESIGN.md), the field
 * colour each state takes, and the short tape label. Kept out of state/format.ts on purpose so
 * the state module is untouched by the restyle.
 */
export type Field = 'neel' | 'haldi' | 'sindoor' | 'patta' | 'ink' | 'paper';

interface Words {
  word: string;
  blurb: string;
  field: Field;
  tape: string;
}

const WORDS: Record<ServerState, Words> = {
  DIALING: { word: 'Dialling', blurb: 'Calling the helpline.', field: 'neel', tape: 'dial' },
  NAVIGATING: { word: 'Navigating', blurb: 'Working through the phone menu for you.', field: 'neel', tape: 'menu' },
  HOLD: { word: 'On hold', blurb: 'In the queue. We wait so you do not have to.', field: 'haldi', tape: 'on hold' },
  AUTH_WALL: { word: 'OTP needed', blurb: 'Paused. Only you can enter this code.', field: 'sindoor', tape: 'OTP' },
  HANDOFF: { word: 'Person on the line', blurb: 'A person answered. You are connected.', field: 'patta', tape: 'person' },
  TAKEOVER: { word: 'You took over', blurb: 'You have the call. Automation is off.', field: 'ink', tape: 'you' },
  ENDED: { word: 'Call ended', blurb: 'The call is over.', field: 'paper', tape: 'end' },
  FAILED: { word: 'Call failed', blurb: 'The call could not be completed.', field: 'paper', tape: 'failed' },
};

const CONNECTING: Words = { word: 'Connecting', blurb: 'Connecting to the call.', field: 'neel', tape: '' };

export function stateWords(s: ServerState | null): Words {
  return s ? (WORDS[s] ?? { ...CONNECTING, word: String(s) }) : CONNECTING;
}

/** Auth-wall phrases from the api lexicon, turned into what the caller is being asked for. */
const ASKED: Record<string, string> = {
  'one time password': 'OTP',
  'code sent': 'Code',
  '16 digit': 'Card number',
  '6 digit code': 'Code',
  'last 4 digits': 'Last 4 digits',
  auth: 'Code',
};

/** "OTP" -> "OTP needed", "card number" -> "Card number needed". */
export function authWord(phrase: string | null | undefined): string {
  const p = (phrase ?? '').trim();
  if (!p) return WORDS.AUTH_WALL.word;
  const base = ASKED[p] ?? ASKED[p.toLowerCase()] ?? p;
  return `${base.charAt(0).toUpperCase()}${base.slice(1)} needed`;
}
