import { useState } from 'react';
import type { CallSession } from '../hooks/useCallSession';
import { Icon } from './Icon';
import { Keypad } from './Keypad';

/** HANDOFF / TAKEOVER: the user is talking to a person. Mic bridge, mute and keypad. */
export function LivePanel({ session, mode }: { session: CallSession; mode: 'HANDOFF' | 'TAKEOVER' }) {
  const [pad, setPad] = useState(false);
  const { micStatus, micError, micMuted, micLevel } = session;
  const handoff = mode === 'HANDOFF';
  return (
    <section
      className={`action ${handoff ? 'action-hand' : 'action-take'}`}
      aria-label={handoff ? 'Live with an agent' : 'You have the call'}
    >
      <div className="action-text">
        <h2>
          <Icon name={handoff ? 'phone' : 'user'} size={28} />
          <span>{handoff ? 'You’re live with a person' : 'You have the call'}</span>
        </h2>
        <p>
          {handoff
            ? 'We told them an automated assistant is connecting you. Speak now; they can hear you.'
            : 'Automation is off. You are talking to the helpline directly.'}
        </p>
        <div className="mic-row">
          <button
            type="button"
            className={`btn btn-lg ${micMuted ? 'btn-warn' : 'btn-light'}`}
            onClick={session.toggleMicMuted}
            disabled={micStatus !== 'live'}
            aria-pressed={micMuted}
          >
            <Icon name={micMuted ? 'micOff' : 'mic'} size={22} /> {micMuted ? 'Unmute' : 'Mute'}
          </button>
          <div className="level">
            <div className="meter" role="img" aria-label={`Microphone level ${Math.round(micLevel * 100)} percent`}>
              <div className="meter-fill" style={{ width: `${Math.round(micLevel * 100)}%` }} />
            </div>
            <span className="mic-status" role="status">
              {micStatus === 'starting' && 'Starting microphone...'}
              {micStatus === 'live' && (micMuted ? 'Muted' : 'Mic is live')}
              {micStatus === 'idle' && 'Microphone off'}
              {micStatus === 'error' && micError}
            </span>
          </div>
          {micStatus === 'error' && (
            <button type="button" className="btn" onClick={session.retryMic}>
              Retry
            </button>
          )}
          <button type="button" className="btn btn-lg btn-light" onClick={() => setPad((p) => !p)} aria-expanded={pad}>
            <Icon name="keypad" size={22} /> Keypad
          </button>
        </div>
        <p className="action-hint">Use headphones so {handoff ? 'the agent' : 'the helpline'} does not hear an echo of itself.</p>
      </div>
      {pad && (
        <div className="pad-drawer">
          <Keypad count={session.view.userDigitCount} onDigit={session.sendDigit} compact />
        </div>
      )}
    </section>
  );
}
