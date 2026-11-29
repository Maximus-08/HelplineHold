import { useCallback, useEffect, useMemo, useReducer, useRef, useState } from 'react';
import type { ConnectFn, CallConnection } from '../api/callSocket';
import { getAudioContext, unlockAudio } from '../audio/context';
import { startMic, MicError, type MicHandle } from '../audio/micBridge';
import { notifyAuthWall } from '../audio/notify';
import { PcmPlayer } from '../audio/pcmPlayer';
import { playChime } from '../audio/sounds';
import { callReducer, initialCallView, isFinalState, type CallView } from '../state/callReducer';
import type { ClientCommand, ServerEvent, ServerState } from '../types/contracts';

export type MicStatus = 'idle' | 'starting' | 'live' | 'error';

export interface CallSession {
  view: CallView;
  listenOn: boolean;
  toggleListen(): void;
  /** The shared AudioContext is suspended (e.g. after a reload mid-call): nothing can be heard. */
  audioSuspended: boolean;
  micStatus: MicStatus;
  micError: string;
  micMuted: boolean;
  micLevel: number;
  toggleMicMuted(): void;
  retryMic(): void;
  takeOver(): void;
  hangUp(): void;
  authDone(): void;
  /** Sends one keypad digit. The digit is never kept: only the count is. */
  sendDigit(digit: string): void;
  dismissAlert(id: number): void;
  hangingUp: boolean;
}

interface Options {
  callId: string;
  connect: ConnectFn;
  demo: boolean;
  simSpeed: number;
  /** The first connection never produced an event (stale call id). */
  onStale(): void;
}

