import type {
  AlertEvent,
  CallOutcome,
  ConfigResponse,
  CostUpdateEvent,
  HumanScoreEvent,
  ServerEvent,
  ServerState,
  SummaryEvent,
} from '../types/contracts';

export interface TimelineEntry {
  state: ServerState;
  t: number;
  reason: string;
}

export interface CaptionItem {
  id: number;
  text: string;
  lang: string;
  speaker: 'ivr' | 'agent';
  repeat: boolean;
  t: number;
}

export interface StepItem {
  id: number;
  promptSnippet: string;
  digit: string;
  optionLabel: string;
  reason: string;
  t: number;
}

export interface AlertItem {
  id: number;
  kind: AlertEvent['kind'] | 'error';
  message: string;
  t: number;
  dismissed: boolean;
}

export interface AuthInfo {
  phrase: string;
  promptSnippet: string;
}

export type ConnStatus = 'connecting' | 'open' | 'reconnecting' | 'closed';

/**
 * Everything the tracker renders. Built only from server events (plus connection status and a
 * keypad *count*). Typed keypad digits never enter this state, only how many were sent.
 */
export interface CallView {
  conn: ConnStatus;
  gotSnapshot: boolean;
  state: ServerState | null;
  helplineName: string;
  goalLabel: string;
  modes: ConfigResponse | null;
  timeline: TimelineEntry[];
  steps: StepItem[];
  captions: CaptionItem[];
  holdWaitS: number | null;
  repeats: number;
  queuePosition: number | null;
  cost: CostUpdateEvent | null;
  human: HumanScoreEvent | null;
  alerts: AlertItem[];
  auth: AuthInfo | null;
  userDigitCount: number; // digits the user keyed in the current state, count only (shown as dots)
  userDigitsAcked: number; // of those, how many the server confirmed (sum of dtmf_sent counts)
  userDigitsPending: number; // sent by this tab, not confirmed yet
  summary: SummaryEvent | null;
  lastT: number; // newest `t` seen, drives the elapsed clock
  seq: number;
}

export const initialCallView: CallView = {
  conn: 'connecting',
  gotSnapshot: false,
  state: null,
  helplineName: '',
  goalLabel: '',
  modes: null,
  timeline: [],
  steps: [],
  captions: [],
  holdWaitS: null,
  repeats: 0,
  queuePosition: null,
  cost: null,
  human: null,
  alerts: [],
  auth: null,
  userDigitCount: 0,
  userDigitsAcked: 0,
  userDigitsPending: 0,
  summary: null,
  lastT: 0,
  seq: 0,
};

export type CallAction =
  | { type: 'event'; event: ServerEvent }
  | { type: 'conn'; status: ConnStatus }
  | { type: 'keypad_sent' }
  | { type: 'dismiss_alert'; id: number }
  | { type: 'local_error'; message: string }
  | { type: 'reset' };

const MAX_CAPTIONS = 250;

export function isFinalState(s: ServerState | null): boolean {
  return s === 'ENDED' || s === 'FAILED';
}

function num(v: unknown, fallback = 0): number {
  return typeof v === 'number' && Number.isFinite(v) ? v : fallback;
}

