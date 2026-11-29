import { useLayoutEffect, useRef, useState } from 'react';
import type { CallView } from '../state/callReducer';
import { isFinalState } from '../state/callReducer';
import { fmtClock } from '../state/format';
import type { ServerState } from '../types/contracts';
import { Icon } from './Icon';
import { stateWords } from './stateWords';

/**
 * The call tape (DESIGN.md signature element): the whole call so far as one strip.
 * State bands from the timeline, a tick for each new prompt, a hollow mark for each repeat that
 * was skipped, the agent's key presses on keycaps, and a "now" marker. Built only from the view;
 * the user's own keypad digits are never in it (only that an OTP band exists).
 */

const MIN_SPAN = 60; // seconds: a young call still fills the width
const CHAR_PX = 7.4; // rough width of one label character at the band label size
const KEY_GAP = 26; // px between keycaps
const REPEAT_GAP = 22; // px between repeat marks

interface Band {
  state: ServerState;
  from: number;
  to: number;
}

function bandsOf(view: CallView, now: number): Band[] {
  const tl = view.timeline;
  if (tl.length === 0) return view.state ? [{ state: view.state, from: 0, to: now }] : [];
  // the current state is kept even when it has only just begun, so the tape's head shows it
  return tl
    .map((e, i) => ({ state: e.state, from: e.t, to: i + 1 < tl.length ? tl[i + 1].t : now }))
    .filter((b, i) => !isFinalState(b.state) && (b.to > b.from || i === tl.length - 1));
}

function label(b: Band, holdS: number | null): string[] {
  const short = stateWords(b.state).tape;
  if (b.state === 'HOLD') return [`${short} ${fmtClock(holdS ?? b.to - b.from)}`, short];
  return [short];
}

/** Push marks apart so they never overlap: each at least `gap` px right of the previous one. */
function spread(xs: number[], gap: number, max: number): number[] {
  const out: number[] = [];
  for (const x of xs) out.push(out.length ? Math.max(x, out[out.length - 1] + gap) : x);
  // if the last ones ran off the end, walk back from the right edge
  for (let i = out.length - 1; i >= 0; i--) {
    const limit = i === out.length - 1 ? max : out[i + 1] - gap;
    if (out[i] > limit) out[i] = limit;
  }
  return out;
}

function axisStep(span: number, width: number): number {
  for (const s of [10, 15, 30, 60, 120, 300, 600, 900, 1800]) {
    if (span / s <= 6 && (width * s) / span >= 56) return s;
  }
  return 1800;
}

function describe(bands: Band[], view: CallView, now: number): string {
  if (bands.length === 0) return 'Call tape: nothing yet.';
  const parts = bands.map((b, i) => {
    const name = stateWords(b.state).word.toLowerCase();
    return i === bands.length - 1 && !isFinalState(view.state)
      ? `${name} from ${fmtClock(b.from)}`
      : `${name} ${fmtClock(b.from)} to ${fmtClock(b.to)}`;
  });
  const keys = view.steps.length ? ` Keys pressed for you: ${view.steps.map((s) => s.digit).join(', ')}.` : '';
  const reps = view.captions.filter((c) => c.repeat).length;
  const skipped = reps ? ` ${reps} repeated announcement${reps === 1 ? '' : 's'} skipped.` : '';
  return `Call tape, ${fmtClock(now)} so far: ${parts.join(', ')}.${keys}${skipped}`;
}

export function CallTape({ view }: { view: CallView }) {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);

  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const measure = () => setWidth(el.clientWidth);
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const lastEntry = view.timeline.length ? view.timeline[view.timeline.length - 1].t : 0;
  const now = Math.max(view.lastT, lastEntry, 0);
  const span = Math.max(now, MIN_SPAN);
  const px = (t: number) => (Math.min(Math.max(t, 0), span) / span) * width;
  const bands = bandsOf(view, now);
  const final = isFinalState(view.state);
  const prompts = view.captions.filter((c) => !c.repeat);
  const repeats = view.captions.filter((c) => c.repeat);
  const keyX = spread(view.steps.map((s) => px(s.t)), KEY_GAP, Math.max(0, width - 12));
  const repX = spread(repeats.map((c) => px(c.t)), REPEAT_GAP, Math.max(0, width - 10));
  const nowX = px(now);
  const step = axisStep(span, Math.max(width, 1));
  const ticks: number[] = [];
  for (let t = 0; t <= span; t += step) if (Math.abs(px(t) - nowX) > 44) ticks.push(t);

  return (
    <div className="tape" ref={ref} role="img" aria-label={describe(bands, view, now)}>
      {width > 0 && (
        <>
          <div className="tape-marks">
            {prompts.map((c) => (
              <span
                key={c.id}
                className={`tape-tick${c.speaker === 'agent' ? ' tape-tick-person' : ''}`}
                style={{ left: `${px(c.t)}px` }}
              />
            ))}
            {repeats.map((c, i) => (
              <span key={c.id} className="tape-repeat" style={{ left: `${repX[i]}px` }}>
                <Icon name="repeat" size={11} />
              </span>
            ))}
          </div>
          <div className="tape-bar">
            {bands.map((b, i) => {
              const x0 = px(b.from);
              // a state that has only just begun still shows as a short cap at the head
              const w = Math.max(i === bands.length - 1 && !final ? 6 : 2, px(b.to) - x0);
              // the hold label uses the server's hold time (as the status line does) for the last hold band
              const lastHold = b.state === 'HOLD' && !bands.slice(i + 1).some((x) => x.state === 'HOLD');
              const text = label(b, lastHold ? view.holdWaitS : null).find((l) => l.length * CHAR_PX + 14 <= w);
              return (
                <span
                  key={`${b.state}-${i}`}
                  className={`tape-band band-${stateWords(b.state).field}`}
                  style={{ left: `${Math.max(0, Math.min(x0, width - w))}px`, width: `${w}px` }}
                >
                  {text}
                </span>
              );
            })}
          </div>
          <div className="tape-keys">
            {view.steps.map((s, i) => (
              <span key={s.id} className="tape-key" style={{ left: `${keyX[i]}px` }}>
                {s.digit}
              </span>
            ))}
          </div>
          <div className="tape-axis">
            {ticks.map((t) => (
              <span key={t} className={`tape-time${t === 0 ? ' at-start' : px(t) > width - 20 ? ' at-end' : ''}`} style={{ left: `${px(t)}px` }}>
                {fmtClock(t)}
              </span>
            ))}
            <span className={`tape-time tape-time-now${nowX > width - 28 ? ' at-end' : nowX < 28 ? ' at-start' : ''}`} style={{ left: `${nowX}px` }}>
              {fmtClock(now)}
            </span>
          </div>
          {now > 0 && (
            <span
              className={`tape-now${view.state === 'HOLD' ? ' tape-now-hold' : ''}${final ? ' tape-now-end' : ''}`}
              style={{ left: `${nowX}px` }}
            />
          )}
        </>
      )}
    </div>
  );
}
