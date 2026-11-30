import { useRef } from 'react';
import { useSpeechRecognition } from '../hooks/useSpeechRecognition';
import { Icon } from './Icon';

export const EXAMPLES = [
  'Mujhe airline se refund ka status pata karna hai',
  'Mera PF transfer atka hua hai',
  'Credit card par galat charge laga hai, shikayat karni hai',
];

interface Props {
  text: string;
  onText(t: string): void;
  onSubmit(): void;
  busy: boolean;
  error: string;
  notice: string;
}

export function Intake({ text, onText, onSubmit, busy, error, notice }: Props) {
  const area = useRef<HTMLTextAreaElement>(null);
  const textRef = useRef(text);
  textRef.current = text;

  const voice = useSpeechRecognition({
    getText: () => textRef.current,
    setText: onText,
  });

  const listening = voice.status !== 'idle';
  const canSubmit = text.trim().length > 0 && !busy;

  return (
    // No permission prompt here: a notification prompt in the same gesture as the mic tap would
    // block speech recognition. UserApp asks on Find helpline / Call instead.
    <section className="wrap intake" aria-label="Tell us what you need">
      <h2 className="intake-title" id="intake-q">
        What do you need help with?
      </h2>
      <p className="intake-sub">
        Say it in Hindi or English, or type it. We find the verified helpline, press through the menus and wait on hold. You join
        when a person answers.
      </p>

      <div className="intake-row">
        <textarea
          ref={area}
          className="intake-box"
          value={text}
          rows={3}
          placeholder="For example: Mujhe airline se refund ka status pata karna hai"
          aria-label="Your request"
          onChange={(e) => {
            if (voice.status !== 'idle') voice.stop();
            onText(e.target.value);
          }}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault();
              if (canSubmit) {
                voice.stop();
                onSubmit();
              }
            }
          }}
          disabled={busy}
        />
        <div className="mic-col">
          {voice.available ? (
            <button
              type="button"
              className={`mic-btn${listening ? ' listening' : ''}`}
              onClick={voice.toggle}
              aria-pressed={listening}
              aria-label={listening ? 'Stop listening' : 'Speak your request'}
              disabled={busy}
            >
              <Icon name="mic" size={34} />
            </button>
          ) : (
            <p className="voice-unavailable" role="note">
              {voice.unavailableMessage}
            </p>
          )}
          {voice.available && (
            <span className="mic-caption" role="status">
              {voice.status === 'starting' && 'Starting...'}
              {voice.status === 'listening' && 'Listening. Tap the mic when you’re done'}
              {voice.status === 'idle' && (voice.hint || 'Tap to speak')}
            </span>
          )}
        </div>
      </div>

      {notice && (
        <p className="note" role="status">
          <Icon name="info" size={20} /> {notice}
        </p>
      )}
      {error && (
        <p className="form-error" role="alert">
          <Icon name="alert" size={20} /> {error}
        </p>
      )}

      <div className="intake-actions">
        <button
          type="button"
          className="btn btn-primary btn-xl"
          onClick={() => {
            voice.stop();
            onSubmit();
          }}
          disabled={!canSubmit}
        >
          {busy ? 'Finding the helpline...' : 'Find helpline'}
        </button>
      </div>

      <div className="intake-more">
        <section className="examples" aria-labelledby="examples-h">
          <h3 id="examples-h">Or start from an example</h3>
          <ul aria-label="Examples">
            {EXAMPLES.map((ex) => (
              <li key={ex}>
                <button
                  type="button"
                  className="example"
                  onClick={() => {
                    voice.stop();
                    onText(ex);
                    area.current?.focus();
                  }}
                  disabled={busy}
                >
                  {ex}
                </button>
              </li>
            ))}
          </ul>
        </section>

        <ul className="promises" aria-label="How we handle your call">
          <li>
            <Icon name="shield" size={22} /> We only dial numbers from a verified directory.
          </li>
          <li>
            <Icon name="lock" size={22} /> We never enter your OTP, PIN or card number. You do.
          </li>
          <li>
            <Icon name="user" size={22} /> Take over or hang up with one tap, any time.
          </li>
        </ul>
      </div>
    </section>
  );
}
