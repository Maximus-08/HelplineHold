import type { CallView } from '../state/callReducer';
import { outcomeLabel } from '../state/callReducer';
import { fmtClock, fmtInr } from '../state/format';
import { Icon } from './Icon';
import { StateChip } from './StateCard';
import { Timeline } from './Timeline';

export function Summary({ view, onNew }: { view: CallView; onNew(): void }) {
  const s = view.summary;
  const cost = view.cost;
  const failed = view.state === 'FAILED' || s?.outcome === 'failed';
  const saved =
    cost && cost.naive_stt_seconds > 0
      ? `${fmtClock(cost.stt_seconds)} transcribed instead of ${fmtClock(cost.naive_stt_seconds)} (${fmtInr(cost.inr_estimate)} vs ${fmtInr(cost.naive_inr_estimate)}, simulated)`
      : null;
  return (
    <section className="card summary" aria-label="Call summary">
      <header className="summary-head">
        <StateChip state={view.state} big />
        <div>
          <h2>{outcomeLabel(s?.outcome ?? (failed ? 'failed' : undefined))}</h2>
          <p className="quiet">
            {view.helplineName}
            {view.goalLabel ? ` · ${view.goalLabel}` : ''}
          </p>
        </div>
      </header>
      <Timeline entries={view.timeline} />
      <dl className="stats summary-stats">
        <div className="stat">
          <dt>Call length</dt>
          <dd>{fmtClock(s?.duration_s ?? view.lastT)}</dd>
        </div>
        <div className="stat">
          <dt>Time on hold</dt>
          <dd>{fmtClock(s?.hold_s ?? view.holdWaitS ?? 0)}</dd>
        </div>
        <div className="stat">
          <dt>Menu steps</dt>
          <dd>{s?.menu_steps ?? view.steps.length}</dd>
        </div>
        <div className="stat">
          <dt>Repeats skipped</dt>
          <dd>{s?.repeats_skipped ?? view.repeats}</dd>
        </div>
      </dl>
      {saved && <p className="summary-saved">Speech-to-text: {saved}.</p>}
      {(s?.outcome === 'handoff' || s?.outcome === 'takeover') && (
        <p className="quiet">You joined only for the part that needed a person.</p>
      )}
      <button type="button" className="btn btn-primary btn-lg" onClick={onNew} autoFocus>
        New request <Icon name="arrow" size={20} />
      </button>
    </section>
  );
}
