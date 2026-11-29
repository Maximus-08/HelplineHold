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
    <section className="card confirm" aria-label="Confirm the call">
      <p className="eyebrow">Confirm</p>
      <p className="confirm-line" data-testid="confirm-line">
        Calling <strong>{candidate.display_name}</strong> about <strong>{candidate.goal_label}</strong>.
      </p>
      {number ? (
        <p className="confirm-source">
          Number from <strong>{number.source_domain}</strong>, verified <strong>{fmtDate(number.verified_on)}</strong>.
        </p>
      ) : (
        <p className="confirm-source">Looking up the verified number...</p>
      )}
      {number && (
        <p className={`hours${offHours ? ' hours-off' : ''}`}>
          <Icon name={offHours ? 'alert' : 'info'} size={18} />
          {offHours
            ? `Outside the helpline's hours (${number.hours}). It may not be answered, and a wait could be long. You can still try.`
            : `Open now · hours ${number.hours}`}
        </p>
      )}
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <div className="confirm-actions">
        <button type="button" className="btn btn-primary btn-lg" onClick={onCall} disabled={busy || !ready} autoFocus>
          <Icon name="phone" size={20} /> {busy ? 'Starting the call...' : 'Call'}
        </button>
        <button type="button" className="btn btn-ghost btn-lg" onClick={onCancel} disabled={busy}>
          Cancel
        </button>
      </div>
      <p className="quiet confirm-note">Nothing is dialed until you tap Call. We never enter an OTP or PIN for you.</p>
      {others.length > 0 && (
        <div className="others">
          <span className="quiet">Not this one?</span>
          {others.slice(0, 2).map((c) => (
            <button key={`${c.helpline_id}:${c.goal}`} type="button" className="link-btn" onClick={() => onSwitch(c)} disabled={busy}>
              {c.display_name}: {c.goal_label}
            </button>
          ))}
        </div>
      )}
    </section>
  );
}
