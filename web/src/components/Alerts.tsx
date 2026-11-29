import type { AlertItem } from '../state/callReducer';
import type { ServerState } from '../types/contracts';
import { Icon } from './Icon';

const TITLE: Record<AlertItem['kind'], string> = {
  loop: 'Stuck in a menu loop.',
  possible_human: 'Possible person on the line.',
  redial: 'Redialing.',
  cap_warning: 'Time limit warning.',
  no_input: 'No input.',
  off_hours: 'Outside helpline hours.',
  error: 'Problem.',
};

function messageFor(a: AlertItem): string {
  if (a.kind === 'redial' && !/queue/i.test(a.message)) {
    return `${a.message} Redialing puts you at the end of the queue.`;
  }
  return a.message;
}

export function Alerts({
  alerts,
  state,
  onDismiss,
  onTakeOver,
  canTakeOver,
}: {
  alerts: AlertItem[];
  state: ServerState | null;
  onDismiss(id: number): void;
  onTakeOver(): void;
  canTakeOver: boolean;
}) {
  // "possible person" is moot once the call is handed off or over
  const moot = state === 'HANDOFF' || state === 'TAKEOVER' || state === 'ENDED' || state === 'FAILED';
  const visible = alerts.filter((a) => !a.dismissed && !(moot && a.kind === 'possible_human')).slice(-3);
  if (visible.length === 0) return null;
  return (
    <div className="alerts" role="region" aria-label="Alerts">
      {visible.map((a) => (
        <div key={a.id} className={`alert alert-${a.kind}`} role="alert">
          <Icon name={a.kind === 'possible_human' ? 'user' : 'alert'} size={22} />
          <p className="alert-text">
            <strong>{TITLE[a.kind]}</strong> {messageFor(a)}
          </p>
          <div className="alert-actions">
            {a.kind === 'loop' && canTakeOver && (
              <button type="button" className="btn btn-ink" onClick={onTakeOver}>
                Take over
              </button>
            )}
            <button type="button" className="icon-btn" aria-label="Dismiss" onClick={() => onDismiss(a.id)}>
              <Icon name="x" size={18} />
            </button>
          </div>
        </div>
      ))}
    </div>
  );
}
