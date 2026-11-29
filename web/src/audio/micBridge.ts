import { getAudioContext } from './context';

/**
 * Microphone -> PCM16 8 kHz, 20 ms (160 sample, 320 byte) binary frames.
 *
 * An AudioWorklet runs at the context rate (44.1/48 kHz) and decimates to 8 kHz with an
 * area-averaging box filter (each output sample is the exact average of the input span it
 * covers, with fractional edge weights). That is a simple low-pass, enough for telephony.
 */

const WORKLET_SOURCE = `
class Down8k extends AudioWorkletProcessor {
  constructor() {
    super();
    this.ratio = sampleRate / 8000;
    this.acc = 0;
    this.filled = 0;
    this.out = new Int16Array(160);
    this.n = 0;
    this.sumSq = 0;
    this.muted = false;
    this.port.onmessage = (e) => { this.muted = !!e.data.muted; };
  }
  process(inputs) {
    const input = inputs[0];
    const ch = input && input[0];
    if (!ch) return true;
    const ratio = this.ratio;
    for (let i = 0; i < ch.length; i++) {
      const x = ch[i];
      let remaining = 1;
      while (remaining > 1e-9) {
        const need = ratio - this.filled;
        const take = remaining < need ? remaining : need;
        this.acc += x * take;
        this.filled += take;
        remaining -= take;
        if (this.filled >= ratio - 1e-9) {
          let v = this.acc / ratio;
          this.acc = 0;
          this.filled = 0;
          if (v > 1) v = 1; else if (v < -1) v = -1;
          this.sumSq += v * v;
          this.out[this.n++] = v < 0 ? v * 32768 : v * 32767;
          if (this.n === 160) {
            const rms = Math.sqrt(this.sumSq / 160);
            this.sumSq = 0;
            this.n = 0;
            if (!this.muted) {
              const buf = this.out.slice().buffer;
              this.port.postMessage({ frame: buf, rms }, [buf]);
            } else {
              this.port.postMessage({ rms: 0 });
            }
          }
        }
      }
    }
    return true;
  }
}
registerProcessor('down8k', Down8k);
`;

const loaded = new WeakSet<AudioContext>();

async function ensureWorklet(ctx: AudioContext): Promise<void> {
  if (loaded.has(ctx)) return;
  const url = URL.createObjectURL(new Blob([WORKLET_SOURCE], { type: 'text/javascript' }));
  try {
    await ctx.audioWorklet.addModule(url);
    loaded.add(ctx);
  } finally {
    URL.revokeObjectURL(url);
  }
}

export interface MicHandle {
  setMuted(m: boolean): void;
  stop(): void;
}

export interface MicOptions {
  /** Called for each 320 byte PCM16 frame (never while muted). */
  onFrame(buf: ArrayBuffer): void;
  /** Mic level 0..1, about 50 times a second. */
  onLevel?(level: number): void;
  /** Start muted. */
  muted?: boolean;
}

export class MicError extends Error {
  kind: 'denied' | 'unavailable' | 'unsupported';
  constructor(kind: MicError['kind'], message: string) {
    super(message);
    this.kind = kind;
  }
}

export async function startMic(opts: MicOptions): Promise<MicHandle> {
  const ctx = getAudioContext();
  if (!ctx || !navigator.mediaDevices?.getUserMedia || !ctx.audioWorklet) {
    throw new MicError('unsupported', 'This browser cannot capture the microphone here (use Chrome on localhost).');
  }
  let stream: MediaStream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true },
    });
  } catch (e) {
    const name = (e as DOMException)?.name;
    if (name === 'NotAllowedError' || name === 'SecurityError') {
      throw new MicError('denied', 'Microphone is blocked. Allow it in the address bar, then retry.');
    }
    throw new MicError('unavailable', 'No microphone found.');
  }
  try {
    if (ctx.state !== 'running') await ctx.resume().catch(() => undefined);
    await ensureWorklet(ctx);
  } catch {
    stream.getTracks().forEach((t) => t.stop());
    throw new MicError('unsupported', 'Audio worklet is not available in this browser.');
  }

  const source = ctx.createMediaStreamSource(stream);
  const node = new AudioWorkletNode(ctx, 'down8k', { numberOfInputs: 1, numberOfOutputs: 1, outputChannelCount: [1] });
  const sink = ctx.createGain();
  sink.gain.value = 0; // keep the graph pulled without playing the mic back
  source.connect(node);
  node.connect(sink);
  sink.connect(ctx.destination);

  let muted = !!opts.muted;
  node.port.postMessage({ muted });
  node.port.onmessage = (e: MessageEvent<{ frame?: ArrayBuffer; rms?: number }>) => {
    if (e.data.frame && !muted) opts.onFrame(e.data.frame);
    if (opts.onLevel && typeof e.data.rms === 'number') opts.onLevel(muted ? 0 : Math.min(1, e.data.rms * 4));
  };

  return {
    setMuted(m) {
      muted = m;
      node.port.postMessage({ muted: m });
    },
    stop() {
      node.port.onmessage = null;
      try {
        source.disconnect();
        node.disconnect();
        sink.disconnect();
      } catch {
        /* ignore */
      }
      stream.getTracks().forEach((t) => t.stop());
    },
  };
}
