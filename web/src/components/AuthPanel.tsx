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
    <section className="banner banner-auth" role="alertdialog" aria-labelledby="auth-title">
      <div className="banner-main">
        <div className="banner-icon">
          <Icon name="lock" size={30} />
        </div>
        <div>
          <h2 id="auth-title">The helpline is asking for your OTP. Only you can enter it.</h2>
          <p>
            We stopped automation{phrase ? ` at "${phrase}"` : ''}. The code you key in goes straight to the call. We never see,
            store or speak it.
          </p>
          <button type="button" className="btn btn-primary btn-lg" onClick={onDone} disabled={false}>
            <Icon name="check" size={20} /> Done
          </button>
          <p className="banner-hint">Tap Done once the helpline accepts your code.</p>
        </div>
      </div>
      <Keypad count={count} onDigit={onDigit} captureKeyboard />
    </section>
  );
}
