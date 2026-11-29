import { useCallback, useEffect, useRef, useState } from 'react';
import { getApi } from './api';
import { ApiError } from './api/rest';
import { unlockAudio } from './audio/context';
import { requestNotificationPermission } from './audio/notify';
import { ConfirmCard } from './components/ConfirmCard';
import { Footer, Header } from './components/Header';
import { Intake } from './components/Intake';
import { PickList } from './components/PickList';
import { Summary } from './components/Summary';
import { Tracker } from './components/Tracker';
import { useCallSession } from './hooks/useCallSession';
import { isFinalState } from './state/callReducer';
import type { ConfigResponse, Helpline, IntentCandidate } from './types/contracts';
import { pickNumber } from './components/ConfirmCard';

type Phase = 'intake' | 'pick' | 'confirm' | 'call';

const K_CLIENT = 'hha.client_id';
const K_CALL = 'hha.call_id';

function ssGet(key: string): string | null {
  try {
    return sessionStorage.getItem(key);
  } catch {
    return null;
  }
}

function ssSet(key: string, value: string): void {
  try {
    sessionStorage.setItem(key, value);
  } catch {
    /* private mode or blocked: the app still works, it just cannot resume after a reload */
  }
}

function ssDel(key: string): void {
  try {
    sessionStorage.removeItem(key);
  } catch {
    /* ignore */
  }
}

function uuid(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') return crypto.randomUUID();
  const b = new Uint8Array(16);
  (crypto?.getRandomValues ? crypto.getRandomValues(b) : b.forEach((_, i) => (b[i] = Math.floor(Math.random() * 256))));
  b[6] = (b[6] & 0x0f) | 0x40;
  b[8] = (b[8] & 0x3f) | 0x80;
  const h = Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('');
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}

let memoryClientId: string | null = null;

/** CONTRACTS section 3: a UUID the browser keeps in sessionStorage. */
function clientId(): string {
  const saved = ssGet(K_CLIENT);
  if (saved) return saved;
  const id = memoryClientId ?? uuid();
  memoryClientId = id;
  ssSet(K_CLIENT, id);
  return id;
}

function friendly(e: unknown, fallback: string): string {
  if (e instanceof ApiError) {
    if (e.status === 409) return 'You already have a call in progress. Finish or hang up that one first.';
    if (e.status === 422) return 'The server did not accept that request. Please pick the helpline again.';
    return e.message || fallback;
  }
  return fallback;
}

