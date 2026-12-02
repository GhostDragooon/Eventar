'use client';

import { useEffect, useRef, useState } from 'react';
import { isValidRegistrationCode } from '@/lib/registrationCode';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/Dialog';
import { shake } from '@/lib/motion/shake';

/**
 * Check-in entry (E.4). Two peer actions — scan a badge, or type the code —
 * each a button that opens a popup. Scan opens the camera panel the parent
 * owns; the code path opens a dialog here.
 *
 * The code dialog's behaviour follows the OTP reference Ivan supplied:
 *   - it submits at the 6th character, so a receptionist working a queue never
 *     has to reach for a confirm button. Older 4-character codes are still
 *     accepted, from the Check in button or Enter: sending at 4 would cut every
 *     6-character code short (Ivan, 2026-11-26);
 *   - a rejected code re-selects the field so the next attempt overwrites it,
 *     and states the reason in an assertive live region;
 *   - a success swaps the icon and moves focus to Done, so the operator can
 *     dismiss and carry on from the keyboard.
 */

type SubmitResult = { ok: true; name: string } | { error: string };
type CodeState =
  | { kind: 'idle' }
  | { kind: 'submitting' }
  | { kind: 'ok'; name: string }
  | { kind: 'error'; message: string };

export function ScanAndManual({
  onScanClick,
  onManualSubmit,
  closedMessage = null,
  walkIn,
}: {
  onScanClick: () => void;
  onManualSubmit: (code: string) => Promise<SubmitResult>;
  /**
   * Why check-in is closed right now (DB-02: outside [start - 60 min, end] the server refuses), or null when
   * it is open. Both entry buttons are disabled with this reason shown, so the desk never invites a scan the
   * server will refuse.
   */
  closedMessage?: string | null;
  /** The third door action. Disabled by role only: the walk-in dialog handles the time window itself. */
  walkIn?: { onClick: () => void; disabled: boolean };
}) {
  const [codeOpen, setCodeOpen] = useState(false);

  return (
    <>
      {/* Mounted whether check-in is open or not, so assistive tech announces the CHANGE when the window opens or
          closes (a region that mounts with its text is not announced). Open: screen-reader-only text. */}
      <p
        role="status"
        id="checkin-closed-note"
        className={closedMessage ? 'mb-sm font-body-md text-body-md text-on-surface-variant' : 'sr-only'}
      >
        {closedMessage ?? 'Check-in is open.'}
      </p>
      <div className={`grid grid-cols-1 gap-grid-gutter ${walkIn ? 'sm:grid-cols-3' : 'sm:grid-cols-2'}`}>
        <Button
          type="button"
          size="door"
          onClick={onScanClick}
          disabled={closedMessage != null}
          aria-describedby={closedMessage ? 'checkin-closed-note' : undefined}
          className="w-full gap-sm text-body-lg font-semibold"
        >
          <span className="material-symbols-outlined text-[calc(1.375rem*var(--text-scale))]" aria-hidden>
            qr_code_scanner
          </span>
          Scan badge
        </Button>

        <Button
          type="button"
          size="door"
          variant="outline"
          onClick={() => setCodeOpen(true)}
          disabled={closedMessage != null}
          aria-describedby={closedMessage ? 'checkin-closed-note' : undefined}
          className="w-full gap-sm text-body-lg font-semibold"
        >
          <span className="material-symbols-outlined text-[calc(1.375rem*var(--text-scale))]" aria-hidden>
            keyboard
          </span>
          Enter code
        </Button>

        {walkIn && (
          <Button
            type="button"
            size="door"
            variant="outline"
            onClick={walkIn.onClick}
            disabled={walkIn.disabled}
            aria-describedby={walkIn.disabled ? 'checkin-closed-note' : undefined}
            className="w-full gap-sm text-body-lg font-semibold"
          >
            <span className="material-symbols-outlined text-[calc(1.375rem*var(--text-scale))]" aria-hidden>
              person_add
            </span>
            Walk-in
          </Button>
        )}
      </div>

      {/* Mounted only while open, so each opening starts from fresh state.
          A dialog that reopens holding the previous attendee's code — or
          their success message — is how the wrong person gets checked in.
          Mounting is the reset; an effect doing it would be a synchronous
          setState in an effect (the DatePicker/TimePicker15 convention). */}
      {codeOpen && <ManualCodeDialog onOpenChange={setCodeOpen} onSubmit={onManualSubmit} />}
    </>
  );
}

