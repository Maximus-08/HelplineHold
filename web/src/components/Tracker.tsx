import type { CallSession } from '../hooks/useCallSession';
import { isFinalState } from '../state/callReducer';
import { Alerts } from './Alerts';
import { AuthPanel } from './AuthPanel';
import { Breadcrumb } from './Breadcrumb';
import { Captions } from './Captions';
import { CostMeter } from './CostMeter';
import { HumanDetector } from './HumanDetector';
import { Icon } from './Icon';
import { LivePanel } from './LivePanel';
import { StateCard } from './StateCard';

export function Tracker({ session }: { session: CallSession }) {
  const { view } = session;
  const state = view.state;
  const done = isFinalState(state);
  const captionSource = view.modes?.transcripts === 'captions' ? 'sandbox captions' : 'live speech-to-text';
  const keypadStates = state === 'AUTH_WALL';
  // while navigating the menu path matters most; once queued, the detector and cost meter do
  const pathFirst = state === null || state === 'DIALING' || state === 'NAVIGATING' || state === 'AUTH_WALL';

  return (
    <div className="tracker">
      {!done && (
        <>
          <div className="callbar">
            <div className="callbar-title">
              <strong>{view.helplineName || 'Connecting...'}</strong>
              <span>{view.goalLabel}</span>
            </div>
            <div className="callbar-actions">
              <button
                type="button"
                className={`btn btn-light${session.listenOn ? ' on' : ''}`}
                onClick={session.toggleListen}
                aria-pressed={session.listenOn}
                title="Hear the call: menu prompts, tones, hold music and the agent"
              >
                <Icon name={session.listenOn ? 'volume' : 'volumeOff'} size={20} />
                Listen in {session.listenOn ? 'on' : 'off'}
              </button>
              <button
                type="button"
                className="btn btn-take"
                onClick={session.takeOver}
                disabled={state === 'TAKEOVER' || state === 'HANDOFF'}
                title="Take the call yourself. Automation stops."
              >
                <Icon name="user" size={20} /> Take over
              </button>
              <button type="button" className="btn btn-danger" onClick={session.hangUp} disabled={session.hangingUp}>
                <Icon name="hangup" size={20} /> {session.hangingUp ? 'Hanging up...' : 'Hang up'}
              </button>
            </div>
          </div>

          {session.audioSuspended && session.listenOn && (
            <p className="sound-banner" role="status">
              <Icon name="volumeOff" size={20} /> Tap anywhere to hear the call.
            </p>
          )}

          <StateCard view={view} />

          <Alerts
            alerts={view.alerts}
            state={state}
            onDismiss={session.dismissAlert}
            onTakeOver={session.takeOver}
            canTakeOver={state !== 'TAKEOVER' && state !== 'HANDOFF'}
          />
        </>
      )}

      {keypadStates && (
        <AuthPanel
          phrase={view.auth?.phrase ?? null}
          count={view.userDigitCount}
          onDigit={session.sendDigit}
          onDone={session.authDone}
        />
      )}
      {state === 'HANDOFF' && <LivePanel session={session} mode="HANDOFF" />}
      {state === 'TAKEOVER' && <LivePanel session={session} mode="TAKEOVER" />}

      <div className="grid">
        <Captions items={view.captions} source={captionSource} />
        <div className="side">
          <div style={{ order: pathFirst ? 0 : 3 }}>
            <Breadcrumb steps={view.steps} />
          </div>
          <div style={{ order: pathFirst ? 2 : 1 }}>
            <HumanDetector human={view.human} />
          </div>
          <div style={{ order: pathFirst ? 1 : 2 }}>
            <CostMeter cost={view.cost} />
          </div>
        </div>
      </div>
    </div>
  );
}
