import type { CallView } from '../state/callReducer';
import { isFinalState } from '../state/callReducer';
import { fmtClock, stateMeta } from '../state/format';
import { Timeline } from './Timeline';

export function StateChip({ state, big }: { state: CallView['state']; big?: boolean }) {
  const meta = stateMeta(state);
  return (
    <span className={`chip chip-${meta.cls}${big ? ' chip-big' : ''}`} data-state={state ?? 'CONNECTING'} role="status">
      <span className="chip-dot" aria-hidden="true" />
      {meta.label}
    </span>
  );
}

export function StateCard({ view }: { view: CallView }) {
  const meta = stateMeta(view.state);
  const onHold = view.state === 'HOLD';
  const everHeld = view.holdWaitS !== null;
  const done = isFinalState(view.state);
  return (
    <section className={`card state-card state-${meta.cls}`} aria-label="Call status">
      <div className="state-left">
        <StateChip state={view.state} big />
        <p className="state-blurb">{meta.blurb}</p>
        <Timeline entries={view.timeline} />
      </div>
      <dl className="stats">
        <div className="stat">
          <dt>Call time</dt>
          <dd>{fmtClock(view.lastT)}</dd>
        </div>
        <div className={`stat${onHold ? ' stat-live' : ''}`}>
          <dt>Hold time</dt>
          <dd>{everHeld ? fmtClock(view.holdWaitS) : '--:--'}</dd>
          {view.modes?.demo && everHeld && <span className="stat-note">shortened for demo</span>}
        </div>
        <div className="stat">
          <dt>Repeats skipped</dt>
          <dd>{view.repeats}</dd>
        </div>
        <div className="stat">
          <dt>Queue position</dt>
          <dd>{view.queuePosition === null ? 'unknown' : `#${view.queuePosition}`}</dd>
        </div>
      </dl>
      {!done && view.conn !== 'open' && (
        <p className="conn-note" role="status">
          {view.conn === 'reconnecting' ? 'Connection lost. Reconnecting and catching up...' : 'Connecting...'}
        </p>
      )}
    </section>
  );
}
