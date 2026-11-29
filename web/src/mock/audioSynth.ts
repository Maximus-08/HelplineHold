import { SAMPLE_RATE } from '../types/contracts';

/**
 * Tiny PCM16 8 kHz synthesizer so the mock replay has audible Listen-in (exercises the same
 * binary-frame player as the real api stream): DTMF tones, a hold melody, a speech-like hum.
 */
export type SynthMode = 'silence' | 'speech' | 'hold';

const DTMF: Record<string, [number, number]> = {
  '1': [697, 1209], '2': [697, 1336], '3': [697, 1477],
  '4': [770, 1209], '5': [770, 1336], '6': [770, 1477],
  '7': [852, 1209], '8': [852, 1336], '9': [852, 1477],
  '*': [941, 1209], '0': [941, 1336], '#': [941, 1477],
};

const MELODY = [523.25, 659.25, 783.99, 659.25, 587.33, 698.46, 880.0, 698.46];

export class MockSynth {
  mode: SynthMode = 'silence';
  private n = 0; // samples generated
  private dtmf: { f: [number, number]; until: number } | null = null;

  pressDigit(d: string): void {
    const f = DTMF[d];
    if (f) this.dtmf = { f, until: this.n + SAMPLE_RATE * 0.2 };
  }

  /** Generate `samples` PCM16 LE samples. */
  render(samples: number): ArrayBuffer {
    const out = new Int16Array(samples);
    for (let i = 0; i < samples; i++, this.n++) {
      const t = this.n / SAMPLE_RATE;
      let v = 0;
      if (this.mode === 'speech') {
        const syl = 0.5 + 0.5 * Math.sin(2 * Math.PI * 3.7 * t);
        const f0 = 130 + 25 * Math.sin(2 * Math.PI * 0.6 * t);
        const ph = 2 * Math.PI * f0 * t;
        v = 0.13 * syl * (Math.sin(ph) + 0.5 * Math.sin(2 * ph) + 0.3 * Math.sin(3 * ph));
      } else if (this.mode === 'hold') {
        const noteLen = 0.45;
        const idx = Math.floor(t / noteLen) % MELODY.length;
        const local = t % noteLen;
        const env = Math.exp(-local * 5);
        v = 0.2 * env * Math.sin(2 * Math.PI * MELODY[idx] * t);
      }
      if (this.dtmf) {
        if (this.n < this.dtmf.until) {
          v += 0.25 * (Math.sin(2 * Math.PI * this.dtmf.f[0] * t) + Math.sin(2 * Math.PI * this.dtmf.f[1] * t));
        } else {
          this.dtmf = null;
        }
      }
      out[i] = Math.max(-1, Math.min(1, v)) * 32767;
    }
    return out.buffer;
  }
}
