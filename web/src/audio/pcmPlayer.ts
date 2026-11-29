import { SAMPLE_RATE } from '../types/contracts';
import { getAudioContext } from './context';

/**
 * Plays PCM16 LE 8 kHz binary frames (Listen-in on the user tab, caller audio on /agent).
 * Each chunk becomes an AudioBuffer created at 8000 Hz and scheduled back to back; the
 * browser resamples. A ~100 ms jitter buffer absorbs network and timer jitter.
 */
export class PcmPlayer {
  private next = 0;
  private readonly gain: GainNode | null;
  private readonly ctx: AudioContext | null;
  private muted = false;
  private readonly jitter: number;
  private readonly maxLead = 0.6;
  /** playback speed: SIM_SPEED > 1 makes the server send audio faster than real time */
  private speed: number;
  framesPlayed = 0;
  framesDropped = 0;

  constructor(opts: { jitterMs?: number; speed?: number } = {}) {
    this.ctx = getAudioContext();
    this.jitter = (opts.jitterMs ?? 100) / 1000;
    this.speed = Math.max(1, opts.speed ?? 1);
    this.gain = this.ctx ? this.ctx.createGain() : null;
    if (this.gain && this.ctx) this.gain.connect(this.ctx.destination);
  }

  setMuted(m: boolean): void {
    this.muted = m;
    if (this.gain) this.gain.gain.value = m ? 0 : 1;
    if (m) this.next = 0;
  }

  reset(): void {
    this.next = 0;
  }

  push(buf: ArrayBuffer): void {
    const ctx = this.ctx;
    if (!ctx || !this.gain || this.muted) return;
    if (ctx.state !== 'running') {
      // Autoplay policy: nothing is audible yet. Do not queue stale audio.
      ctx.resume().catch(() => undefined);
      this.framesDropped += 1;
      return;
    }
    const n = buf.byteLength >> 1;
    if (n === 0) return;
    const view = new DataView(buf, 0, n * 2);
    const f32 = new Float32Array(n);
    for (let i = 0; i < n; i++) f32[i] = view.getInt16(i * 2, true) / 32768;

    const ab = ctx.createBuffer(1, n, SAMPLE_RATE);
    ab.copyToChannel(f32, 0);
    const src = ctx.createBufferSource();
    src.buffer = ab;
    src.playbackRate.value = this.speed;
    src.connect(this.gain);

    const now = ctx.currentTime;
    if (this.next < now + 0.005) this.next = now + this.jitter; // (re)start with the jitter cushion
    if (this.next - now > this.maxLead) {
      this.framesDropped += 1; // burst: drop rather than build latency
      return;
    }
    src.start(this.next);
    this.next += ab.duration / this.speed;
    this.framesPlayed += 1;
  }

  dispose(): void {
    try {
      this.gain?.disconnect();
    } catch {
      /* ignore */
    }
  }
}
