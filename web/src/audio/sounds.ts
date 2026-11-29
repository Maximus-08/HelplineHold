import { getAudioContext } from './context';

function tone(
  ctx: AudioContext,
  dest: AudioNode,
  freq: number,
  start: number,
  dur: number,
  peak: number,
  type: OscillatorType = 'sine',
): void {
  const osc = ctx.createOscillator();
  const g = ctx.createGain();
  osc.type = type;
  osc.frequency.setValueAtTime(freq, start);
  g.gain.setValueAtTime(0.0001, start);
  g.gain.exponentialRampToValueAtTime(peak, start + 0.015);
  g.gain.exponentialRampToValueAtTime(0.0001, start + dur);
  osc.connect(g);
  g.connect(dest);
  osc.start(start);
  osc.stop(start + dur + 0.05);
}

/** Attention chime for AUTH_WALL: a rising three-note ding, twice. Synthesized, no asset. */
export function playChime(): void {
  const ctx = getAudioContext();
  if (!ctx || ctx.state !== 'running') return;
  const t0 = ctx.currentTime + 0.02;
  const master = ctx.createGain();
  master.gain.value = 0.5;
  master.connect(ctx.destination);
  for (const offset of [0, 1.1]) {
    tone(ctx, master, 880.0, t0 + offset, 0.55, 0.5);
    tone(ctx, master, 1108.7, t0 + offset + 0.16, 0.55, 0.5);
    tone(ctx, master, 1318.5, t0 + offset + 0.32, 0.9, 0.5);
  }
  window.setTimeout(() => master.disconnect(), 3500);
}

/** Phone-like ring for the /agent tab (double ring, repeats until stopped). Returns stop(). */
export function startRing(): () => void {
  let stopped = false;
  let timer: number | undefined;
  const burst = () => {
    if (stopped) return;
    const ctx = getAudioContext();
    if (ctx && ctx.state === 'running') {
      const t0 = ctx.currentTime + 0.02;
      const master = ctx.createGain();
      master.gain.value = 0.35;
      master.connect(ctx.destination);
      for (const off of [0, 0.6]) {
        tone(ctx, master, 425, t0 + off, 0.4, 0.6);
        tone(ctx, master, 450, t0 + off, 0.4, 0.6);
      }
      window.setTimeout(() => master.disconnect(), 2000);
    }
    timer = window.setTimeout(burst, 2800);
  };
  burst();
  return () => {
    stopped = true;
    if (timer !== undefined) window.clearTimeout(timer);
  };
}
