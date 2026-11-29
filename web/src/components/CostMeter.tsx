import type { CostUpdateEvent } from '../types/contracts';
import { fmtClock, fmtInr } from '../state/format';

export function CostMeter({ cost }: { cost: CostUpdateEvent | null }) {
  const billed = cost?.stt_seconds ?? 0;
  const naive = cost?.naive_stt_seconds ?? 0;
  const pct = naive > 0 ? Math.max(2, Math.min(100, (billed / naive) * 100)) : 0;
  const saved = naive > 0 ? Math.round((1 - billed / naive) * 100) : 0;
  return (
    <section className="panel" aria-labelledby="cost-h">
      <header className="panel-head">
        <h2 id="cost-h">What transcribing costs</h2>
      </header>
      {!cost ? (
        <p className="empty">Speech-to-text seconds and cost appear once the call is answered.</p>
      ) : (
        <>
          <div className="cost" data-testid="cost-line">
            <div className="cost-row">
              <p className="cost-label">
                <span>This call</span>
                <span className="cost-num">
                  {fmtClock(billed)} <b>{fmtInr(cost.inr_estimate)}</b>
                </span>
              </p>
              <div className="cost-track" aria-hidden="true">
                <div className="cost-fill cost-ours" style={{ width: `${pct}%` }} />
              </div>
            </div>
            <div className="cost-row">
              <p className="cost-label">
                <span>Transcribing everything</span>
                <span className="cost-num">
                  {fmtClock(naive)} <b>{fmtInr(cost.naive_inr_estimate)}</b>
                </span>
              </p>
              <div className="cost-track" aria-hidden="true">
                <div className="cost-fill cost-naive" style={{ width: naive > 0 ? '100%' : '0%' }} />
              </div>
            </div>
          </div>
          <p className="cost-note">
            Prices are simulated.
            {saved > 0 && ` Hold music and repeated announcements are not transcribed, so this call used ${saved}% fewer seconds.`}
          </p>
        </>
      )}
    </section>
  );
}
