import type { CallSession } from '../hooks/useCallSession';
import type { CallView } from '../state/callReducer';
import { isFinalState } from '../state/callReducer';
import { fmtClock } from '../state/format';
import { Icon } from './Icon';
import { authWord, stateWords } from './stateWords';

function plural(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`;
}

/** The one-line explanation under the state word: the blurb plus the numbers that matter now. */
function explain(view: CallView): string {
  const w = stateWords(view.state);
  const parts = [w.blurb];
  const held = view.holdWaitS !== null;
  const demo = view.modes?.demo ? ' (shortened for demo)' : '';
  const repeats = view.repeats > 0 ? ` ${plural(view.repeats, 'repeated announcement')} skipped.` : '';
  if (view.state === 'NAVIGATING' && view.steps.length > 0) {
    parts.push(`${plural(view.steps.length, 'key')} pressed so far.`);
  }
  if (view.state === 'HOLD') {
    const queue = view.queuePosition !== null ? ` You are number ${view.queuePosition} in the queue.` : '';
    parts.push(held ? `On hold ${fmtClock(view.holdWaitS)}${demo}.${repeats}${queue}` : `${repeats}${queue}`.trim());
  }
  if ((view.state === 'HANDOFF' || view.state === 'TAKEOVER') && held) {
    parts.push(`We waited ${fmtClock(view.holdWaitS)} on hold${demo}.${repeats}`);
  }
  return parts.filter(Boolean).join(' ');
}

/** Full-bleed band coloured by state: who, the state word, one line of why, the clock and the controls. */
export function StatusField({ session }: { session: CallSession }) {
  const { view } = session;
  const state = view.state;
  const w = stateWords(state);
  const word = state === 'AUTH_WALL' ? authWord(view.auth?.phrase) : w.word;
  const done = isFinalState(state);
  const live = state === 'TAKEOVER' || state === 'HANDOFF';
  return (
    <section className={`field field-${w.field}`} data-state={state ?? 'CONNECTING'} aria-label="Call status">
      <div className="wrap field-in">
        <p className="field-who">
          <strong>{view.helplineName || 'Connecting...'}</strong>
          {view.goalLabel && <span>{view.goalLabel}</span>}
        </p>
        <h2 className="field-word">
          <span role="status">{word}</span>
        </h2>
        <div className="field-say">
          <p>{explain(view)}</p>
          {!done && view.conn !== 'open' && (
            <p className="field-conn" role="status">
              {view.conn === 'reconnecting' ? 'Connection lost. Reconnecting and catching up...' : 'Connecting...'}
            </p>
          )}
        </div>
        <p className="field-clock">
          <span className="clock" aria-hidden="true">
            {fmtClock(view.lastT)}
          </span>
          <span className="sr-only">Call time {fmtClock(view.lastT)}</span>
          <span className="clock-label" aria-hidden="true">
            call time
          </span>
        </p>
        <div className="field-actions">
          <button
            type="button"
            className={`fbtn${session.listenOn ? '' : ' fbtn-ghost'}`}
            onClick={session.toggleListen}
            aria-pressed={session.listenOn}
            title="Hear the call: menu prompts, tones, hold music and the agent"
          >
            <Icon name={session.listenOn ? 'volume' : 'volumeOff'} size={20} />
            Listen in {session.listenOn ? 'on' : 'off'}
          </button>
          <button
            type="button"
            className="fbtn"
            onClick={session.takeOver}
            disabled={live}
            title="Take the call yourself. Automation stops."
          >
            <Icon name="user" size={20} /> Take over
          </button>
          <button type="button" className="fbtn fbtn-end" onClick={session.hangUp} disabled={session.hangingUp}>
            <Icon name="hangup" size={20} /> {session.hangingUp ? 'Hanging up...' : 'Hang up'}
          </button>
        </div>
      </div>
    </section>
  );
}
