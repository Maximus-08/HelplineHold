import type { TimelineEntry } from '../state/callReducer';
import { fmtClock, stateMeta } from '../state/format';

export function Timeline({ entries }: { entries: TimelineEntry[] }) {
  if (entries.length === 0) return null;
  return (
    <nav className="timeline" aria-label="State timeline">
      <ol>
        {entries.map((e, i) => {
          const meta = stateMeta(e.state);
          return (
            <li key={`${e.state}-${i}`} className={`tl tl-${meta.cls}${i === entries.length - 1 ? ' now' : ''}`} title={e.reason}>
              <span className="tl-dot" />
              <span className="tl-name">{meta.label}</span>
              <span className="tl-time">{fmtClock(e.t)}</span>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
