import type { StepItem } from '../state/callReducer';

export function Breadcrumb({ steps }: { steps: StepItem[] }) {
  return (
    <section className="card" aria-label="Menu path">
      <header className="card-head">
        <h2>Menu path</h2>
        <span className="quiet">{steps.length === 0 ? 'no keys pressed yet' : `${steps.length} pressed`}</span>
      </header>
      {steps.length === 0 ? (
        <p className="empty">Each menu step will show here: what was said, and the key we pressed.</p>
      ) : (
        <ol className="steps">
          {steps.map((s, i) => (
            <li key={s.id} className={i === steps.length - 1 ? 'latest' : ''}>
              <span className="keycap" aria-label={`pressed ${s.digit}`}>
                {s.digit}
              </span>
              <div className="step-body">
                <strong>{s.optionLabel}</strong>
                <q>{s.promptSnippet}</q>
                {s.reason && <span className="step-why">{s.reason}</span>}
              </div>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