function ManualCodeDialog({
  onOpenChange,
  onSubmit,
}: {
  onOpenChange: (open: boolean) => void;
  onSubmit: (code: string) => Promise<SubmitResult>;
}) {
  const [value, setValue] = useState('');
  const [state, setState] = useState<CodeState>({ kind: 'idle' });
  const inputRef = useRef<HTMLInputElement>(null);
  const doneRef = useRef<HTMLButtonElement>(null);
  const errorRef = useRef<HTMLParagraphElement>(null);

  useEffect(() => {
    if (state.kind === 'ok') doneRef.current?.focus();
    // Selecting must happen AFTER the error state renders: during submit the
    // input is disabled, and select() on a disabled input is a silent no-op —
    // which left the rejected code in place and made the next attempt append
    // to it (WK-ZZZZZZWK-ADAWNG). Caught by driving the real dialog.
    if (state.kind === 'error') {
      inputRef.current?.focus();
      inputRef.current?.select();
      shake(errorRef.current);
    }
  }, [state.kind]);

  async function submit(code: string) {
    setState({ kind: 'submitting' });
    const res = await onSubmit(code);
    if ('error' in res) {
      // Select (not clear) rather than clear: the operator sees what was
      // rejected, and typing overwrites it in one motion. The selection is
      // applied in the effect above, once the field is enabled again.
      setState({ kind: 'error', message: res.error });
      return;
    }
    setState({ kind: 'ok', name: res.name });
    setValue('');
  }

  // The characters of the code itself, without the older `WK-` prefix.
  const typed = value.trim().replace(/^WK-/, '').length;
  const sendable = isValidRegistrationCode(value.trim());

  function handleChange(raw: string) {
    const next = raw.toUpperCase();
    setValue(next);
    if (state.kind === 'error') setState({ kind: 'idle' });

    // Auto-submit only at full length (6): a 4-character code is also well-formed, and may be half of a new one.
    const code = next.trim();
    if (isValidRegistrationCode(code) && code.replace(/^WK-/, '').length === 6) void submit(code);
  }

  const submitting = state.kind === 'submitting';

  return (
    <Dialog
      open
      onOpenChange={onOpenChange}
      title={state.kind === 'ok' ? 'Checked in' : 'Enter code'}
      labelledById="manual-code-title"
      description={
        state.kind === 'ok' ? (
          <span>
            <strong>{state.name}</strong> is checked in.
          </span>
        ) : (
          <span>
            Type the attendee’s code. It checks them in at the 6th character.
          </span>
        )
      }
      footer={
        state.kind === 'ok' ? (
          <Button ref={doneRef} type="button" onClick={() => onOpenChange(false)}>
            Done
          </Button>
        ) : undefined
      }
    >
      <div className="flex flex-col items-center gap-md">
        <div
          aria-hidden
          className={
            'grid size-12 shrink-0 place-items-center rounded-full ' +
            (state.kind === 'ok'
              ? 'bg-success-container text-on-success-container'
              : state.kind === 'error'
                ? 'bg-error-container text-on-error-container'
                : 'bg-surface-container text-on-surface-variant')
          }
        >
          <span className="icon-swap">
            <span className="material-symbols-outlined" aria-hidden data-state={state.kind !== 'ok' && state.kind !== 'error' ? 'in' : 'out'}>keyboard</span>
            <span className="material-symbols-outlined" aria-hidden data-fill="1" data-state={state.kind === 'ok' ? 'in' : 'out'}>check_circle</span>
            <span className="material-symbols-outlined" aria-hidden data-state={state.kind === 'error' ? 'in' : 'out'}>error</span>
          </span>
        </div>

        {state.kind !== 'ok' && (
          <form
            className="flex w-full flex-col items-center gap-md"
            onSubmit={(e) => {
              e.preventDefault();
              if (sendable && !submitting) void submit(value.trim());
            }}
          >
            <label htmlFor="manual-code-input" className="sr-only">
              Registration code
            </label>
            <input
              id="manual-code-input"
              ref={inputRef}
              type="text"
              value={value}
              onChange={(e) => handleChange(e.target.value)}
              disabled={submitting}
              placeholder="XXXXXX"
              autoComplete="off"
              spellCheck={false}
              aria-invalid={state.kind === 'error' || undefined}
              aria-describedby={state.kind === 'error' ? 'manual-code-error' : 'manual-code-hint'}
              className={
                'w-full rounded-lg border-2 bg-surface-container-lowest px-md py-sm text-center font-mono text-headline-lg uppercase tracking-[0.16em] text-on-surface outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-solid focus-visible:outline-ring disabled:opacity-50 ' +
                (state.kind === 'error' ? 'border-error' : 'border-outline-variant')
              }
            />

            {state.kind === 'error' ? (
              <p
                id="manual-code-error"
                ref={errorRef}
                role="alert"
                className="text-center font-body-md text-body-md text-error"
              >
                {state.message}
              </p>
            ) : (
              <p
                id="manual-code-hint"
                className="text-center font-label-md text-label-md text-on-surface-variant"
              >
                {submitting
                  ? 'Checking in…'
                  : typed > 0 && typed < 6
                    ? `${typed} of 6 typed. Older 4-character code: press Check in.`
                    : '6 characters (no 0, O, 1, I, or L).'}
              </p>
            )}
            <Button type="submit" disabled={!sendable || submitting}>
              Check in
            </Button>
          </form>
        )}
      </div>
    </Dialog>
  );
}
