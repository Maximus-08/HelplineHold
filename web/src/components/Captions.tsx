import { useEffect, useLayoutEffect, useRef } from 'react';
import type { CaptionItem } from '../state/callReducer';
import { fmtClock } from '../state/format';
import { Icon } from './Icon';

export function Captions({ items, source }: { items: CaptionItem[]; source: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const card = useRef<HTMLElement>(null);
  const stick = useRef(true);

  // Keep the newest caption on screen: size the list so the card ends at the bottom of the viewport.
  useLayoutEffect(() => {
    const fit = () => {
      const c = card.current;
      const box = ref.current;
      if (!c || !box) return;
      if (window.matchMedia('(max-width: 760px)').matches) {
        box.style.maxHeight = '420px';
        return;
      }
      const top = c.getBoundingClientRect().top + window.scrollY;
      const avail = window.innerHeight - top - 28 - 78; // card padding + header
      const h = Math.max(220, Math.min(560, Math.round(avail)));
      box.style.maxHeight = `${h}px`;
      box.style.minHeight = `${Math.min(h, 220)}px`;
      if (stick.current) box.scrollTop = box.scrollHeight;
    };
    fit();
    window.addEventListener('resize', fit);
    const ro = new ResizeObserver(fit);
    ro.observe(document.documentElement);
    return () => {
      window.removeEventListener('resize', fit);
      ro.disconnect();
    };
  }, []);

  useEffect(() => {
    const el = ref.current;
    if (el && stick.current) el.scrollTop = el.scrollHeight;
  }, [items.length]);

  return (
    <section className="card captions-card" aria-label="Live captions" ref={card}>
      <header className="card-head">
        <h2>Live captions</h2>
        <span className="quiet">{source}</span>
      </header>
      <div
        className="captions"
        ref={ref}
        aria-live="polite"
        onScroll={(e) => {
          const el = e.currentTarget;
          stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 60;
        }}
      >
        {items.length === 0 && <p className="empty">Captions appear here as the helpline speaks.</p>}
        {items.map((c) =>
          c.repeat ? (
            <div key={c.id} className="caption repeat" data-repeat="true">
              <p>
                <span className="spk spk-muted">
                  <Icon name="repeat" size={12} /> IVR <time>{fmtClock(c.t)}</time>
                </span>
                Repeat announcement: skipped, not transcribed
              </p>
            </div>
          ) : (
            <div key={c.id} className={`caption ${c.speaker}`}>
              <p lang={c.lang === 'hi' ? 'hi-Latn' : c.lang}>
                <span className={`spk spk-${c.speaker}`}>
                  {c.speaker === 'agent' ? 'Agent' : 'IVR'} <time>{fmtClock(c.t)}</time>
                </span>
                {c.text}
              </p>
            </div>
          ),
        )}
      </div>
    </section>
  );
}
