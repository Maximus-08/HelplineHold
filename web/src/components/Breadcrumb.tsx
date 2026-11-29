import type { StepItem } from '../state/callReducer';

export function Breadcrumb({ steps }: { steps: StepItem[] }) {
  return (
    <section className="panel" aria-labelledby="keys-h">
      <header className="panel-head">
        <h2 id="keys-h">Keys pressed for you</h2>
        {steps.length > 0 && <span className="panel-aside">{steps.length} so far</span>}
      </header>
      {steps.length === 0 ? (
        <p className="empty">Each key we press in the phone menu shows here, with the option it chose.</p>
      ) : (
        <ol className="steps">
          {steps.map((s) => (
            <li key={s.id}>
              <span className="keycap" aria-label={`pressed ${s.digit}`}>
                {s.digit}
              </span>
              <span className="step-body">
                <strong>{s.optionLabel}</strong>
                {s.reason && <span className="step-why">{s.reason}</span>}
              </span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
