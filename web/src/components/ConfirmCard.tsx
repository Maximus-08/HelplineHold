import type { Helpline, HelplineNumber, IntentCandidate } from '../types/contracts';
import { fmtDate } from '../state/format';
import { Icon } from './Icon';

export function pickNumber(h: Helpline): HelplineNumber | null {
  return h.numbers.find((n) => n.open_now) ?? h.numbers[0] ?? null;
}

export function ConfirmCard({
  candidate,
  helpline,
  others,
  busy,
  error,
  onCall,
  onCancel,
  onSwitch,
}: {
  candidate: IntentCandidate;
  helpline: Helpline | null;
  others: IntentCandidate[];
  busy: boolean;
  error: string;
  onCall(): void;
  onCancel(): void;
  onSwitch(c: IntentCandidate): void;
}) {
  const number = helpline ? pickNumber(helpline) : null;
  const offHours = number ? !number.open_now : false;
  const ready = !!number;
  return (
    <section className="wrap confirm" aria-label="Confirm the call">
      <p className="confirm-line" data-testid="confirm-line">
        Calling <strong>{candidate.display_name}</strong> about <strong>{candidate.goal_label}</strong>.
      </p>
      {number ? (
        <p className="confirm-source">
          <Icon name="shield" size={20} />
          <span>
            Number from <strong>{number.source_domain}</strong>, verified <strong>{fmtDate(number.verified_on)}</strong>.
          </span>
        </p>
      ) : (
        <p className="confirm-source">Looking up the verified number...</p>
      )}
      {number && (
        <p className={`hours${offHours ? ' hours-off' : ''}`}>
          <Icon name={offHours ? 'alert' : 'info'} size={20} />
          <span>
            {offHours
              ? `Outside the helpline’s hours (${number.hours}). It may not be answered, and a wait could be long. You can still try.`
              : `Open now. Hours: ${number.hours}.`}
          </span>
        </p>
      )}
      {error && (
        <p className="form-error" role="alert">
          <Icon name="alert" size={20} /> {error}
        </p>
      )}
      <div className="confirm-actions">
        <button type="button" className="btn btn-primary btn-xl" onClick={onCall} disabled={busy || !ready} autoFocus>
          <Icon name="phone" size={22} /> {busy ? 'Starting the call...' : 'Call'}
        </button>
        <button type="button" className="btn btn-ghost btn-xl" onClick={onCancel} disabled={busy}>
          Cancel
        </button>
      </div>
      <p className="confirm-note">Nothing is dialled until you tap Call. We never enter an OTP or PIN for you.</p>
      {others.length > 0 && (
        <div className="others">
          <h3>Not this one?</h3>
          <ul>
            {others.slice(0, 2).map((c) => (
              <li key={`${c.helpline_id}:${c.goal}`}>
                <button type="button" className="link-btn" onClick={() => onSwitch(c)} disabled={busy}>
                  {c.display_name}: {c.goal_label}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