export function useCallSession({ callId, connect, demo, simSpeed, onStale }: Options): CallSession {
  const [view, dispatch] = useReducer(callReducer, initialCallView);
  const connRef = useRef<CallConnection | null>(null);
  const stateRef = useRef<ServerState | null>(null);
  const playerRef = useRef<PcmPlayer | null>(null);
  const listenRef = useRef(demo);
  const [listenOn, setListenOn] = useState(demo);
  const [hangingUp, setHangingUp] = useState(false);
  const staleRef = useRef(onStale);
  staleRef.current = onStale;

  // ---- connection ----------------------------------------------------------------------------
  useEffect(() => {
    dispatch({ type: 'reset' });
    stateRef.current = null;
    let authAlerted = false;
    let closeTimer: number | undefined;

    const getPlayer = () => {
      if (!playerRef.current) playerRef.current = new PcmPlayer({ jitterMs: 100, speed: simSpeed });
      return playerRef.current;
    };

    const fireAuthAlert = () => {
      if (authAlerted) return;
      authAlerted = true;
      playChime();
      notifyAuthWall();
    };

    const conn = connect(
      callId,
      {
        onOpen() {
          dispatch({ type: 'conn', status: 'open' });
          if (listenRef.current) connRef.current?.sendCommand({ type: 'listen', on: true });
        },
        onEvent(ev: ServerEvent) {
          // Dispatch first: the UI updates before any side effect runs.
          dispatch({ type: 'event', event: ev });
          if (ev.type === 'snapshot') {
            stateRef.current = ev.state;
            // a reconnect into AUTH_WALL was already announced once; stay quiet
            authAlerted = ev.state === 'AUTH_WALL';
            return;
          }
          if (ev.type === 'state_changed') {
            stateRef.current = ev.state;
            if (ev.state === 'AUTH_WALL') fireAuthAlert();
            else authAlerted = false;
          } else if (ev.type === 'auth_wall') {
            fireAuthAlert();
          }
          if (ev.type === 'summary' || (ev.type === 'state_changed' && isFinalState(ev.state))) {
            window.clearTimeout(closeTimer);
            closeTimer = window.setTimeout(
              () => {
                connRef.current?.close();
                dispatch({ type: 'conn', status: 'closed' });
              },
              ev.type === 'summary' ? 300 : 4000,
            );
          }
        },
        onAudio(buf) {
          if (listenRef.current) getPlayer().push(buf);
        },
        onClose({ willRetry, everGotEvent }) {
          if (!everGotEvent && !willRetry) staleRef.current();
          dispatch({ type: 'conn', status: willRetry ? 'reconnecting' : 'closed' });
        },
      },
      {
        // reconnect unless the call is over
        shouldRetry: () => !isFinalState(stateRef.current),
      },
    );
    connRef.current = conn;
    return () => {
      window.clearTimeout(closeTimer);
      conn.close();
      connRef.current = null;
      playerRef.current?.dispose();
      playerRef.current = null;
    };
  }, [callId, connect, simSpeed]);

  // A call id that never answers (reload after the server forgot it): give up after a few tries.
  useEffect(() => {
    if (view.gotSnapshot) return;
    const id = window.setTimeout(() => staleRef.current(), 6000);
    return () => window.clearTimeout(id);
  }, [view.gotSnapshot, callId]);

  const send = useCallback((cmd: ClientCommand): boolean => connRef.current?.sendCommand(cmd) ?? false, []);

  // ---- listen in (WEB-10) --------------------------------------------------------------------
  const applyListen = useCallback(
    (on: boolean) => {
      listenRef.current = on;
      setListenOn(on);
      playerRef.current?.setMuted(!on);
      if (on) playerRef.current?.reset();
      send({ type: 'listen', on });
    },
    [send],
  );

  // After a reload mid-call the page resumes without a user gesture, so the AudioContext stays
  // suspended and Listen in shows "on" but is silent. The first pointerdown/keydown anywhere
  // resumes it; `suspendedTapAt` remembers that this gesture found it suspended.
  const [audioSuspended, setAudioSuspended] = useState(false);
  const suspendedTapAt = useRef(-Infinity);
  useEffect(() => {
    const ctx = getAudioContext();
    if (!ctx) return;
    let timer: number | undefined;
    const sync = () => {
      window.clearTimeout(timer);
      if (ctx.state !== 'suspended') setAudioSuspended(false);
      // a fresh call's Call tap is already resuming it: only hint if it stays suspended
      else timer = window.setTimeout(() => setAudioSuspended(ctx.state === 'suspended'), 600);
    };
    const onGesture = () => {
      if (ctx.state === 'running') return;
      suspendedTapAt.current = performance.now();
      unlockAudio();
    };
    const opts = { capture: true } as const;
    window.addEventListener('pointerdown', onGesture, opts);
    window.addEventListener('keydown', onGesture, opts);
    ctx.addEventListener('statechange', sync);
    sync();
    return () => {
      window.removeEventListener('pointerdown', onGesture, opts);
      window.removeEventListener('keydown', onGesture, opts);
      ctx.removeEventListener('statechange', sync);
      window.clearTimeout(timer);
    };
  }, []);

  const toggleListen = useCallback(() => {
    // Listen in was "on" but silent (suspended context): this tap only makes it audible.
    // (The capture-phase gesture handler above has already started resuming by now, so also
    // check whether this click's own pointerdown/keydown found the context suspended.)
    const tapWasSilent = performance.now() - suspendedTapAt.current < 1000;
    suspendedTapAt.current = -Infinity;
    const silentOn = listenRef.current && (getAudioContext()?.state === 'suspended' || tapWasSilent);
    unlockAudio(); // user gesture
    if (silentOn) {
      playerRef.current?.reset();
      return;
    }
    applyListen(!listenRef.current);
  }, [applyListen]);

  // When a person is on the line the user must be able to hear them.
  const state = view.state;
  useEffect(() => {
    if ((state === 'HANDOFF' || state === 'TAKEOVER') && !listenRef.current) applyListen(true);
  }, [state, applyListen]);

  // ---- mic bridge (WEB-6) --------------------------------------------------------------------
  const [micStatus, setMicStatus] = useState<MicStatus>('idle');
  const [micError, setMicError] = useState('');
  const [micMuted, setMicMuted] = useState(false);
  const [micLevel, setMicLevel] = useState(0);
  const [micAttempt, setMicAttempt] = useState(0);
  const [takeoverPending, setTakeoverPending] = useState(false);
  const micRef = useRef<MicHandle | null>(null);
  const micMutedRef = useRef(false);
  micMutedRef.current = micMuted;

  useEffect(() => {
    if (state === 'TAKEOVER' || isFinalState(state)) setTakeoverPending(false);
  }, [state]);

  const wantMic = state === 'HANDOFF' || state === 'TAKEOVER' || (takeoverPending && !isFinalState(state));

  useEffect(() => {
    if (!wantMic) return;
    let cancelled = false;
    let handle: MicHandle | null = null;
    setMicStatus('starting');
    setMicError('');
    startMic({
      muted: micMutedRef.current,
      onFrame: (buf) => connRef.current?.sendAudio(buf),
      onLevel: (l) => setMicLevel((prev) => (Math.abs(prev - l) > 0.04 ? l : prev)),
    })
      .then((h) => {
        if (cancelled) {
          h.stop();
          return;
        }
        handle = h;
        micRef.current = h;
        setMicStatus('live');
      })
      .catch((e: unknown) => {
        if (cancelled) return;
        setMicStatus('error');
        setMicError(e instanceof MicError ? e.message : 'Could not start the microphone.');
      });
    return () => {
      cancelled = true;
      handle?.stop();
      if (micRef.current === handle) micRef.current = null;
      setMicStatus('idle');
      setMicLevel(0);
    };
  }, [wantMic, micAttempt]);

  const toggleMicMuted = useCallback(() => {
    const next = !micMutedRef.current;
    setMicMuted(next);
    micRef.current?.setMuted(next);
    if (next) setMicLevel(0);
  }, []);

  const retryMic = useCallback(() => setMicAttempt((n) => n + 1), []);

  // ---- commands ------------------------------------------------------------------------------
  const takeOver = useCallback(() => {
    unlockAudio();
    setTakeoverPending(true); // start the mic now, do not wait for the state event
    if (!send({ type: 'takeover' })) {
      setTakeoverPending(false);
      dispatch({ type: 'local_error', message: 'Not connected to the server. Retrying, please tap again in a moment.' });
    } else {
      window.setTimeout(() => setTakeoverPending(false), 3000);
    }
  }, [send]);

  const hangUp = useCallback(() => {
    setHangingUp(true);
    if (!send({ type: 'hangup' })) {
      setHangingUp(false);
      dispatch({ type: 'local_error', message: 'Not connected to the server. Retrying, please tap again in a moment.' });
    }
  }, [send]);

  const authDone = useCallback(() => {
    send({ type: 'auth_done' });
  }, [send]);

  const sendDigit = useCallback(
    (digit: string) => {
      // `digit` lives only in this stack frame: it goes into one WS message and is forgotten.
      if (!/^[0-9*#]$/.test(digit)) return;
      if (send({ type: 'keypad', digits: digit })) dispatch({ type: 'keypad_sent' });
      else dispatch({ type: 'local_error', message: 'Not connected. That key was not sent.' });
    },
    [send],
  );

  const dismissAlert = useCallback((id: number) => dispatch({ type: 'dismiss_alert', id }), []);

  useEffect(() => {
    if (isFinalState(state)) setHangingUp(false);
  }, [state]);

  // keep the shared context warm when the page becomes visible again
  useEffect(() => {
    const onVis = () => {
      if (!document.hidden && getAudioContext()?.state === 'suspended') unlockAudio();
    };
    document.addEventListener('visibilitychange', onVis);
    return () => document.removeEventListener('visibilitychange', onVis);
  }, []);

  return useMemo(
    () => ({
      view,
      listenOn,
      toggleListen,
      audioSuspended,
      micStatus,
      micError,
      micMuted,
      micLevel,
      toggleMicMuted,
      retryMic,
      takeOver,
      hangUp,
      authDone,
      sendDigit,
      dismissAlert,
      hangingUp,
    }),
    [
      view,
      listenOn,
      toggleListen,
      audioSuspended,
      micStatus,
      micError,
      micMuted,
      micLevel,
      toggleMicMuted,
      retryMic,
      takeOver,
      hangUp,
      authDone,
      sendDigit,
      dismissAlert,
      hangingUp,
    ],
  );
}
