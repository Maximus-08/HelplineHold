import type { ConfigResponse, ServerState } from '../types/contracts';

export function fmtClock(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds)) return '--:--';
  const s = Math.max(0, Math.round(seconds));
  const m = Math.floor(s / 60);
  return `${m}:${String(s % 60).padStart(2, '0')}`;
}

export function fmtInr(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '₹0.00';
  return `₹${v.toFixed(2)}`;
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** "2026-11-29" -> "29 Nov 2026"; anything unparseable is returned as is. */
export function fmtDate(iso: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (!m) return iso;
  const mon = MONTHS[Number(m[2]) - 1];
  return mon ? `${Number(m[3])} ${mon} ${m[1]}` : iso;
}

export interface ModeBadgeParts {
  telephony: string;
  transcripts: string;
  intent: string;
}

export function modeParts(c: Pick<ConfigResponse, 'telephony' | 'transcripts' | 'intent'>): ModeBadgeParts {
  const tel = c.telephony === 'mock' ? 'mock' : c.telephony === 'live' ? 'live' : c.telephony;
  const tr =
    c.transcripts === 'captions'
      ? 'sandbox captions'
      : c.transcripts === 'live_stt' || c.transcripts === 'live'
        ? 'live STT'
        : c.transcripts;
  const intent = c.intent === 'rules' ? 'rules' : c.intent === 'llm' ? 'LLM' : c.intent;
  return { telephony: tel, transcripts: tr, intent };
}

export interface StateMeta {
  label: string;
  blurb: string;
  cls: string;
}

export const STATE_META: Record<ServerState, StateMeta> = {
  DIALING: { label: 'DIALING', blurb: 'Calling the helpline.', cls: 'dial' },
  NAVIGATING: { label: 'NAVIGATING', blurb: 'Working through the phone menu for you.', cls: 'nav' },
  HOLD: { label: 'HOLD', blurb: 'In the queue. We wait so you do not have to.', cls: 'hold' },
  AUTH_WALL: { label: 'AUTH WALL', blurb: 'Paused. Only you can enter this code.', cls: 'auth' },
  HANDOFF: { label: 'HANDOFF', blurb: 'A person answered. You are connected.', cls: 'hand' },
  TAKEOVER: { label: 'TAKEOVER', blurb: 'You have the call. Automation is off.', cls: 'take' },
  ENDED: { label: 'ENDED', blurb: 'The call is over.', cls: 'end' },
  FAILED: { label: 'FAILED', blurb: 'The call could not be completed.', cls: 'end' },
};

export function stateMeta(s: ServerState | null): StateMeta {
  return s ? (STATE_META[s] ?? { label: String(s), blurb: '', cls: 'end' }) : { label: 'CONNECTING', blurb: 'Connecting to the call.', cls: 'end' };
}
