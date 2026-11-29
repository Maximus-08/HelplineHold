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

  return (
    <div className="app agent-app">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark brand-agent" aria-hidden="true">
            <Icon name="user" size={18} />
          </span>
          <h1>Simulated Support Agent (sandbox)</h1>
        </div>
        <span className={`mode-badge${link === 'open' ? '' : ' quiet'}`} role="status">
          <span className={`dot ${link}`} aria-hidden="true" /> {linkLabel}
        </span>
      </header>

      <main className="main">
        <p className="note">
          <Icon name="info" size={18} />
          <span>
            The first thing the caller hears is a recorded greeting; the agent detector must recognise it on its own.
          </span>
        </p>

        {!soundOn && (
          <button type="button" className="sound-banner" onClick={() => unlockAudio()}>
            <Icon name="volumeOff" size={20} /> Sound is off. Click here (or anywhere) to hear the ring and the caller.
          </button>
        )}

        {ended && !call && (
          <section className="banner banner-end" role="status">
            <div className="banner-main">
              <div className="banner-icon">
                <Icon name="hangup" size={28} />
              </div>
              <div>
                <h2>Ended</h2>
                <p>{END_REASONS[ended.reason] ?? `Call ended (${ended.reason}).`}</p>
              </div>
            </div>
            <button type="button" className="btn btn-light" onClick={() => setEnded(null)}>
              Back to queue
            </button>
          </section>
        )}

        {!call && (
          <section className="card" aria-label="Call queue">
            <header className="card-head">
              <h2>Call queue</h2>
              <span className="quiet">{queue.length === 0 ? 'empty' : `${queue.length} waiting`}</span>
            </header>
            {refused && (
              <p className="quiet" role="status">
                Someone else picked up that call (or it stopped ringing).
              </p>
            )}
            {queue.length === 0 ? (
              <p className="empty">
                No callers yet. A call shows up here when the helpline's hold queue reaches the agent desk. Start a request in the
                user tab.
              </p>
            ) : (
              <ul className="queue">
                {queue.map((q) => (
                  <li key={q.call_id} className={`queue-item ${q.state}`}>
                    <div className="queue-info">
                      <strong>{q.display_name}</strong>
                      <span className="quiet">
                        waiting {fmtClock(q.waiting_s)} · {q.state === 'ringing' ? 'ringing now' : 'in queue, not ringing yet'}
                      </span>
                    </div>
                    <span className={`queue-state ${q.state}`}>{q.state === 'ringing' ? 'Ringing' : 'Queued'}</span>
                    <button
                      type="button"
                      className="btn btn-primary btn-lg"
                      onClick={() => pickUp(q.call_id)}
                      disabled={q.state !== 'ringing' || pending}
                    >
                      <Icon name="phone" size={20} /> Pick up
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}

        {call && (
          <>
            <section className="callbar agent-callbar">
              <div className="callbar-title">
                <strong>On a call: {call.name}</strong>
                <span>Connected. The caller hears the recorded greeting first, then you.</span>
              </div>
              <div className="callbar-actions">
                <button type="button" className="btn btn-danger" onClick={hangUp}>
                  <Icon name="hangup" size={20} /> Hang up
                </button>
              </div>
            </section>

            <section className="card next-card" aria-label="Scripted lines">
              <button type="button" className="next-btn" onClick={nextLine} disabled={!next || pending}>
                <span className="next-label">{next ? `Next line (${next.index + 1} of ${call.script.length})` : 'No more scripted lines'}</span>
                <span className="next-text">{next ? next.text : 'You can still talk with your microphone.'}</span>
              </button>
              <ol className="script">
                {call.script.map((l) => (
                  <li key={l.index} className={l.index < call.nextIndex ? 'played' : l.index === call.nextIndex ? 'next' : ''}>
                    <span className="script-n">{l.index < call.nextIndex ? <Icon name="check" size={14} /> : l.index + 1}</span>
                    <span>{l.text}</span>
                  </li>
                ))}
              </ol>
            </section>

            <section className="card" aria-label="Microphone">
              <header className="card-head">
                <h2>Your voice</h2>
                <span className={`tag${talking ? ' tag-handoff' : ''}`}>{talking ? 'Sending to caller' : 'Not sending'}</span>
              </header>
              <div className="mic-row">
                <button
                  type="button"
                  className={`btn ${micOpen ? 'btn-primary' : 'btn-light'}`}
                  onClick={() => setMicOpen((o) => !o)}
                  disabled={micState !== 'ready'}
                  aria-pressed={micOpen}
                >
                  <Icon name={micOpen ? 'mic' : 'micOff'} size={20} /> Mic {micOpen ? 'on' : 'off'}
                </button>
                <button
                  type="button"
                  className={`btn ptt${ptt ? ' held' : ''}`}
                  onPointerDown={() => micState === 'ready' && setPtt(true)}
                  onPointerUp={() => setPtt(false)}
                  onPointerLeave={() => setPtt(false)}
                  onKeyDown={(e) => e.preventDefault()}
                  disabled={micState !== 'ready'}
                >
                  Hold to talk (or hold Space)
                </button>
                <div className="meter" role="img" aria-label="Microphone level">
                  <div className="meter-fill" style={{ width: `${Math.round(level * 100)}%` }} />
                </div>
              </div>
              <p className="quiet">
                {micState === 'starting' && 'Starting microphone...'}
                {micState === 'error' && micError}
                {micState === 'ready' && 'Use headphones: your speakers would feed back into the caller tab (push-to-talk helps).'}
              </p>
            </section>
          </>
        )}
      </main>
      <Footer />
    </div>
  );
}
