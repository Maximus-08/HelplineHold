import type { CallConnection, ConnectFn, ConnectionHandlers } from '../api/callSocket';
import type { Rest } from '../api/rest';
import type {
  ClientCommand,
  CreateCallRequest,
  IntentCandidate,
  IntentResponse,
  ServerEvent,
  ServerState,
  SnapshotEvent,
} from '../types/contracts';
import { MockSynth } from './audioSynth';
import {
  MOCK_CONFIG,
  MOCK_HELPLINES,
  SCENARIO_HELPLINE,
  SCENARIO_PREFILL,
  type ScenarioName,
} from './data';
import { SCENARIOS, outcomeFor, type Ctx, type EventInput } from './scenarios';

export interface MockOptions {
  scenario: ScenarioName;
  /** playback speed multiplier for the replay (default 1) */
  speed: number;
  /** fast-forward this many scenario seconds when the call starts (for screenshots) */
  at: number;
  /** go from intake to the call without taps */
  auto: boolean;
}

export interface MockStats {
  micFrames: number;
  micBytes: number;
  keypadMessages: number;
  commands: string[];
}

declare global {
  interface Window {
    __mock?: MockStats;
  }
}

class Abort extends Error {}

const SCENARIO_BY_HELPLINE: Record<string, ScenarioName> = {
  airline_refund_demo: 'airline',
  pf_transfer_demo: 'pf',
  credit_card_demo: 'card',
};

function rank(text: string): IntentCandidate[] {
  const t = text.toLowerCase();
  const score = (words: string[]) => (words.some((w) => t.includes(w)) ? 0.92 : 0);
  const rows: { name: ScenarioName; conf: number }[] = [
    { name: 'airline', conf: score(['airline', 'refund', 'flight', 'udaan', 'ticket']) },
    { name: 'pf', conf: score(['pf', 'provident', 'transfer', 'epf']) },
    { name: 'card', conf: score(['card', 'credit', 'charge', 'bank']) },
  ];
  const any = rows.some((r) => r.conf > 0);
  const fallback = [0.41, 0.33, 0.21];
  const ordered = any
    ? [...rows].sort((a, b) => b.conf - a.conf)
    : rows.map((r, i) => ({ ...r, conf: fallback[i] }));
  return ordered.slice(0, 3).map((r) => {
    const h = MOCK_HELPLINES.find((x) => x.id === SCENARIO_HELPLINE[r.name].helpline)!;
    const g = h.goals.find((x) => x.id === SCENARIO_HELPLINE[r.name].goal)!;
    return {
      helpline_id: h.id,
      display_name: h.display_name,
      goal: g.id,
      goal_label: g.label,
      confidence: r.conf || 0.1,
    };
  });
}

class MockCallConnection implements CallConnection {
  private closed = false;
  private timers = new Set<number>();
  private cancel = new Abort();
  private cancelled = false;
  private clock = 0;
  private ff: number;
  private state: ServerState | null = 'DIALING';
  private history: ServerEvent[] = [];
  private authWaiter: (() => void) | null = null;
  private userDigits = 0;
  private listen = false;
  private synth = new MockSynth();
  private audioTimer: number | undefined;
  private audioLast = 0;
  private audioOwed = 0;
  private facts: Ctx['facts'] = { holdStart: null, holdEnd: null, holdWait: 0, menuSteps: 0, repeatsSkipped: 0 };
  private stats: MockStats;

  constructor(
    private h: ConnectionHandlers,
    private opts: MockOptions,
    private scenario: ScenarioName,
  ) {
    this.ff = opts.at;
    this.stats = window.__mock ?? (window.__mock = { micFrames: 0, micBytes: 0, keypadMessages: 0, commands: [] });
    // open asynchronously, like a socket
    this.later(() => {
      this.h.onOpen();
      this.deliverSnapshot();
      void this.run();
    }, 30);
  }

  // ---- scheduling helpers --------------------------------------------------------------------
  private later(fn: () => void, ms: number): void {
    const id = window.setTimeout(() => {
      this.timers.delete(id);
      if (!this.closed) fn();
    }, ms);
    this.timers.add(id);
  }

