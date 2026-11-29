import type { CallView } from '../state/callReducer';
import { outcomeLabel } from '../state/callReducer';
import { fmtClock, fmtInr } from '../state/format';
import { stateWords } from './stateWords';

function plural(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`;
}

/** End of call: back to paper, the outcome in words, and what happened as short sentences. */
export function Summary({ view, onNew }: { view: CallView; onNew(): void }) {
  const s = view.summary;
  const cost = view.cost;
  const failed = view.state === 'FAILED' || s?.outcome === 'failed';
  const word = stateWords(failed ? 'FAILED' : 'ENDED').word;
  const duration = s?.duration_s ?? view.lastT;
  const hold = s?.hold_s ?? view.holdWaitS ?? 0;
  const steps = s?.menu_steps ?? view.steps.length;
  const repeats = s?.repeats_skipped ?? view.repeats;
  const lines: string[] = [];
  lines.push(hold > 0 ? `The call took ${fmtClock(duration)}, ${fmtClock(hold)} of it on hold.` : `The call took ${fmtClock(duration)}.`);
  if (steps > 0 || repeats > 0) {
    lines.push(
      `We pressed ${plural(steps, 'key')} in the phone menu${repeats > 0 ? ` and skipped ${plural(repeats, 'repeated announcement')}` : ''}.`,
    );
  }
  if (cost && cost.naive_stt_seconds > 0) {
    lines.push(
      `Speech-to-text ran for ${fmtClock(cost.stt_seconds)} of ${fmtClock(cost.naive_stt_seconds)}, costing ${fmtInr(cost.inr_estimate)} instead of ${fmtInr(cost.naive_inr_estimate)} (simulated prices).`,
    );
  }
  if (s?.outcome === 'handoff' || s?.outcome === 'takeover') lines.push('You joined only for the part that needed a person.');

  return (
    <section className="field field-paper summary" data-state={view.state ?? 'ENDED'} aria-label="Call summary">
      <div className="wrap summary-in">
        <p className="field-who">
          <strong>{view.helplineName}</strong>
          {view.goalLabel && <span>{view.goalLabel}</span>}
        </p>
        <h2 className="field-word">
          <span role="status">{word}</span>
        </h2>
        <p className="summary-outcome">{outcomeLabel(s?.outcome ?? (failed ? 'failed' : undefined))}</p>
        <ul className="summary-lines">
          {lines.map((l) => (
            <li key={l}>{l}</li>
          ))}
        </ul>
        <button type="button" className="btn btn-primary btn-lg" onClick={onNew} autoFocus>
          New request
        </button>
      </div>
    </section>
  );
}
