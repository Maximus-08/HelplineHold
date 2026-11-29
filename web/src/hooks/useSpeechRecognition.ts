import { useCallback, useEffect, useRef, useState } from 'react';

// Minimal typings: lib.dom has no SpeechRecognition.
interface SRAlternative {
  transcript: string;
}
interface SRResult {
  readonly length: number;
  readonly isFinal: boolean;
  [index: number]: SRAlternative;
}
interface SRResultList {
  readonly length: number;
  [index: number]: SRResult;
}
interface SREvent {
  results: SRResultList;
}
interface SRErrorEvent {
  error: string;
}
interface SRInstance {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  maxAlternatives: number;
  onstart: (() => void) | null;
  onresult: ((e: SREvent) => void) | null;
  onerror: ((e: SRErrorEvent) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
}
type SRConstructor = new () => SRInstance;

function getCtor(): SRConstructor | null {
  const w = window as unknown as { SpeechRecognition?: SRConstructor; webkitSpeechRecognition?: SRConstructor };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

export type VoiceStatus = 'idle' | 'starting' | 'listening';

export interface VoiceInput {
  /** false once we know voice is not usable (no recognizer, blocked, no network, no onstart in 8 s). */
  available: boolean;
  /** Why it is unavailable, to show instead of the mic button. */
  unavailableMessage: string;
  status: VoiceStatus;
  /** Transient hint ("Didn't catch that"), shown near the mic. */
  hint: string;
  toggle(): void;
  stop(): void;
}

// Long enough for the user to answer Chrome's mic permission prompt (onstart waits for it).
const START_TIMEOUT_MS = 8000;
const CHROME_MSG = 'Voice input works in Chrome, please type';

/**
 * WEB-1: Web Speech API, hi-IN, interim results written straight into the (editable) text box.
 * Voice is declared unavailable only when there is no recognizer, `onerror` says not-allowed /
 * service-not-allowed / network (or language-not-supported), or `onstart` has not fired within
 * 8 s (a permission prompt may be open until then). Never writes to the console.
 */
export function useSpeechRecognition(opts: {
  getText(): string;
  setText(text: string): void;
  onFirstUse?(): void;
}): VoiceInput {
  const [available, setAvailable] = useState<boolean>(() => getCtor() !== null);
  const [unavailableMessage, setUnavailableMessage] = useState(getCtor() === null ? CHROME_MSG : '');
  const [status, setStatus] = useState<VoiceStatus>('idle');
  const [hint, setHint] = useState('');
  const recRef = useRef<SRInstance | null>(null);
  const timerRef = useRef<number | undefined>(undefined);
  const optsRef = useRef(opts);
  optsRef.current = opts;

  const clearTimer = () => {
    if (timerRef.current !== undefined) {
      window.clearTimeout(timerRef.current);
      timerRef.current = undefined;
    }
  };

  const giveUp = useCallback((message: string) => {
    clearTimer();
    try {
      recRef.current?.abort();
    } catch {
      /* ignore */
    }
    recRef.current = null;
    setStatus('idle');
    setAvailable(false);
    setUnavailableMessage(message);
  }, []);

  const stop = useCallback(() => {
    clearTimer();
    try {
      recRef.current?.stop();
    } catch {
      /* ignore */
    }
  }, []);

  const toggle = useCallback(() => {
    optsRef.current.onFirstUse?.();
    if (recRef.current) {
      stop();
      return;
    }
    const Ctor = getCtor();
    if (!Ctor) {
      giveUp(CHROME_MSG);
      return;
    }
    setHint('');
    let rec: SRInstance;
    try {
      rec = new Ctor();
    } catch {
      giveUp(CHROME_MSG);
      return;
    }
    rec.lang = 'hi-IN';
    rec.interimResults = true;
    rec.continuous = false;
    rec.maxAlternatives = 1;
    const base = optsRef.current.getText().trim();

    rec.onstart = () => {
      clearTimer();
      setStatus('listening');
    };
    rec.onresult = (e) => {
      let text = '';
      for (let i = 0; i < e.results.length; i++) text += e.results[i][0]?.transcript ?? '';
      optsRef.current.setText((base ? base + ' ' : '') + text.trim());
    };
    rec.onerror = (e) => {
      if (e.error === 'not-allowed' || e.error === 'service-not-allowed') {
        giveUp('Microphone is blocked for this page. Please type, or allow the microphone and reload.');
      } else if (e.error === 'network') {
        giveUp('Voice input needs an internet connection. Please type.');
      } else if (e.error === 'no-speech') {
        setHint('Did not hear anything. Tap the mic and try again.');
      } else if (e.error === 'language-not-supported') {
        giveUp(CHROME_MSG);
      }
      // 'aborted' and the rest: onend resets the button
    };
    rec.onend = () => {
      clearTimer();
      if (recRef.current === rec) recRef.current = null;
      setStatus('idle');
    };

    recRef.current = rec;
    setStatus('starting');
    timerRef.current = window.setTimeout(() => giveUp(CHROME_MSG), START_TIMEOUT_MS);
    try {
      rec.start();
    } catch {
      giveUp(CHROME_MSG);
    }
  }, [giveUp, stop]);

  useEffect(
    () => () => {
      clearTimer();
      try {
        recRef.current?.abort();
      } catch {
        /* ignore */
      }
      recRef.current = null;
    },
    [],
  );

  return { available, unavailableMessage, status, hint, toggle, stop };
}
