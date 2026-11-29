import type { ConfigResponse } from '../types/contracts';

/** Plain-language honesty tags from the server's mode config: what is real and what is not. */
export function honestyTags(c: ConfigResponse): string[] {
  const tel =
    c.telephony === 'mock' ? 'Simulated phone line' : c.telephony === 'live' ? 'Live phone line' : `Phone line: ${c.telephony}`;
  const tr =
    c.transcripts === 'captions'
      ? 'Sandbox captions'
      : c.transcripts === 'live_stt' || c.transcripts === 'live'
        ? 'Live speech-to-text'
        : `Transcripts: ${c.transcripts}`;
  const intent = c.intent === 'rules' ? 'Rule-based intent' : c.intent === 'llm' ? 'LLM intent' : `Intent: ${c.intent}`;
  const tags = [tel, tr, intent];
  if (c.sim_speed > 1) tags.push(`Running ${c.sim_speed}× faster`);
  return tags;
}

export function ModeBadge({ config }: { config: ConfigResponse | null }) {
  if (!config) return <p className="mode-badge mode-wait">Checking modes...</p>;
  return (
    <ul className="mode-badge" aria-label="What is simulated" title={`Version ${config.version}${config.demo ? ', demo mode' : ''}`}>
      {honestyTags(config).map((t) => (
        <li key={t}>{t}</li>
      ))}
    </ul>
  );
}

export function Header({ config, replay }: { config: ConfigResponse | null; replay?: boolean }) {
  return (
    <header className="topbar">
      <div className="topbar-in">
        <div className="brand">
          <h1>Helpline Hold Agent</h1>
          {replay && (
            <span className="replay-tag" title="Canned events, no backend">
              Replay, no backend
            </span>
          )}
        </div>
        <ModeBadge config={config} />
      </div>
    </header>
  );
}

export function Footer() {
  return (
    <footer className="footer">
      <p>
        Simulated helplines for the demo. Not affiliated with any company. Works at http://localhost:8080 in Chrome (the microphone
        needs localhost or HTTPS).
      </p>
    </footer>
  );
}
