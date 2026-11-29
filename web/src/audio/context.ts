/** One shared AudioContext: Listen-in output, chime, ring and the mic worklet all use it. */

let ctx: AudioContext | null = null;

type ACtor = typeof AudioContext;

export function getAudioContext(): AudioContext | null {
  if (ctx) return ctx;
  const Ctor: ACtor | undefined =
    window.AudioContext ?? (window as unknown as { webkitAudioContext?: ACtor }).webkitAudioContext;
  if (!Ctor) return null;
  try {
    ctx = new Ctor({ latencyHint: 'interactive' });
  } catch {
    return null;
  }
  return ctx;
}

/**
 * Call from a user gesture (the Call tap, Pick up, any click). Browsers keep an AudioContext
 * suspended until then, which would silence the chime and the Listen-in stream.
 */
export function unlockAudio(): void {
  const c = getAudioContext();
  if (!c) return;
  if (c.state !== 'running') {
    c.resume().catch(() => {
      /* still blocked: the next gesture retries */
    });
  }
}

/** Resume on the first interaction anywhere on the page (used by the /agent tab). */
export function unlockOnFirstGesture(): () => void {
  const handler = () => unlockAudio();
  const opts = { capture: true } as const;
  window.addEventListener('pointerdown', handler, opts);
  window.addEventListener('keydown', handler, opts);
  return () => {
    window.removeEventListener('pointerdown', handler, opts);
    window.removeEventListener('keydown', handler, opts);
  };
}
