import { Icon } from './Icon';
import { Keypad } from './Keypad';

export function AuthPanel({
  phrase,
  count,
  onDigit,
  onDone,
}: {
  phrase: string | null;
  count: number;
  onDigit(d: string): void;
  onDone(): void;
}) {
  return (
    <section className="action action-auth" role="alertdialog" aria-labelledby="auth-title" aria-describedby="auth-desc">
      <div className="action-text">
        <h2 id="auth-title">
          <Icon name="lock" size={28} />
          <span>The helpline is asking for your OTP. Only you can enter it.</span>
        </h2>
        <p id="auth-desc">
          We stopped automation{phrase ? ` at “${phrase}”` : ''}. The code you key in goes straight to the call. We never see, store
          or speak it.
        </p>
      </div>
      <Keypad count={count} onDigit={onDigit} captureKeyboard />
      <div className="action-done">
        <button type="button" className="btn btn-primary btn-lg btn-done" onClick={onDone} disabled={false}>
          <Icon name="check" size={22} /> Done
        </button>
        <p className="action-hint">Tap Done once the helpline accepts your code.</p>
      </div>
    </section>
  );
}
