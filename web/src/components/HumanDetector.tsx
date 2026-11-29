import type { HumanScoreEvent } from '../types/contracts';

const WORD: Record<HumanScoreEvent['decision'], string> = {
  none: 'Not yet',
  possible: 'Maybe',
  handoff: 'Yes',
};

/** Meter with the two thresholds marked, a one-word answer, and the reasons behind the score. */
export function HumanDetector({ human }: { human: HumanScoreEvent | null }) {
  const score = human?.score ?? 0;
  const pct = Math.round(Math.min(1, Math.max(0, score)) * 100);
  const decision = human?.decision ?? 'none';
  return (
    <section className="panel" aria-labelledby="human-h">
      <header className="panel-head">
        <h2 id="human-h">Is a person on the line?</h2>
        <span className={`answer answer-${decision}`}>{WORD[decision]}</span>
      </header>
      <div className="hmeter" aria-hidden="true">
        <div className="hmeter-track">
          <div className="hmeter-fill" style={{ width: `${pct}%` }} data-decision={decision} />
          <span className="hmeter-mark" style={{ left: '40%' }} />
          <span className="hmeter-mark" style={{ left: '70%' }} />
        </div>
        <div className="hmeter-labels">
          <span style={{ left: '40%' }}>0.4 maybe</span>
          <span style={{ left: '70%' }}>0.7 hand over</span>
        </div>
      </div>
      {!human ? (
        <p className="human-line quiet">Listening for a person. Menu prompts and announcements score zero.</p>
      ) : (
        <>
          <p className="human-line" data-testid="human-line">
            Score <b>{score.toFixed(2)}</b>
          </p>
          {human.reasons.length > 0 && (
            <ul className="reasons">
              {human.reasons.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          )}
        </>
      )}
    </section>
  );
}