  private wait(seconds: number): Promise<void> {
    return new Promise((resolve, reject) => {
      if (this.cancelled || this.closed) return reject(this.cancel);
      const ms = (seconds * 1000) / Math.max(0.1, this.opts.speed);
      const abort = () => {
        window.clearTimeout(id);
        reject(this.cancel);
      };
      const id = window.setTimeout(() => {
        this.timers.delete(id);
        this.rejecters.delete(abort);
        if (this.cancelled || this.closed) reject(this.cancel);
        else resolve();
      }, ms);
      this.timers.add(id);
      this.rejecters.add(abort);
    });
  }
  private rejecters = new Set<() => void>();

  // ---- events --------------------------------------------------------------------------------
  private envelope(ev: EventInput): ServerEvent {
    return { ...ev, t: Math.round(this.clock * 10) / 10, ts: Date.now() } as ServerEvent;
  }

  private emit = (ev: EventInput): void => {
    if (this.closed) return;
    const full = this.envelope(ev);
    if (full.type === 'state_changed') this.state = full.state;
    this.history.push(full);
    this.h.onEvent(full);
    this.updateAudioMode();
  };

  private deliverSnapshot(): void {
    const helpline = MOCK_HELPLINES.find((h) => h.id === SCENARIO_HELPLINE[this.scenario].helpline)!;
    const goal = helpline.goals.find((g) => g.id === SCENARIO_HELPLINE[this.scenario].goal)!;
    const snap: SnapshotEvent = {
      type: 'snapshot',
      t: 0,
      ts: Date.now(),
      state: 'DIALING',
      helpline: { id: helpline.id, display_name: helpline.display_name },
      goal,
      number: { source_domain: helpline.numbers[0].source_domain, verified_on: helpline.numbers[0].verified_on },
      history: [],
      modes: MOCK_CONFIG,
    };
    this.h.onEvent(snap);
  }

  private async run(): Promise<void> {
    const self = this;
    const ctx: Ctx = {
      get clock() {
        return self.clock;
      },
      emit: this.emit,
      sleep: async (s: number) => {
        if (self.ff > 0) {
          const skip = Math.min(self.ff, s);
          self.ff -= skip;
          self.clock += skip;
          s -= skip;
          if (s <= 0) return;
        }
        await self.wait(s);
        self.clock += s;
      },
      waitFor: (_what) =>
        new Promise<void>((resolve, reject) => {
          if (this.cancelled) return reject(this.cancel);
          this.authWaiter = resolve;
          this.rejecters.add(() => reject(this.cancel));
        }),
      idle: () =>
        new Promise<void>((resolve, reject) => {
          if (this.cancelled) return reject(this.cancel);
          void resolve; // never resolves by itself: only a hang up or take over ends the scenario
          this.rejecters.add(() => reject(this.cancel));
        }),
      audio: {
        speech: (on) => {
          this.synthSpeech = on;
          this.updateAudioMode();
        },
        hold: (on) => {
          this.synthHold = on;
          this.updateAudioMode();
        },
        digit: (d) => this.synth.pressDigit(d),
      },
      state: () => this.state,
      facts: this.facts,
    };
    try {
      await SCENARIOS[this.scenario](ctx);
    } catch (e) {
      if (!(e instanceof Abort)) throw e;
    }
  }

  private synthSpeech = false;
  private synthHold = false;
  private updateAudioMode(): void {
    this.synth.mode = this.synthSpeech ? 'speech' : this.synthHold ? 'hold' : 'silence';
  }

  // ---- audio stream (Listen-in) -------------------------------------------------------------
  private startAudio(): void {
    if (this.audioTimer !== undefined) return;
    this.audioLast = performance.now();
    this.audioOwed = 0;
    this.audioTimer = window.setInterval(() => {
      if (this.closed || !this.listen) return;
      const now = performance.now();
      this.audioOwed += ((now - this.audioLast) / 1000) * 8000 * Math.max(0.1, this.opts.speed);
      this.audioLast = now;
      // 40 ms chunks (two 20 ms frames), a multiple of 320 bytes
      while (this.audioOwed >= 320) {
        this.audioOwed -= 320;
        this.h.onAudio(this.synth.render(320));
      }
    }, 40);
  }

