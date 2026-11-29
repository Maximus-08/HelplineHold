import { useEffect, useRef } from 'react';

const KEYS = ['1', '2', '3', '4', '5', '6', '7', '8', '9', '*', '0', '#'];
// the letters printed under a phone dialer's digits; decoration only, never part of the key's name
const LETTERS: Record<string, string> = { '2': 'ABC', '3': 'DEF', '4': 'GHI', '5': 'JKL', '6': 'MNO', '7': 'PQRS', '8': 'TUV', '9': 'WXYZ', '0': '+' };

interface Props {
  /** Number of digits sent so far. Only a count is ever kept. */
  count: number;
  onDigit(d: string): void;
  /** Also accept physical keyboard digits while this keypad is on screen. */
  captureKeyboard?: boolean;
  compact?: boolean;
}

/**
 * Masked keypad (WEB-4). A tapped or typed digit goes straight to `onDigit` (one WS message)
 * and is forgotten: no React state, ref, text field or DOM text ever holds it. The display
 * shows dots for the *count* only. Nothing here writes to the console.
 */
export function Keypad({ count, onDigit, captureKeyboard = true, compact }: Props) {
  const cb = useRef(onDigit);
  cb.current = onDigit;

  useEffect(() => {
    if (!captureKeyboard) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const el = e.target as HTMLElement | null;
      if (el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.isContentEditable)) return;
      if (e.key.length === 1 && /[0-9*#]/.test(e.key)) {
        e.preventDefault();
        cb.current(e.key);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [captureKeyboard]);

  const dots = Math.min(count, 24);
  return (
    <div className={`keypad${compact ? ' compact' : ''}`}>
      <div className="keypad-display" role="status" aria-label={`${count} digits entered, hidden`}>
        {count === 0 ? (
          <span className="keypad-placeholder">Type or tap the code</span>
        ) : (
          <span className="keypad-dots" aria-hidden="true">
            {Array.from({ length: dots }, (_, i) => (
              <i key={i} />
            ))}
          </span>
        )}
      </div>
      <div className="keypad-grid">
        {KEYS.map((k) => (
          <button
            key={k}
            type="button"
            className="key"
            // Keys never take focus, so a later Enter/Space cannot "click" the last key again
            // (the physical-keyboard handler above already sends typed digits once). Focus also
            // leaves any other button (e.g. the Keypad toggle), so Enter does nothing at all.
            tabIndex={-1}
            onMouseDown={(e) => {
              e.preventDefault();
              (document.activeElement as HTMLElement | null)?.blur?.();
            }}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') e.preventDefault();
            }}
            onClick={() => cb.current(k)}
            aria-label={`Key ${k === '*' ? 'star' : k === '#' ? 'hash' : k}`}
          >
            <span className="key-digit">{k}</span>
            {!compact && <span className="key-letters">{LETTERS[k] ?? ''}</span>}
          </button>
        ))}
      </div>
    </div>
  );
}
