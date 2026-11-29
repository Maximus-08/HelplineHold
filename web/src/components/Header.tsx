import type { ConfigResponse } from '../types/contracts';
import { modeParts } from '../state/format';
import { Icon } from './Icon';

export function ModeBadge({ config }: { config: ConfigResponse | null }) {
  if (!config) return <span className="mode-badge quiet">Checking modes...</span>;
  const p = modeParts(config);
  return (
    <span className="mode-badge" title={`Version ${config.version}${config.demo ? ' · demo mode' : ''}`}>
      <span data-mode="telephony">Telephony: {p.telephony}</span>
      <i aria-hidden="true">·</i>
      <span data-mode="transcripts">Transcripts: {p.transcripts}</span>
      <i aria-hidden="true">·</i>
      <span data-mode="intent">Intent: {p.intent}</span>
      {config.sim_speed > 1 && (
        <>
          <i aria-hidden="true">·</i>
          <span>Sim ×{config.sim_speed}</span>
        </>
      )}
    </span>
  );
}

export function Header({ config, replay }: { config: ConfigResponse | null; replay?: boolean }) {
  return (
    <header className="topbar">
      <div className="brand">
        <span className="brand-mark" aria-hidden="true">
          <Icon name="phone" size={18} />
        </span>
        <h1>Helpline Hold Agent</h1>
        {replay && (
          <span className="replay-pill" title="Canned events, no backend">
            Replay mode
          </span>
        )}
      </div>
      <ModeBadge config={config} />
    </header>
  );
}

export function Footer() {
  return (
    <footer className="footer">
      Simulated helplines for the demo. Not affiliated with any company. Works at http://localhost:8080 in Chrome (microphone needs
      localhost or HTTPS).
    </footer>
  );
}