export default function UserApp() {
  const api = getApi();
  const [config, setConfig] = useState<ConfigResponse | null>(null);
  const [configFailed, setConfigFailed] = useState(false);
  const [helplines, setHelplines] = useState<Helpline[] | null>(null);
  const [phase, setPhase] = useState<Phase>('intake');
  const [text, setText] = useState(api.mock?.prefill ?? '');
  const [candidates, setCandidates] = useState<IntentCandidate[]>([]);
  const [chosen, setChosen] = useState<IntentCandidate | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [callId, setCallId] = useState<string | null>(null);

  // config and directory
  useEffect(() => {
    let alive = true;
    api.rest
      .getConfig()
      .then((c) => alive && setConfig(c))
      .catch(() => {
        if (!alive) return;
        setConfigFailed(true);
        setError('Could not reach the server. Is the app running?');
      });
    api.rest
      .getHelplines()
      .then((h) => alive && setHelplines(h))
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [api]);

  // resume a call after a page reload (never in replay mode); the server's snapshot rebuilds the view
  useEffect(() => {
    if (api.mock) return;
    const saved = ssGet(K_CALL);
    if (!saved) return;
    let alive = true;
    api.rest.callExists(saved).then((ok) => {
      if (!alive) return;
      if (ok) {
        setCallId(saved);
        setPhase('call');
      } else {
        ssDel(K_CALL);
        setNotice('That call is no longer active. You can start a new request.');
      }
    });
    return () => {
      alive = false;
    };
  }, [api]);

  const submit = useCallback(async () => {
    const t = text.trim();
    if (!t) return;
    requestNotificationPermission(); // for the OTP alert; never in the mic tap's gesture
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const r = await api.rest.intent(t);
      const found = r.candidates ?? [];
      if (found.length === 0 || r.needs_pick) {
        // Not sure (or nothing matched): let the user choose. Never auto-dial on a guess.
        setCandidates(found);
        setPhase('pick');
      } else {
        setCandidates(found);
        setChosen(found[0]);
        setPhase('confirm');
      }
    } catch (e) {
      setError(friendly(e, 'Could not reach the server. Please try again.'));
    } finally {
      setBusy(false);
    }
  }, [api, text]);

  const startCall = useCallback(async () => {
    if (!chosen || !helplines) return;
    const h = helplines.find((x) => x.id === chosen.helpline_id);
    const n = h ? pickNumber(h) : null;
    if (!h || !n) {
      setError('That helpline is not in the verified directory.');
      return;
    }
    unlockAudio(); // the Call tap is the user gesture that lets the chime and Listen in play
    requestNotificationPermission(); // no-op if already asked on Find helpline
    setBusy(true);
    setError('');
    try {
      const r = await api.rest.createCall({
        client_id: clientId(),
        helpline_id: h.id,
        number_id: n.id,
        goal: chosen.goal,
      });
      if (!api.mock) ssSet(K_CALL, r.call_id);
      setCallId(r.call_id);
      setPhase('call');
    } catch (e) {
      setError(friendly(e, 'Could not start the call. Please try again.'));
    } finally {
      setBusy(false);
    }
  }, [api, chosen, helplines]);

  const reset = useCallback(() => {
    ssDel(K_CALL);
    setCallId(null);
    setChosen(null);
    setCandidates([]);
    setError('');
    setNotice('');
    setText(api.mock?.prefill ?? '');
    setPhase('intake');
  }, [api]);

  const stale = useCallback(() => {
    reset();
    setNotice('That call is no longer active. You can start a new request.');
  }, [reset]);

  // replay mode: optionally walk through intake and confirm without taps (for recordings)
  const autoRan = useRef<Phase | null>(null);
  useEffect(() => {
    if (!api.mock?.options.auto || autoRan.current === phase) return;
    if (phase === 'intake' && text) {
      autoRan.current = phase;
      const id = window.setTimeout(() => void submit(), 900);
      return () => window.clearTimeout(id);
    }
    if (phase === 'confirm' && helplines) {
      autoRan.current = phase;
      const id = window.setTimeout(() => void startCall(), 1400);
      return () => window.clearTimeout(id);
    }
  }, [api, phase, text, helplines, submit, startCall]);

  return (
    <div className="app">
      <Header config={config} replay={!!api.mock} />
      <main className="main">
        {phase === 'intake' && (
          <Intake text={text} onText={setText} onSubmit={() => void submit()} busy={busy} error={error} notice={notice} />
        )}
        {phase === 'pick' && (
          <PickList
            candidates={candidates}
            helplines={helplines}
            onPick={(c) => {
              setChosen(c);
              setPhase('confirm');
            }}
            onBack={() => setPhase('intake')}
          />
        )}
        {phase === 'confirm' && chosen && (
          <ConfirmCard
            candidate={chosen}
            helpline={helplines?.find((h) => h.id === chosen.helpline_id) ?? null}
            others={candidates.filter((c) => c.helpline_id !== chosen.helpline_id || c.goal !== chosen.goal)}
            busy={busy}
            error={error}
            onCall={() => void startCall()}
            onCancel={() => {
              setError('');
              setPhase('intake');
            }}
            onSwitch={(c) => setChosen(c)}
          />
        )}
        {phase === 'call' && callId && (config || configFailed) && (
          <CallScreen key={callId} callId={callId} config={config} onNew={reset} onStale={stale} />
        )}
        {phase === 'call' && callId && !config && !configFailed && <p className="quiet center">Reconnecting to your call...</p>}
      </main>
      <Footer />
    </div>
  );
}

function CallScreen({
  callId,
  config,
  onNew,
  onStale,
}: {
  callId: string;
  config: ConfigResponse | null;
  onNew(): void;
  onStale(): void;
}) {
  const api = getApi();
  const session = useCallSession({
    callId,
    connect: api.connect,
    demo: config?.demo ?? false,
    simSpeed: config?.sim_speed ?? 1,
    onStale,
  });
  const { view } = session;
  const done = isFinalState(view.state);

  // the call is over: forget it so a reload shows intake, not a dead call
  useEffect(() => {
    if (done) ssDel(K_CALL);
  }, [done]);

  return (
    <>
      {done && <Summary view={view} onNew={onNew} />}
      <Tracker session={session} />
    </>
  );
}
