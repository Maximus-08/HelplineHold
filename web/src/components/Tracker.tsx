import type { CallSession } from '../hooks/useCallSession';
import { isFinalState } from '../state/callReducer';
import { Alerts } from './Alerts';
import { AuthPanel } from './AuthPanel';
import { Breadcrumb } from './Breadcrumb';
import { CallTape } from './CallTape';
import { Captions } from './Captions';
import { CostMeter } from './CostMeter';
import { HumanDetector } from './HumanDetector';
import { Icon } from './Icon';
import { LivePanel } from './LivePanel';
import { StatusField } from './StatusField';

export function Tracker({ session }: { session: CallSession }) {
  const { view } = session;
  const state = view.state;
  const done = isFinalState(state);
  const captionSource = view.modes?.transcripts === 'captions' ? 'Sandbox captions' : 'Live speech-to-text';
  const keypadStates = state === 'AUTH_WALL';
  // while navigating the menu path matters most; once queued, the detector and cost meter do
  const pathFirst = state === null || state === 'DIALING' || state === 'NAVIGATING' || state === 'AUTH_WALL';

  return (
    <div className="tracker">
      {!done && <StatusField session={session} />}

      <div className="wrap tracker-body">
        {!done && session.audioSuspended && session.listenOn && (
          <p className="note note-sound" role="status">
            <Icon name="volumeOff" size={20} /> Tap anywhere to hear the call.
          </p>
        )}

        <CallTape view={view} />

        {!done && (
          <Alerts
            alerts={view.alerts}
            state={state}
            onDismiss={session.dismissAlert}
            onTakeOver={session.takeOver}
            canTakeOver={state !== 'TAKEOVER' && state !== 'HANDOFF'}
          />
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
    </div>
  );
}
