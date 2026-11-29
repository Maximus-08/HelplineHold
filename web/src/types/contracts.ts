/**
 * Types mirroring docs/CONTRACTS.md section 3 (browser <-> api) and section 4 (/agent <-> sandbox).
 * If the contract changes, change this file in the same commit. Do not extend it silently.
 */

// ---- Section 1: audio constants -------------------------------------------------------------
export const SAMPLE_RATE = 8000;
export const FRAME_SAMPLES = 160;
export const FRAME_MS = 20;
/** Binary frames are PCM16 little-endian, any multiple of this many bytes. */
export const FRAME_BYTES = FRAME_SAMPLES * 2;

// ---- Section 3: REST ------------------------------------------------------------------------

export interface ConfigResponse {
  telephony: string; // "mock" | "live"
  transcripts: string; // "captions" | "live_stt"
  intent: string; // "rules" | "llm"
  demo: boolean;
  sim_speed: number;
  version: string;
}

export interface HelplineGoal {
  id: string;
  label: string;
}

export interface HelplineNumber {
  id: string;
  e164: string;
  type: string;
  hours: string;
  languages: string[];
  source_url: string;
  source_domain: string;
  verified_on: string; // YYYY-MM-DD
  open_now: boolean;
}

export interface Helpline {
  id: string;
  display_name: string;
  category: string;
  simulated: boolean;
  goals: HelplineGoal[];
  numbers: HelplineNumber[];
}

export interface IntentRequest {
  text: string;
}

export interface IntentCandidate {
  helpline_id: string;
  display_name: string;
  goal: string;
  goal_label: string;
  confidence: number;
}

export interface IntentResponse {
  candidates: IntentCandidate[]; // top 3, sorted
  needs_pick: boolean; // true when top confidence < 0.6
}

/** Extra fields are forbidden by the api (a raw number/e164 gives 422). */
export interface CreateCallRequest {
  client_id: string;
  helpline_id: string;
  number_id: string;
  goal: string;
}

export interface CreateCallResponse {
  call_id: string;
}

// ---- Section 3: WebSocket events (server -> client, text frames) ----------------------------

export type ServerState =
  | 'DIALING'
  | 'NAVIGATING'
  | 'HOLD'
  | 'AUTH_WALL'
  | 'HANDOFF'
  | 'TAKEOVER'
  | 'ENDED'
  | 'FAILED';

/** t = seconds since call start (audio time when known), ts = server epoch ms. */
interface EventBase {
  t: number;
  ts: number;
}

export interface SnapshotEvent extends EventBase {
  type: 'snapshot';
  state: ServerState;
  helpline: { id: string; display_name: string };
  goal: { id: string; label: string };
  number: { source_domain: string; verified_on: string };
  history: ServerEvent[]; // every event so far, minus audio
  modes: ConfigResponse;
}

export interface StateChangedEvent extends EventBase {
  type: 'state_changed';
  state: ServerState;
  prev: ServerState | null;
  reason: string;
}

export interface CaptionEvent extends EventBase {
  type: 'caption';
  text: string;
  lang: string;
  speaker: 'ivr' | 'agent';
  repeat: boolean;
}

export interface MenuStepEvent extends EventBase {
  type: 'menu_step';
  prompt_snippet: string; // <= 80 chars
  digit: string;
  option_label: string;
  reason: string;
}

export interface DtmfSentAgentEvent extends EventBase {
  type: 'dtmf_sent';
  by: 'agent';
  digits: string;
}

/** User keypad input is never echoed: only a count. */
export interface DtmfSentUserEvent extends EventBase {
  type: 'dtmf_sent';
  by: 'user';
  redacted: true;
  count: number;
}

export type DtmfSentEvent = DtmfSentAgentEvent | DtmfSentUserEvent;

export interface HoldTickEvent extends EventBase {
  type: 'hold_tick';
  wait_s: number;
  repeats: number;
  queue_position: number | null;
}

export interface AnnouncementRepeatEvent extends EventBase {
  type: 'announcement_repeat';
  count: number;
  similarity: number;
}

export interface AuthWallEvent extends EventBase {
  type: 'auth_wall';
  phrase: string;
  prompt_snippet: string;
}

export type HumanDecision = 'none' | 'possible' | 'handoff';

export interface HumanScoreEvent extends EventBase {
  type: 'human_score';
  score: number;
  reasons: string[];
  decision: HumanDecision;
}

export type AlertKind = 'loop' | 'possible_human' | 'redial' | 'cap_warning' | 'no_input' | 'off_hours';

export interface AlertEvent extends EventBase {
  type: 'alert';
  kind: AlertKind;
  message: string;
}

export interface CostUpdateEvent extends EventBase {
  type: 'cost_update';
  stt_seconds: number;
  naive_stt_seconds: number;
  llm_tokens_in: number;
  llm_tokens_out: number;
  telephony_minutes: number;
  inr_estimate: number;
  naive_inr_estimate: number;
  simulated: true;
}

export type CallOutcome = 'handoff' | 'takeover' | 'hangup' | 'failed' | 'dropped';

export interface SummaryEvent extends EventBase {
  type: 'summary';
  duration_s: number;
  hold_s: number;
  menu_steps: number;
  repeats_skipped: number;
  outcome: CallOutcome;
}

export interface ErrorEvent extends EventBase {
  type: 'error';
  message: string;
}

export type ServerEvent =
  | SnapshotEvent
  | StateChangedEvent
  | CaptionEvent
  | MenuStepEvent
  | DtmfSentEvent
  | HoldTickEvent
  | AnnouncementRepeatEvent
  | AuthWallEvent
  | HumanScoreEvent
  | AlertEvent
  | CostUpdateEvent
  | SummaryEvent
  | ErrorEvent;

// ---- Section 3: client -> server text frames ------------------------------------------------

export type ClientCommand =
  | { type: 'takeover' }
  | { type: 'hangup' }
  | { type: 'keypad'; digits: string }
  | { type: 'auth_done' }
  | { type: 'listen'; on: boolean };

// ---- Section 4: /agent tab <-> sandbox ------------------------------------------------------

export interface AgentQueueEntry {
  call_id: string;
  display_name: string;
  state: 'queued' | 'ringing'; // queued = in hold, not yet ringing; ringing = pickup available
  waiting_s: number;
}

export interface AgentScriptLine {
  index: number;
  text: string;
}

export type AgentServerMessage =
  | { type: 'queue'; calls: AgentQueueEntry[] }
  | { type: 'connected'; call_id: string; script: AgentScriptLine[]; next_index: number }
  | { type: 'line_played'; index: number; next_index: number }
  | { type: 'ended'; call_id: string; reason: string };

export type AgentClientMessage =
  | { type: 'pickup'; call_id: string }
  | { type: 'next_line' }
  | { type: 'hangup' };
