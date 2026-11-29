import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { getApi } from './api';
import type { AgentConnection } from './agent/agentSocket';
import { getAudioContext, unlockAudio, unlockOnFirstGesture } from './audio/context';
import { startMic, MicError, type MicHandle } from './audio/micBridge';
import { PcmPlayer } from './audio/pcmPlayer';
import { startRing } from './audio/sounds';
import { Footer } from './components/Header';
import { Icon } from './components/Icon';
import { fmtClock } from './state/format';
import type { AgentQueueEntry, AgentScriptLine } from './types/contracts';

type Link = 'connecting' | 'open' | 'closed';

interface ActiveCall {
  callId: string;
  name: string;
  script: AgentScriptLine[];
  nextIndex: number;
}

// The sandbox sends `remote_hangup` (the api / caller side hung up) or `hangup` (this tab's Hang up;
// also the rare 30 min call cap). `disconnected` is local: this tab's socket dropped, which the
// sandbox treats as the agent hanging up.
const END_REASONS: Record<string, string> = {
  remote_hangup: 'The caller hung up.',
  hangup: 'You hung up.',
  disconnected: 'Connection lost; the call ended.',
};

const PICKUP_TIMEOUT_MS = 2000;

export default function AgentApp() {
  const api = getApi();
  const connRef = useRef<AgentConnection | null>(null);
  const [link, setLink] = useState<Link>('connecting');
  const [queue, setQueue] = useState<AgentQueueEntry[]>([]);
  const [call, setCall] = useState<ActiveCall | null>(null);
  const [ended, setEnded] = useState<{ reason: string } | null>(null);
  const [soundOn, setSoundOn] = useState(() => getAudioContext()?.state === 'running');
  const [pending, setPending] = useState(false);
  const [refused, setRefused] = useState(false);
  const pickupRef = useRef<{ id: string; timer: number } | null>(null); // pickup sent, no answer yet

  const playerRef = useRef<PcmPlayer | null>(null);
  const callRef = useRef<ActiveCall | null>(null);
  callRef.current = call;
  const queueNames = useRef(new Map<string, string>());

  // ---- mic: toggle and push-to-talk (hold Space) ----------------------------------------------
  const micRef = useRef<MicHandle | null>(null);
  const [micOpen, setMicOpen] = useState(false);
  const [ptt, setPtt] = useState(false);
  const [micState, setMicState] = useState<'idle' | 'starting' | 'ready' | 'error'>('idle');
  const [micError, setMicError] = useState('');
  const [level, setLevel] = useState(0);
  const talking = (micOpen || ptt) && micState === 'ready';

  // ---- connection ----------------------------------------------------------------------------
  useEffect(() => {
    const clearPickup = () => {
      if (pickupRef.current) window.clearTimeout(pickupRef.current.timer);
      pickupRef.current = null;
      setPending(false);
    };
    const conn = api.agentConnect({
      onOpen: () => setLink('open'),
      onClose: () => {
        setLink('connecting');
        clearPickup();
        setQueue([]); // the sandbox sends a fresh queue on reconnect
        // The sandbox ends a call whose agent tab drops: never leave a dead call on screen.
        if (callRef.current) {
          setCall(null);
          setEnded({ reason: 'disconnected' });
        }
      },
      onAudio: (buf) => playerRef.current?.push(buf),
      onMessage: (m) => {
        switch (m.type) {
          case 'queue': {
            for (const c of m.calls) queueNames.current.set(c.call_id, c.display_name);
            setQueue(m.calls);
            const p = pickupRef.current;
            if (p && !m.calls.some((c) => c.call_id === p.id && c.state === 'ringing')) clearPickup();
            break;
          }
          case 'pickup_refused':
            if (!pickupRef.current || pickupRef.current.id === m.call_id) {
              clearPickup();
              setRefused(true);
            }
            break;
          case 'connected':
            clearPickup();
            setRefused(false);
            setEnded(null);
            setCall({
              callId: m.call_id,
              name: queueNames.current.get(m.call_id) ?? 'Caller',
              script: m.script,
              nextIndex: m.next_index,
            });
            break;
          case 'line_played':
            setPending(false);
            setCall((c) => (c ? { ...c, nextIndex: m.next_index } : c));
            break;
          case 'ended':
            setPending(false);
            setCall(null);
            setEnded({ reason: m.reason });
            break;
        }
      },
    });
    connRef.current = conn;
    return () => {
      conn.close();
      connRef.current = null;
      if (pickupRef.current) window.clearTimeout(pickupRef.current.timer);
      pickupRef.current = null;
    };
  }, [api]);

  // ---- sound ---------------------------------------------------------------------------------
  useEffect(() => {
    const off = unlockOnFirstGesture();
    const ctx = getAudioContext();
    const sync = () => setSoundOn(getAudioContext()?.state === 'running');
    ctx?.addEventListener('statechange', sync);
    sync();
    return () => {
      off();
      ctx?.removeEventListener('statechange', sync);
    };
  }, []);

  const ringing = !call && queue.some((q) => q.state === 'ringing');
  useEffect(() => {
    if (!ringing) return;
    return startRing();
  }, [ringing, soundOn]);

  // ---- call lifecycle: player and mic follow the connected call ---------------------------------
  const inCall = call !== null;
  useEffect(() => {
    if (!inCall) return;
    playerRef.current = new PcmPlayer({ jitterMs: 100, speed: getApi().mock?.options.speed ?? 1 });
    let cancelled = false;
    setMicState('starting');
    setMicError('');
    startMic({
      muted: true,
      onFrame: (buf) => connRef.current?.sendAudio(buf),
      onLevel: (l) => setLevel((p) => (Math.abs(p - l) > 0.04 ? l : p)),
    })
      .then((h) => {
        if (cancelled) return h.stop();
        micRef.current = h;
        setMicState('ready');
      })
      .catch((e: unknown) => {
        if (cancelled) return;
        setMicState('error');
        setMicError(e instanceof MicError ? e.message : 'Could not start the microphone.');
      });
    return () => {
      cancelled = true;
      micRef.current?.stop();
      micRef.current = null;
      playerRef.current?.dispose();
      playerRef.current = null;
      setMicState('idle');
      setMicOpen(false);
      setPtt(false);
      setLevel(0);
    };
  }, [inCall]);

  useEffect(() => {
    micRef.current?.setMuted(!(micOpen || ptt));
    if (!(micOpen || ptt)) setLevel(0);
  }, [micOpen, ptt, micState]);

  // push-to-talk: hold Space while a call is connected
  useEffect(() => {
    if (!inCall) return;
    const down = (e: KeyboardEvent) => {
      if (e.code !== 'Space') return;
      e.preventDefault(); // never let Space click a focused button
      if (!e.repeat) setPtt(true);
    };
    const up = (e: KeyboardEvent) => {
      if (e.code !== 'Space') return;
      e.preventDefault();
      setPtt(false);
    };
    const blur = () => setPtt(false);
    window.addEventListener('keydown', down, true);
    window.addEventListener('keyup', up, true);
    window.addEventListener('blur', blur);
    return () => {
      window.removeEventListener('keydown', down, true);
      window.removeEventListener('keyup', up, true);
      window.removeEventListener('blur', blur);
    };
  }, [inCall]);

  // ---- actions -------------------------------------------------------------------------------
  const pickUp = useCallback((id: string) => {
    unlockAudio(); // user gesture: the caller's audio and the ring need the context running
    setRefused(false);
    if (!connRef.current?.send({ type: 'pickup', call_id: id })) return;
    if (pickupRef.current) window.clearTimeout(pickupRef.current.timer);
    // No answer at all (lost message, old sandbox): give the button back after a moment.
    const timer = window.setTimeout(() => {
      if (pickupRef.current?.timer === timer) {
        pickupRef.current = null;
        setPending(false);
      }
    }, PICKUP_TIMEOUT_MS);
    pickupRef.current = { id, timer };
    setPending(true);
  }, []);

  const nextLine = useCallback(() => {
    setPending(true);
    if (!connRef.current?.send({ type: 'next_line' })) setPending(false);
    else window.setTimeout(() => setPending(false), 1500);
  }, []);

  const hangUp = useCallback(() => {
    connRef.current?.send({ type: 'hangup' });
  }, []);

  const next = call ? call.script.find((l) => l.index === call.nextIndex) ?? null : null;
  const linkLabel = useMemo(
    () => (link === 'open' ? 'Connected to sandbox' : link === 'connecting' ? 'Connecting to sandbox...' : 'Disconnected'),
    [link],
  );

  const ringingNow = queue.find((q) => q.state === 'ringing') ?? null;
  const field: { cls: string; word: string; who: string; say: string } = call
    ? {
        cls: 'patta',
        word: 'On a call',
        who: call.name,
        say: 'Connected. The caller hears the recorded greeting first, then you.',
      }
    : ended
      ? { cls: 'paper', word: 'Call ended', who: '', say: END_REASONS[ended.reason] ?? `Call ended (${ended.reason}).` }
      : ringingNow
        ? {
            cls: 'haldi',
            word: 'Ringing',
            who: ringingNow.display_name,
            say: `Waiting ${fmtClock(ringingNow.waiting_s)}. Pick up below to answer.`,
          }
        : queue.length > 0
          ? { cls: 'paper', word: 'Caller queued', who: '', say: 'A caller is in the hold queue. It rings here when they reach the desk.' }
          : { cls: 'paper', word: 'No callers yet', who: '', say: 'A call shows up here when the helpline’s hold queue reaches the agent desk.' };

  return (
    <div className="app agent-app">
      <header className="topbar">
        <div className="topbar-in">
          <div className="brand">
            <Icon name="user" size={22} />
            <h1>Simulated support agent (sandbox)</h1>
          </div>
          <p className={`link-status link-${link}`} role="status">
            <Icon name={link === 'open' ? 'check' : 'alert'} size={18} /> {linkLabel}
          </p>
        </div>
      </header>

      <main className="main">
        <section
          className={`field field-${field.cls}${ended && !call ? ' banner-end' : ''}`}
          data-state={call ? 'IN_CALL' : ended ? 'ENDED' : ringingNow ? 'RINGING' : 'IDLE'}
          aria-label="Desk status"
        >
          <div className="wrap field-in agent-field">
            {field.who && (
              <p className="field-who">
                <strong>{field.who}</strong>
              </p>
            )}
            <h2 className="field-word">
              <span>{field.word}</span>
            </h2>
            <div className="field-say">
              <p>{field.say}</p>
            </div>
            <div className="field-actions">
              {call && (
                <button type="button" className="fbtn fbtn-end" onClick={hangUp}>
                  <Icon name="hangup" size={20} /> Hang up
                </button>
              )}
              {ended && !call && (
                <button type="button" className="fbtn" onClick={() => setEnded(null)}>
                  Back to queue
                </button>
              )}
            </div>
          </div>
        </section>

        <p className="sr-only" role="status">
          {ended && !call ? `Call ended. ${field.say}` : ''}
        </p>

        <div className="wrap agent-body">
          <p className="note">
            <Icon name="info" size={20} />
            <span>The first thing the caller hears is a recorded greeting; the agent detector must recognise it on its own.</span>
          </p>

          {!soundOn && (
            <button type="button" className="note note-btn" onClick={() => unlockAudio()}>
              <Icon name="volumeOff" size={20} />
              <span>Sound is off. Click here (or anywhere) to hear the ring and the caller.</span>
            </button>
          )}

          {!call && (
            <section className="panel queue-panel" aria-labelledby="queue-h">
              <header className="panel-head">
                <h2 id="queue-h">Call queue</h2>
                <span className="panel-aside">{queue.length === 0 ? 'Empty' : `${queue.length} waiting`}</span>
              </header>
              {refused && (
                <p className="quiet" role="status">
                  Someone else picked up that call (or it stopped ringing).
                </p>
              )}
              {queue.length === 0 ? (
                <p className="empty">No callers yet. Start a request in the user tab.</p>
              ) : (
                <ul className="queue">
                  {queue.map((q) => (
                    <li key={q.call_id} className={`queue-item ${q.state}`}>
                      <div className="queue-info">
                        <strong>{q.display_name}</strong>
                        <span>
                          Waiting <span className="num">{fmtClock(q.waiting_s)}</span>.{' '}
                          {q.state === 'ringing' ? 'Ringing now.' : 'In the queue, not ringing yet.'}
                        </span>
                      </div>
                      <span className={`queue-state ${q.state}`}>{q.state === 'ringing' ? 'Ringing' : 'Queued'}</span>
                      <button
                        type="button"
                        className="btn btn-go btn-xl"
                        onClick={() => pickUp(q.call_id)}
                        disabled={q.state !== 'ringing' || pending}
                      >
                        <Icon name="phone" size={22} /> Pick up
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          )}

          {call && (
            <div className="agent-grid">
              <section className="panel next-card" aria-labelledby="script-h">
                <header className="panel-head">
                  <h2 id="script-h">Your script</h2>
                  <span className="panel-aside">
                    {Math.min(call.nextIndex, call.script.length)} of {call.script.length} said
                  </span>
                </header>
                <button type="button" className="next-btn" onClick={nextLine} disabled={!next || pending}>
                  <span className="next-label">
                    {next ? `Next line (${next.index + 1} of ${call.script.length})` : 'No more scripted lines'}
                  </span>
                  <span className="next-text">{next ? next.text : 'You can still talk with your microphone.'}</span>
                </button>
                <ol className="script">
                  {call.script.map((l) => (
                    <li key={l.index} className={l.index < call.nextIndex ? 'played' : l.index === call.nextIndex ? 'next' : ''}>
                      <span className="script-n">{l.index < call.nextIndex ? <Icon name="check" size={16} /> : l.index + 1}</span>
                      <span>{l.text}</span>
                    </li>
                  ))}
                </ol>
              </section>

              <section className="panel" aria-labelledby="voice-h">
                <header className="panel-head">
                  <h2 id="voice-h">Your voice</h2>
                  <span className={`answer${talking ? ' answer-handoff' : ' answer-none'}`}>
                    {talking ? 'Sending to caller' : 'Not sending'}
                  </span>
                </header>
                <div className="mic-row">
                  <button
                    type="button"
                    className={`btn btn-lg ${micOpen ? 'btn-primary' : 'btn-light'}`}
                    onClick={() => setMicOpen((o) => !o)}
                    disabled={micState !== 'ready'}
                    aria-pressed={micOpen}
                  >
                    <Icon name={micOpen ? 'mic' : 'micOff'} size={22} /> Mic {micOpen ? 'on' : 'off'}
                  </button>
                  <button
                    type="button"
                    className={`btn btn-lg ptt${ptt ? ' held' : ''}`}
                    onPointerDown={() => micState === 'ready' && setPtt(true)}
                    onPointerUp={() => setPtt(false)}
                    onPointerLeave={() => setPtt(false)}
                    onKeyDown={(e) => e.preventDefault()}
                    disabled={micState !== 'ready'}
                  >
                    Hold to talk (or hold Space)
                  </button>
                  <div className="level">
                    <div className="meter" role="img" aria-label="Microphone level">
                      <div className="meter-fill" style={{ width: `${Math.round(level * 100)}%` }} />
                    </div>
                  </div>
                </div>
                <p className="action-hint">
                  {micState === 'starting' && 'Starting microphone...'}
                  {micState === 'error' && micError}
                  {micState === 'ready' && 'Use headphones: your speakers would feed back into the caller tab (push-to-talk helps).'}
                </p>
              </section>
            </div>
          )}
        </div>
      </main>
      <Footer />
    </div>
  );
}
