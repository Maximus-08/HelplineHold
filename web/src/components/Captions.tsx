import { useEffect, useLayoutEffect, useRef } from 'react';
import type { CaptionItem } from '../state/callReducer';
import { fmtClock } from '../state/format';
import { Icon } from './Icon';

export function Captions({ items, source }: { items: CaptionItem[]; source: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const card = useRef<HTMLElement>(null);
  const stick = useRef(true);

  // Keep the newest caption on screen: size the list so the panel ends at the bottom of the viewport.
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
      const avail = window.innerHeight - top - 24 - 64; // panel padding + heading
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
    <section className="panel transcript" aria-labelledby="transcript-h" ref={card}>
      <header className="panel-head">
        <h2 id="transcript-h">What the helpline said</h2>
        <span className="panel-aside">{source}</span>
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
        {items.length === 0 && <p className="empty">What the helpline says appears here as it speaks.</p>}
        {items.map((c) =>
          c.repeat ? (
            <p key={c.id} className="caption caption-repeat" data-repeat="true">
              <time>{fmtClock(c.t)}</time>
              <span className="caption-text">
                <Icon name="repeat" size={16} /> Repeated announcement skipped, not transcribed
              </span>
            </p>
          ) : (
            <p key={c.id} className={`caption caption-${c.speaker}`}>
              <time>{fmtClock(c.t)}</time>
              <span className="caption-text" lang={c.lang === 'hi' ? 'hi-Latn' : c.lang}>
                {c.speaker === 'agent' && (
                  <strong className="caption-who">
                    <Icon name="user" size={15} /> Person
                  </strong>
                )}
                {c.text}
              </span>
            </p>
          ),
        )}
      </div>
    </section>
  );
}
