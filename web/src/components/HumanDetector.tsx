import type { HumanScoreEvent } from '../types/contracts';

const LABEL: Record<HumanScoreEvent['decision'], string> = {
  none: 'No person',
  possible: 'Possible person',
  handoff: 'Person detected',
};

/** Gauge, score and the reasons behind it. */
export function HumanDetector({ human }: { human: HumanScoreEvent | null }) {
  const score = human?.score ?? 0;
  return (
    <section className="card" aria-label="Human detector">
      <header className="card-head">
        <h2>Human detector</h2>
        {human && <span className={`tag tag-${human.decision}`}>{LABEL[human.decision]}</span>}
      </header>
      {!human ? (
        <p className="human-line quiet">Listening for a person. Menu prompts and announcements score zero.</p>
      ) : (
        <>
          <div className="gauge" aria-hidden="true">
            <div className="gauge-fill" style={{ width: `${Math.round(Math.min(1, score) * 100)}%` }} data-decision={human.decision} />
            <span className="gauge-mark" style={{ left: '40%' }} title="possible" />
            <span className="gauge-mark" style={{ left: '70%' }} title="hand off" />
          </div>
          <p className="human-line" data-testid="human-line">
            Score <b>{score.toFixed(2)}</b>
            {human.reasons.length > 0 && <> · {human.reasons.join('; ')}</>}
          </p>
        </>
      )}
    </section>
  );
}
