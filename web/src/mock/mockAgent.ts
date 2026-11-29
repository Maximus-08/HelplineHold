import type { AgentConnection, AgentConnectFn } from '../agent/agentSocket';
import type { AgentClientMessage, AgentQueueEntry, AgentScriptLine } from '../types/contracts';
import { MockSynth } from './audioSynth';

const SCRIPT: AgentScriptLine[] = [
  { index: 0, text: 'Ji, zaroor. Kripya apna PNR number bataiye.' },
  {
    index: 1,
    text: 'Dhanyavaad. Aapka refund process ho chuka hai. Paanch se saat din mein paisa aapke account mein aa jayega.',
  },
  { index: 2, text: 'Kya main aapki aur koi madad kar sakti hoon?' },
];

/** /agent?mock=1: a caller joins the queue, starts ringing, can be picked up and scripted. */
export const mockAgentConnect: AgentConnectFn = (h) => {
  let closed = false;
  const timers: number[] = [];
  let audioTimer: number | undefined;
  let queueState: AgentQueueEntry['state'] | null = null;
  let waiting = 0;
  let inCall = false;
  let nextIndex = 0;
  const callId = 'mock-call-1';
  const synth = new MockSynth();
  const entry = (): AgentQueueEntry => ({
    call_id: callId,
    display_name: 'SkyWay Airlines (simulated)',
    state: queueState ?? 'queued',
    waiting_s: waiting,
  });
  const pushQueue = () => h.onMessage({ type: 'queue', calls: queueState && !inCall ? [entry()] : [] });

  const tick = window.setInterval(() => {
    if (closed) return;
    if (queueState && !inCall) {
      waiting += 1;
      pushQueue();
    }
  }, 1000);
  timers.push(tick);

  timers.push(
    window.setTimeout(() => {
      h.onOpen();
      pushQueue();
    }, 30),
    window.setTimeout(() => {
      queueState = 'queued';
      pushQueue();
    }, 1200),
    window.setTimeout(() => {
      queueState = 'ringing';
      pushQueue();
    }, 3000),
  );

  const startAudio = () => {
    synth.mode = 'speech';
    audioTimer = window.setInterval(() => h.onAudio(synth.render(320)), 40);
  };

  const conn: AgentConnection = {
    send(m: AgentClientMessage) {
      if (closed) return false;
      if (m.type === 'pickup' && (queueState !== 'ringing' || inCall)) {
        h.onMessage({ type: 'pickup_refused', call_id: m.call_id });
      } else if (m.type === 'pickup') {
        inCall = true;
        nextIndex = 0;
        pushQueue();
        h.onMessage({ type: 'connected', call_id: callId, script: SCRIPT, next_index: 0 });
        startAudio();
      } else if (m.type === 'next_line' && inCall && nextIndex < SCRIPT.length) {
        const index = nextIndex;
        nextIndex += 1;
        window.setTimeout(() => h.onMessage({ type: 'line_played', index, next_index: nextIndex }), 150);
      } else if (m.type === 'hangup' && inCall) {
        inCall = false;
        queueState = null;
        if (audioTimer !== undefined) window.clearInterval(audioTimer);
        h.onMessage({ type: 'ended', call_id: callId, reason: 'hangup' });
        pushQueue();
      }
      return true;
    },
    sendAudio() {
      /* the mock caller does not need the tester's voice */
    },
    close() {
      closed = true;
      timers.forEach((t) => {
        window.clearTimeout(t);
        window.clearInterval(t);
      });
      if (audioTimer !== undefined) window.clearInterval(audioTimer);
    },
  };
  return conn;
};
