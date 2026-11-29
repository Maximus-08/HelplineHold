import type { Helpline, IntentCandidate } from '../types/contracts';
import { Icon } from './Icon';

/**
 * Shown when the intent parser was not sure (needs_pick). With candidates: the top 3.
 * With none ("hello"): every helpline in the directory with its goals. Never dials by itself.
 */
export function PickList({
  candidates,
  helplines,
  onPick,
  onBack,
}: {
  candidates: IntentCandidate[];
  helplines: Helpline[] | null;
  onPick(c: IntentCandidate): void;
  onBack(): void;
}) {
  if (candidates.length === 0) {
    return (
      <section className="card pick" aria-label="Choose a helpline">
        <h2 className="intake-title">I couldn't tell which helpline you need</h2>
        <p className="intake-sub">Pick one below, or go back and describe the problem in a few words.</p>
        {!helplines ? (
          <p className="form-error" role="alert">
            The helpline list could not be loaded. Please go back and try again.
          </p>
        ) : (
          <div className="browse">
            {helplines.map((h) => (
              <div key={h.id} className="browse-group">
                <h3>{h.display_name}</h3>
                <div className="browse-goals">
                  {h.goals.map((g) => (
                    <button
                      key={g.id}
                      type="button"
                      className="pick-item browse-goal"
                      onClick={() =>
                        onPick({
                          helpline_id: h.id,
                          display_name: h.display_name,
                          goal: g.id,
                          goal_label: g.label,
                          confidence: 0,
                        })
                      }
                    >
                      <span className="pick-goal">{g.label}</span>
                      <Icon name="arrow" size={18} />
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
        <button type="button" className="btn btn-ghost" onClick={onBack}>
          Back, rephrase
        </button>
      </section>
    );
  }
  return (
    <section className="card pick" aria-label="Choose a helpline">
      <h2 className="intake-title">Which one did you mean?</h2>
      <p className="intake-sub">We were not sure, so we will not guess. Pick the closest match, or go back and rephrase.</p>
      <ul className="pick-list">
        {candidates.slice(0, 3).map((c) => (
          <li key={`${c.helpline_id}:${c.goal}`}>
            <button type="button" className="pick-item" onClick={() => onPick(c)}>
              <span className="pick-name">{c.display_name}</span>
              <span className="pick-goal">{c.goal_label}</span>
              <span className="pick-conf">{Math.round(c.confidence * 100)}% match</span>
              <Icon name="arrow" size={20} />
            </button>
          </li>
        ))}
      </ul>
      <button type="button" className="btn btn-ghost" onClick={onBack}>
        Back, rephrase
      </button>
    </section>
  );
}