  private stopAudio(): void {
    if (this.audioTimer !== undefined) window.clearInterval(this.audioTimer);
    this.audioTimer = undefined;
  }

  // ---- CallConnection ------------------------------------------------------------------------
  sendCommand(cmd: ClientCommand): boolean {
    if (this.closed) return false;
    this.stats.commands.push(cmd.type);
    switch (cmd.type) {
      case 'listen':
        this.listen = cmd.on;
        if (cmd.on) this.startAudio();
        else this.stopAudio();
        break;
      case 'keypad':
        // Digits go nowhere in the replay: only the count is acknowledged.
        this.stats.keypadMessages += 1;
        if (this.state === 'AUTH_WALL' || this.state === 'TAKEOVER' || this.state === 'HANDOFF') {
          this.userDigits += 1;
          this.later(
            () =>
              this.emit({ type: 'dtmf_sent', by: 'user', redacted: true, count: this.userDigits }),
            20,
          );
        }
        break;
      case 'auth_done':
        if (this.state === 'AUTH_WALL') this.authWaiter?.();
        break;
      case 'takeover':
        if (this.state && !['TAKEOVER', 'ENDED', 'FAILED'].includes(this.state)) {
          this.interrupt();
          this.emit({ type: 'state_changed', state: 'TAKEOVER', prev: this.state, reason: 'user took over' });
        }
        break;
      case 'hangup': {
        if (this.state === 'ENDED' || this.state === 'FAILED') break;
        const outcome = outcomeFor(this.state);
        this.interrupt();
        const prev = this.state;
        this.emit({ type: 'state_changed', state: 'ENDED', prev, reason: 'user hung up' });
        const holdS = this.facts.holdStart === null ? 0 : this.facts.holdWait;
        this.emit({
          type: 'summary',
          duration_s: Math.round(this.clock),
          hold_s: holdS,
          menu_steps: this.facts.menuSteps,
          repeats_skipped: this.facts.repeatsSkipped,
          outcome,
        });
        this.stopAudio();
        break;
      }
    }
    return true;
  }

  private interrupt(): void {
    this.cancelled = true;
    this.synthSpeech = false;
    this.synthHold = false;
    this.updateAudioMode();
    this.rejecters.forEach((r) => r());
    this.rejecters.clear();
  }

  sendAudio(buf: ArrayBuffer): void {
    this.stats.micFrames += buf.byteLength / 320;
    this.stats.micBytes += buf.byteLength;
  }

  close(): void {
    this.closed = true;
    this.cancelled = true;
    this.stopAudio();
    this.timers.forEach((id) => window.clearTimeout(id));
    this.timers.clear();
    this.rejecters.forEach((r) => r());
    this.rejecters.clear();
  }
}

export interface MockApi {
  rest: Rest;
  connect: ConnectFn;
  prefill: string;
  options: MockOptions;
}

export function createMockApi(options: MockOptions): MockApi {
  const rest: Rest = {
    async getConfig() {
      return MOCK_CONFIG;
    },
    async getHelplines() {
      return MOCK_HELPLINES;
    },
    async intent(text: string): Promise<IntentResponse> {
      await new Promise((r) => setTimeout(r, 250));
      // like the real api: nothing matches ("hello") -> no candidates, needs_pick true
      const matched = rank(text);
      const noMatch = matched[0].confidence < 0.6;
      const candidates = noMatch && text.trim().split(/\s+/).length < 3 ? [] : matched;
      return { candidates, needs_pick: candidates.length === 0 || noMatch };
    },
    async callExists() {
      return true;
    },
    async createCall(req: CreateCallRequest) {
      await new Promise((r) => setTimeout(r, 200));
      const name = SCENARIO_BY_HELPLINE[req.helpline_id] ?? options.scenario;
      return { call_id: `mock-${name}-${Math.random().toString(36).slice(2, 8)}` };
    },
  };
  const connect: ConnectFn = (callId, handlers) => {
    const m = /^mock-(airline|card|pf)-/.exec(callId);
    const name = (m?.[1] as ScenarioName | undefined) ?? options.scenario;
    return new MockCallConnection(handlers, options, name);
  };
  return { rest, connect, prefill: SCENARIO_PREFILL[options.scenario], options };
}
