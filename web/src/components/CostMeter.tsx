import type { CostUpdateEvent } from '../types/contracts';
import { fmtClock, fmtInr } from '../state/format';

export function CostMeter({ cost }: { cost: CostUpdateEvent | null }) {
  const billed = cost?.stt_seconds ?? 0;
  const naive = cost?.naive_stt_seconds ?? 0;
  const pct = naive > 0 ? Math.max(2, Math.min(100, (billed / naive) * 100)) : 0;
  const saved = naive > 0 ? Math.round((1 - billed / naive) * 100) : 0;
  return (
    <section className="card" aria-label="Cost meter">
      <header className="card-head">
        <h2>Cost meter</h2>
        <span className="tag">simulated</span>
      </header>
      {!cost ? (
        <p className="empty">Speech-to-text seconds and cost appear once the call is answered.</p>
      ) : (
        <>
          <p className="cost-line" data-testid="cost-line">
            STT billed <b>{fmtClock(billed)}</b> vs <b>{fmtClock(naive)}</b> naive · <b>{fmtInr(cost.inr_estimate)}</b> vs{' '}
            <b>{fmtInr(cost.naive_inr_estimate)}</b> · simulated
          </p>
          <div className="bars" aria-hidden="true">
            <div className="bar-row">
              <span>Ours</span>
              <div className="bar-track">
                <div className="bar-fill ours" style={{ width: `${pct}%` }} />
              </div>
            </div>
            <div className="bar-row">
              <span>Naive</span>
              <div className="bar-track">
                <div className="bar-fill naive" style={{ width: naive > 0 ? '100%' : '0%' }} />
              </div>
            </div>
          </div>
          <p className="cost-sub">
            {saved > 0 ? `${saved}% fewer seconds transcribed: hold music and repeated announcements are skipped. ` : ''}
            LLM {cost.llm_tokens_in}/{cost.llm_tokens_out} tokens · telephony {cost.telephony_minutes.toFixed(1)} min
          </p>
        </>
      )}
    </section>
  );
}
