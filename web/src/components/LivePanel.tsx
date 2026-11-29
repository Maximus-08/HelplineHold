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
    <section className={`banner ${handoff ? 'banner-hand' : 'banner-take'}`} aria-label={handoff ? 'Live with an agent' : 'You have the call'}>
      <div className="banner-main">
        <div className="banner-icon">
          <Icon name={handoff ? 'phone' : 'user'} size={30} />
        </div>
        <div className="banner-body">
          <h2>{handoff ? "You're live with an agent" : 'You have the call'}</h2>
          <p>
            {handoff
              ? 'We told them an automated assistant is connecting you. Speak now; they can hear you.'
              : 'Automation is off. You are talking to the helpline directly.'}
          </p>
          <div className="mic-row">
            <button
              type="button"
              className={`btn ${micMuted ? 'btn-warn' : 'btn-light'}`}
              onClick={session.toggleMicMuted}
              disabled={micStatus !== 'live'}
              aria-pressed={micMuted}
            >
              <Icon name={micMuted ? 'micOff' : 'mic'} size={20} /> {micMuted ? 'Unmute' : 'Mute'}
            </button>
            <div className="meter" role="img" aria-label={`Microphone level ${Math.round(micLevel * 100)} percent`}>
              <div className="meter-fill" style={{ width: `${Math.round(micLevel * 100)}%` }} />
            </div>
            <span className="mic-status" role="status">
              {micStatus === 'starting' && 'Starting microphone...'}
              {micStatus === 'live' && (micMuted ? 'Muted' : 'Mic is live')}
              {micStatus === 'idle' && 'Microphone off'}
              {micStatus === 'error' && micError}
            </span>
            {micStatus === 'error' && (
              <button type="button" className="btn btn-small" onClick={session.retryMic}>
                Retry
              </button>
            )}
            <button type="button" className="btn btn-light" onClick={() => setPad((p) => !p)} aria-expanded={pad}>
              <Icon name="keypad" size={20} /> Keypad
            </button>
          </div>
          <p className="banner-hint">Use headphones so {handoff ? 'the agent' : 'the helpline'} does not hear an echo of itself.</p>
        </div>
      </div>
      {pad && (
        <div className="pad-drawer">
          <Keypad count={session.view.userDigitCount} onDigit={session.sendDigit} compact />
        </div>
      )}
    </section>
  );
}
