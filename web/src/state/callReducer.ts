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
  numberSource: string;
  numberVerified: string;
  modes: ConfigResponse | null;
  timeline: TimelineEntry[];
  steps: StepItem[];
  captions: CaptionItem[];
  agentDigits: string[];
  holdWaitS: number | null;
  repeats: number;
  repeatSimilarity: number | null;
  queuePosition: number | null;
  cost: CostUpdateEvent | null;
  human: HumanScoreEvent | null;
  alerts: AlertItem[];
  auth: AuthInfo | null;
  userDigitCount: number; // digits the user keyed in this call, count only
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
  numberSource: '',
  numberVerified: '',
  modes: null,
  timeline: [],
  steps: [],
  captions: [],
  agentDigits: [],
  holdWaitS: null,
  repeats: 0,
  repeatSimilarity: null,
  queuePosition: null,
  cost: null,
  human: null,
  alerts: [],
  auth: null,
  userDigitCount: 0,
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
      const last = base.timeline[base.timeline.length - 1];
      const timeline =
        last && last.state === ev.state ? base.timeline : [...base.timeline, { state: ev.state, t, reason: ev.reason }];
      return {
        ...base,
        state: ev.state,
        timeline,
        // a fresh auth episode starts with an empty keypad display
        userDigitCount: ev.state === 'AUTH_WALL' && s.state !== 'AUTH_WALL' ? 0 : base.userDigitCount,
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

    case 'dtmf_sent':
      if (ev.by === 'agent') {
        return { ...base, agentDigits: [...base.agentDigits, ev.digits] };
      }
      // user digits: only ever a count (see CONTRACTS section 3)
      return { ...base, userDigitCount: Math.max(base.userDigitCount, num(ev.count)) };

    case 'hold_tick':
      return {
        ...base,
        holdWaitS: num(ev.wait_s),
        repeats: Math.max(base.repeats, num(ev.repeats)),
        queuePosition: typeof ev.queue_position === 'number' ? ev.queue_position : null,
      };

    case 'announcement_repeat':
      return {
        ...base,
        repeats: Math.max(base.repeats, num(ev.count)),
        repeatSimilarity: typeof ev.similarity === 'number' ? ev.similarity : base.repeatSimilarity,
      };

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
      return { ...s, userDigitCount: s.userDigitCount + 1 };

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
      // kept; the user digit count is rebuilt from the history's redacted dtmf_sent counts.
      let next: CallView = {
        ...initialCallView,
        conn: s.conn,
        gotSnapshot: true,
        seq: s.seq,
        helplineName: ev.helpline?.display_name ?? '',
        goalLabel: ev.goal?.label ?? '',
        numberSource: ev.number?.source_domain ?? '',
        numberVerified: ev.number?.verified_on ?? '',
        modes: ev.modes ?? null,
      };
      for (const h of ev.history ?? []) next = applyEvent(next, h);
      if (ev.state && next.state !== ev.state) {
        next = {
          ...next,
          state: ev.state,
          timeline: [...next.timeline, { state: ev.state, t: num(ev.t, next.lastT), reason: 'reconnected' }],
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