/** Apply one server event. Pure; used for live events and for replaying a snapshot's history. */
function applyEvent(s: CallView, ev: ServerEvent): CallView {
  const seq = s.seq + 1;
  const t = num((ev as { t?: unknown }).t, s.lastT);
  const base: CallView = { ...s, seq, lastT: Math.max(s.lastT, t) };

  switch (ev.type) {
    case 'snapshot':
      // A snapshot nested in history is ignored; top-level snapshots are handled in the reducer.
      return base;

    case 'state_changed': {
      // The api never sends a state_changed for the initial DIALING: seed the timeline with `prev`
      // (call start, t=0) so a timeline rebuilt from history still starts with it.
      const seeded: TimelineEntry[] =
        base.timeline.length === 0 && ev.prev && ev.prev !== ev.state ? [{ state: ev.prev, t: 0, reason: '' }] : base.timeline;
      const last = seeded[seeded.length - 1];
      const timeline = last && last.state === ev.state ? seeded : [...seeded, { state: ev.state, t, reason: ev.reason }];
      const changed = ev.state !== s.state;
      return {
        ...base,
        state: ev.state,
        timeline,
        // every state starts with an empty keypad display (AUTH_WALL dots must not show in HANDOFF)
        ...(changed ? { userDigitCount: 0, userDigitsAcked: 0, userDigitsPending: 0 } : {}),
        auth: ev.state === 'AUTH_WALL' ? base.auth : null,
      };
    }

    case 'caption': {
      const item: CaptionItem = {
        id: seq,
        text: ev.text,
        lang: ev.lang,
        speaker: ev.speaker === 'agent' ? 'agent' : 'ivr',
        repeat: ev.repeat === true,
        t,
      };
      const captions = [...base.captions, item];
      return { ...base, captions: captions.length > MAX_CAPTIONS ? captions.slice(-MAX_CAPTIONS) : captions };
    }

    case 'menu_step':
      return {
        ...base,
        steps: [
          ...base.steps,
          {
            id: seq,
            promptSnippet: ev.prompt_snippet,
            digit: ev.digit,
            optionLabel: ev.option_label,
            reason: ev.reason,
            t,
          },
        ],
      };

    case 'dtmf_sent': {
      if (ev.by === 'agent') return base;
      // User digits: only ever a count. `count` is per keypad message (CONTRACTS section 7), so sum
      // them; digits this tab sent but the server has not confirmed yet still show as dots.
      const n = Math.max(0, num(ev.count));
      const acked = base.userDigitsAcked + n;
      const pending = Math.max(0, base.userDigitsPending - n);
      return { ...base, userDigitsAcked: acked, userDigitsPending: pending, userDigitCount: acked + pending };
    }

    case 'hold_tick':
      return {
        ...base,
        holdWaitS: num(ev.wait_s),
        repeats: Math.max(base.repeats, num(ev.repeats)),
        queuePosition: typeof ev.queue_position === 'number' ? ev.queue_position : null,
      };

    case 'announcement_repeat':
      return { ...base, repeats: Math.max(base.repeats, num(ev.count)) };

    case 'auth_wall':
      return { ...base, auth: { phrase: ev.phrase, promptSnippet: ev.prompt_snippet } };

    case 'human_score':
      return { ...base, human: ev };

    case 'alert':
      return {
        ...base,
        alerts: [
          ...base.alerts,
          { id: seq, kind: ev.kind, message: ev.message, t, dismissed: false },
        ].slice(-20),
      };

    case 'cost_update':
      return { ...base, cost: ev };

    case 'summary':
      return { ...base, summary: ev };

    case 'error':
      return {
        ...base,
        alerts: [...base.alerts, { id: seq, kind: 'error' as const, message: ev.message, t, dismissed: false }].slice(-20),
      };

    default:
      return base;
  }
}

export function callReducer(s: CallView, a: CallAction): CallView {
  switch (a.type) {
    case 'reset':
      return initialCallView;

    case 'conn':
      return { ...s, conn: a.status };

    case 'keypad_sent':
      return { ...s, userDigitsPending: s.userDigitsPending + 1, userDigitCount: s.userDigitCount + 1 };

    case 'dismiss_alert':
      return { ...s, alerts: s.alerts.map((x) => (x.id === a.id ? { ...x, dismissed: true } : x)) };

    case 'local_error':
      return {
        ...s,
        seq: s.seq + 1,
        alerts: [
          ...s.alerts,
          { id: s.seq + 1, kind: 'error' as const, message: a.message, t: s.lastT, dismissed: false },
        ].slice(-20),
      };

    case 'event': {
      const ev = a.event;
      if (ev.type !== 'snapshot') return applyEvent(s, ev);

      // Snapshot: rebuild everything from the server's history. Only the connection status is
      // kept; the user digit count is rebuilt by summing the history's redacted dtmf_sent counts
      // since the last state change.
      let next: CallView = {
        ...initialCallView,
        conn: s.conn,
        gotSnapshot: true,
        seq: s.seq,
        helplineName: ev.helpline?.display_name ?? '',
        goalLabel: ev.goal?.label ?? '',
        modes: ev.modes ?? null,
      };
      const history = ev.history ?? [];
      for (const h of history) next = applyEvent(next, h);
      if (ev.state && next.state !== ev.state) {
        // Only when history does not reach the current state (e.g. the first snapshot, in DIALING).
        next = {
          ...next,
          state: ev.state,
          timeline: [
            ...next.timeline,
            { state: ev.state, t: num(ev.t, next.lastT), reason: history.length > 0 ? 'reconnected' : '' },
          ],
        };
      }
      return next;
    }

    default:
      return s;
  }
}

export function outcomeLabel(o: CallOutcome | undefined): string {
  switch (o) {
    case 'handoff':
      return 'Connected to a person';
    case 'takeover':
      return 'You took over the call';
    case 'hangup':
      return 'You hung up';
    case 'failed':
      return 'Could not complete the call';
    case 'dropped':
      return 'The call dropped';
    default:
      return 'Call ended';
  }
}
