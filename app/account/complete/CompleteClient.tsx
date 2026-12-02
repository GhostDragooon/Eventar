'use client';

// Guided account-completion flow. Style oracle: AccountClient.tsx /
// ProfileClient.tsx (SectionCard/FieldGroup, status banner pattern,
// useTransition per action). Reuses the SAME server actions those pages
// call — no new RPCs, no new definer functions. See page.tsx for the
// design-pipeline rationale.
//
// Plan: docs/plans/2026-09-16-practitioner-account-creation-plan.md Phase 5.

import { useEffect, useState, useTransition } from 'react';
import { useRouter } from 'next/navigation';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { supabaseBrowser } from '@/lib/supabase/browser';
import { AVATAR_MAX_BYTES, isPicture, PICTURE_ACCEPT } from '@/lib/imageSignature';
import {
  declareMyLicence,
  updateMyAccount,
  updateMyProfessionalProfile,
  saveAvatar,
} from '../actions';
import { acceptRequiredConsents } from './actions';
import type { AccountView, AccreditingBodyView, LicenceRowView, ProfessionalProfileView } from '../schema';
import type { ControlledListOption } from './schema';
import { isSignedOutError, signedOutCopy } from '../signedOutCopy';

type Status =
  | null
  | { kind: 'success'; message: string }
  | { kind: 'error'; message: string };

const SALUTATIONS = ['Dr', 'Prof', 'Mr', 'Ms', 'Mx'];
const STEP_LABELS = ['Consent', 'Identity', 'Professional', 'Licence'] as const;

export function CompleteClient({
  initialStep,
  initialAccount,
  initialProfile,
  initialLicences,
  activeBodies,
  professions,
  positions,
  specialties,
  next = '/account/registrations',
}: {
  initialStep: number;
  initialAccount: AccountView;
  initialProfile: ProfessionalProfileView | null;
  initialLicences: LicenceRowView[];
  activeBodies: AccreditingBodyView[];
  professions: ControlledListOption[];
  positions: ControlledListOption[];
  specialties: (ControlledListOption & { profession_code: string | null })[];
  /** Where "Done" lands: already gated by page.tsx (an attendee path), else the portal home. */
  next?: string;
}) {
  const router = useRouter();
  const [step, setStep] = useState(Math.min(Math.max(initialStep, 1), 4));
  // Slide direction, derived during render when the step changes (no effect, no ref).
  const [prevStep, setPrevStep] = useState(step);
  const [direction, setDirection] = useState<'next' | 'back'>('next');
  if (step !== prevStep) {
    setPrevStep(step);
    setDirection(step < prevStep ? 'back' : 'next');
  }

  // Step 1 — consent
  const [consentChecked, setConsentChecked] = useState(false);
  const [consentStatus, setConsentStatus] = useState<Status>(null);
  const [consentPending, startConsentTransition] = useTransition();

  // Step 2 — identity
  const [account, setAccount] = useState<AccountView>(initialAccount);
  const [identityStatus, setIdentityStatus] = useState<Status>(null);
  const [identityPending, startIdentityTransition] = useTransition();

  // Step 3 — professional profile
  const [profile, setProfile] = useState({
    profession_code: initialProfile?.profession_code ?? '',
    specialty_code: initialProfile?.specialty_code ?? '',
    specialty_other: initialProfile?.specialty_other ?? '',
    position_code: initialProfile?.position_code ?? '',
    position_other: initialProfile?.position_other ?? '',
    workplace_text: initialProfile?.workplace_text ?? '',
    department_text: initialProfile?.department_text ?? '',
  });
  const [profileStatus, setProfileStatus] = useState<Status>(null);
  const [profilePending, startProfileTransition] = useTransition();

  // Step 4 — licence + optional photo
  const [licences, setLicences] = useState<LicenceRowView[]>(initialLicences);
  const [bodyId, setBodyId] = useState('');
  const [licenceNumber, setLicenceNumber] = useState('');
  const [licenceStatus, setLicenceStatus] = useState<Status>(null);
  const [licencePending, startLicenceTransition] = useTransition();
  const [avatarFile, setAvatarFile] = useState<File | null>(null);
  const [avatarStatus, setAvatarStatus] = useState<Status>(null);
  const [avatarPending, startAvatarTransition] = useTransition();

  const hasLicence = licences.some((l) => l.status === 'declared' || l.status === 'verified');
  // Done is optional, but a typed-and-undeclared licence would be dropped silently (dev review M2).
  const licenceTyped = !hasLicence && (bodyId !== '' || licenceNumber.trim() !== '');
  const filteredSpecialties = specialties.filter((s) => s.profession_code === profile.profession_code);
  // Only 'medicine' has seeded specialties today (write-up §5: "cardiac /
  // cardiovascular is the first populated set"). Every other profession has
  // zero rows here — dev-review CRITICAL finding: without this check, the
  // free-text fallback was reachable only via picking code 'other', which
  // does not exist when filteredSpecialties is empty, permanently disabling
  // Continue for every non-medicine practitioner. needsFreeText covers
  // "nothing to pick from" the same way 'other' does.
  const specialtyNeedsFreeText = filteredSpecialties.length === 0 || profile.specialty_code === 'other';

  // "Other" alone doesn't say anything — mirrors AccountClient.tsx's
  // positionFilled readiness check (stricter than the DB gate, which treats
  // the literal string 'other' as any other non-blank value). Used to gate
  // the Continue button since HTML5 `required` can't express "this value
  // requires that OTHER field to also be filled."
  const specialtyFilled = specialtyNeedsFreeText
    ? profile.specialty_other.trim() !== ''
    : profile.specialty_code !== '';
  const positionFilled =
    profile.position_code !== '' && profile.position_code !== 'other'
      ? true
      : profile.position_other.trim() !== '';
  const professionalStepValid =
    profile.profession_code !== '' &&
    specialtyFilled &&
    positionFilled &&
    profile.workplace_text.trim() !== '' &&
    profile.department_text.trim() !== '';

  // Why a step's Continue is disabled, in the visitor's words (S2-5: a bare
  // disabled button explains nothing).
  const identityMissing = [
    !(account.first_name ?? '').trim() && 'first name',
    !(account.last_name ?? '').trim() && 'last name',
    !(account.phone ?? '').trim() && 'phone',
  ].filter(Boolean) as string[];
  const professionalMissing = [
    profile.profession_code === '' && 'profession',
    !specialtyFilled && 'specialty',
    !positionFilled && 'position',
    profile.workplace_text.trim() === '' && 'workplace',
    profile.department_text.trim() === '' && 'department',
  ].filter(Boolean) as string[];

  function onAcceptConsent() {
    setConsentStatus(null);
    startConsentTransition(async () => {
      const result = await acceptRequiredConsents();
      if (result.ok) {
        setStep(2);
      } else {
        setConsentStatus({
          kind: 'error',
          message:
            isSignedOutError(result.error)
              ? signedOutCopy(result.error)
              : result.error === 'rate_limited'
              ? 'Too many attempts in a short window. Please wait a moment.'
              : 'Could not record your consent right now. Please try again.',
        });
      }
    });
  }

  function onSaveIdentity(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIdentityStatus(null);
    startIdentityTransition(async () => {
      const result = await updateMyAccount({
        first_name: account.first_name || null,
        last_name: account.last_name || null,
        salutation: account.salutation || null,
        phone: account.phone || null,
      });
      if (result.ok) {
        setStep(3);
      } else {
        setIdentityStatus({
          kind: 'error',
          message:
            isSignedOutError(result.error)
              ? signedOutCopy(result.error)
              : result.error === 'rate_limited'
              ? 'Too many updates in a short window. Please wait a moment.'
              : 'Some fields need attention. Please check and try again.',
        });
      }
    });
  }

  function onSaveProfile(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setProfileStatus(null);
    startProfileTransition(async () => {
      const result = await updateMyProfessionalProfile({
        profession_code: profile.profession_code || null,
        specialty_code: profile.specialty_code || null,
        specialty_other: profile.specialty_other.trim() || null,
        position_code: profile.position_code || null,
        position_other: profile.position_other.trim() || null,
        workplace_text: profile.workplace_text.trim() || null,
        department_text: profile.department_text.trim() || null,
      });
      if (result.ok) {
        setStep(4);
      } else {
        setProfileStatus({
          kind: 'error',
          message:
            isSignedOutError(result.error)
              ? signedOutCopy(result.error)
              : result.error === 'rate_limited'
              ? 'Too many updates in a short window. Please wait a moment.'
              : 'Some fields need attention. Please check and try again.',
        });
      }
    });
  }

  function onDeclareLicence(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLicenceStatus(null);
    startLicenceTransition(async () => {
      const result = await declareMyLicence({ body_id: bodyId, licence_number: licenceNumber.trim() });
      if (result.ok) {
        const body = activeBodies.find((b) => b.id === bodyId);
        setLicences((prev) => [
          {
            id: result.data.licence_id,
            body_id: bodyId,
            body_short_name: body?.short_name ?? null,
            licence_number: licenceNumber.trim(),
            licence_type: null,
            track: null,
            status: 'declared',
            is_primary: false,
            declared_at: new Date().toISOString(),
            verified_at: null,
            cycle_started_on: null,
          },
          ...prev,
        ]);
        setBodyId('');
        setLicenceNumber('');
        setLicenceStatus({ kind: 'success', message: 'Licence declared.' });
      } else {
        setLicenceStatus({
          kind: 'error',
          message:
            isSignedOutError(result.error)
              ? signedOutCopy(result.error)
              : result.error === 'already_declared'
              ? "You’ve already declared this licence number at that body."
              : result.error === 'body_inactive'
                ? "That body isn’t accepting new licences right now."
                : result.error === 'rate_limited'
                  ? 'Too many attempts in a short window. Please wait a moment.'
                  : result.error === 'invalid_input'
                    ? 'Fill both fields — a body and a licence number.'
                    : 'Could not declare right now. Please try again.',
        });
      }
    });
  }

  function onUploadAvatar() {
    const file = avatarFile;
    if (!file) return;
    setAvatarStatus(null);
    startAvatarTransition(async () => {
      const refuse = (message: string) => setAvatarStatus({ kind: 'error', message });
      // Checked before the upload, so the visitor hears why at once; saveAvatar checks the stored file again.
      if (file.size > AVATAR_MAX_BYTES) return refuse('That photo is over 6MB. Choose a smaller one.');
      try {
        if (!(await isPicture(file))) return refuse('Choose a JPEG, PNG, or WebP picture.');
        // Straight to Storage: a photo this size is over the host's request limit for a Server Action.
        const supabase = supabaseBrowser();
        const { data: auth, error: authError } = await supabase.auth.getUser();
        // A lost connection is not a signed-out visitor.
        if (authError?.name === 'AuthRetryableFetchError') return refuse('Could not upload right now. Please try again.');
        if (!auth.user) return refuse(signedOutCopy('not_authorized'));
        const { error: uploadError } = await supabase.storage
          .from('avatars')
          .upload(`${auth.user.id}/avatar`, file, { upsert: true, contentType: file.type });
        if (uploadError) return refuse('Could not upload right now. Please try again.');

        const result = await saveAvatar();
        if (result.ok) return setAvatarStatus({ kind: 'success', message: 'Photo uploaded.' });
        refuse(
          isSignedOutError(result.error)
            ? signedOutCopy(result.error)
            : result.error === 'invalid_input'
              ? 'Choose a JPEG, PNG, or WebP picture, up to 6MB.'
              : result.error === 'rate_limited'
                ? 'Too many attempts in a short window. Please wait a moment.'
                : 'Could not upload right now. Please try again.',
        );
      } catch {
        // An unreadable file or a cut connection throws; without this the whole page is replaced by the error screen.
        refuse('Could not upload right now. Please try again.');
      }
    });
  }

  function onFinish() {
    router.push(next);
  }

  return (
    <div className="space-y-md">
      <header className="space-y-xs">
        <p className="text-label-md font-semibold m-0">
          <span className="text-[color:var(--on-primary-container)]">Account</span>
          <span className="text-on-surface-variant"> · Complete your profile</span>
        </p>
        <h1 className="font-headline-lg text-headline-lg text-on-surface m-0">
          A few things before you start
        </h1>
        <p className="font-body-md text-body-md text-on-surface-variant m-0">
          Takes about two minutes. After that, registering only asks about the event.
        </p>
      </header>

      <StepIndicator current={step} />

      <StepPanel stepKey={step} direction={direction}>
        {step === 1 && (
          <SectionCard icon="fact_check" title="Privacy and terms">
            <p className="font-body-md text-body-md text-on-surface-variant m-0">
              Eventar uses your professional identity to release <abbr title="Continuing medical education">CME</abbr>/<abbr title="Continuing professional development">CPD</abbr> credit for events you attend.
              By continuing you agree to Eventar using your details for this. The full terms and privacy policy are not published yet. We will show them to you before launch.
            </p>
            <label className="mt-md flex items-start gap-sm cursor-pointer">
              <input
                type="checkbox"
                checked={consentChecked}
                onChange={(e) => setConsentChecked(e.target.checked)}
                className="mt-1 h-4 w-4 rounded border-outline-variant"
              />
              <span className="font-body-md text-body-md text-on-surface">
                I agree to Eventar using my details this way. I know the full terms and privacy policy are not published yet.
              </span>
            </label>
            {consentStatus && <StatusBanner status={consentStatus} />}
            <div className="mt-md flex items-center justify-end gap-md">
              {!consentChecked && (
                <p className="font-body-md text-body-md text-on-surface-variant m-0 text-right">Tick the box above to continue.</p>
              )}
              <Button type="button" onClick={onAcceptConsent} disabled={!consentChecked || consentPending}>
                {consentPending ? 'Saving…' : 'Continue'}
              </Button>
            </div>
          </SectionCard>
        )}

        {step === 2 && (
          <form onSubmit={onSaveIdentity}>
            <SectionCard icon="badge" title="Identity">
              <div className="grid gap-md md:grid-cols-2">
                <FieldGroup label="Salutation">
                  <select
                    value={account.salutation ?? ''}
                    onChange={(e) => setAccount((prev) => ({ ...prev, salutation: e.target.value || null }))}
                    className="h-11 w-full min-w-0 rounded-lg border border-outline bg-transparent px-2.5 py-1 text-base outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-solid focus-visible:outline-ring md:text-base"
                  >
                    <option value="">—</option>
                    {SALUTATIONS.map((s) => (
                      <option key={s} value={s}>{s}</option>
                    ))}
                  </select>
                </FieldGroup>
                <div />
                <FieldGroup label="First name" required>
                  <Input
                    value={account.first_name ?? ''}
                    onChange={(e) => setAccount((prev) => ({ ...prev, first_name: e.target.value || null }))}
                    autoComplete="given-name"
                    maxLength={120}
                    required
                  />
                </FieldGroup>
                <FieldGroup label="Last name" required>
                  <Input
                    value={account.last_name ?? ''}
                    onChange={(e) => setAccount((prev) => ({ ...prev, last_name: e.target.value || null }))}
                    autoComplete="family-name"
                    maxLength={120}
                    required
                  />
                </FieldGroup>
                <FieldGroup label="Phone" required>
                  <Input
                    value={account.phone ?? ''}
                    onChange={(e) => setAccount((prev) => ({ ...prev, phone: e.target.value || null }))}
                    autoComplete="tel"
                    inputMode="tel"
                    maxLength={40}
                    placeholder="+852 …"
                    required
                  />
                </FieldGroup>
              </div>
              {identityStatus && <StatusBanner status={identityStatus} />}
              <div className="mt-md flex items-center justify-between">
                <Button type="button" variant="outline" onClick={() => setStep(1)}>
                  Back
                </Button>
                <ContinueWithHint missing={identityMissing}>
                  <Button type="submit" disabled={identityPending || identityMissing.length > 0}>
                    {identityPending ? 'Saving…' : 'Continue'}
                  </Button>
                </ContinueWithHint>
              </div>
            </SectionCard>
          </form>
        )}

        {step === 3 && (
          <form onSubmit={onSaveProfile}>
            <SectionCard icon="work" title="Professional profile">
              <div className="grid gap-md md:grid-cols-2">
                <FieldGroup label="Profession" required>
                  <select
                    value={profile.profession_code}
                    onChange={(e) =>
                      setProfile((prev) => ({ ...prev, profession_code: e.target.value, specialty_code: '' }))
                    }
                    required
                    className="h-11 w-full min-w-0 rounded-lg border border-outline bg-transparent px-2.5 py-1 text-base outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-solid focus-visible:outline-ring md:text-base"
                  >
                    <option value="">Select…</option>
                    {professions.map((p) => (
                      <option key={p.code} value={p.code}>{p.label_en}</option>
                    ))}
                  </select>
                </FieldGroup>
                <FieldGroup label="Specialty" required={filteredSpecialties.length > 0}>
                  <select
                    value={profile.specialty_code}
                    onChange={(e) => setProfile((prev) => ({ ...prev, specialty_code: e.target.value }))}
                    disabled={!profile.profession_code || filteredSpecialties.length === 0}
                    className="h-11 w-full min-w-0 rounded-lg border border-outline bg-transparent px-2.5 py-1 text-base outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-solid focus-visible:outline-ring md:text-base disabled:border-disabled-line disabled:bg-disabled-fill disabled:text-disabled-ink"
                  >
                    <option value="">
                      {filteredSpecialties.length === 0 && profile.profession_code ? 'Not listed yet — use the field below' : 'Select…'}
                    </option>
                    {filteredSpecialties.map((s) => (
                      <option key={s.code} value={s.code}>{s.label_en}</option>
                    ))}
                  </select>
                </FieldGroup>
                {/* Renders whenever there's nothing to pick from (this
                    profession has no seeded specialties yet — true for
                    every profession except medicine today), 'other' was
                    picked, or existing data already lives in this field
                    (legacy rows, or a value that no longer matches any
                    controlled-list code) — dev-review CRITICAL + finding 6. */}
                {specialtyNeedsFreeText || profile.specialty_other.trim() !== '' ? (
                  <FieldGroup
                    label={filteredSpecialties.length === 0 ? 'Specialty' : 'Specialty (if not listed)'}
                    required={specialtyNeedsFreeText}
                  >
                    <Input
                      value={profile.specialty_other}
                      onChange={(e) => setProfile((prev) => ({ ...prev, specialty_other: e.target.value }))}
                      maxLength={500}
                      required={specialtyNeedsFreeText}
                    />
                  </FieldGroup>
                ) : null}
                <FieldGroup label="Position / rank" required>
                  <select
                    value={profile.position_code}
                    onChange={(e) => setProfile((prev) => ({ ...prev, position_code: e.target.value }))}
                    required={!profile.position_other.trim()}
                    className="h-11 w-full min-w-0 rounded-lg border border-outline bg-transparent px-2.5 py-1 text-base outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-solid focus-visible:outline-ring md:text-base"
                  >
                    <option value="">Select…</option>
                    {positions.map((p) => (
                      <option key={p.code} value={p.code}>{p.label_en}</option>
                    ))}
                  </select>
                </FieldGroup>
                {profile.position_code === 'other' && (
                  <FieldGroup label="Position (if not listed)" required>
                    <Input
                      value={profile.position_other}
                      onChange={(e) => setProfile((prev) => ({ ...prev, position_other: e.target.value }))}
                      maxLength={500}
                    />
                  </FieldGroup>
                )}
                <FieldGroup label="Workplace" required>
                  <Input
                    value={profile.workplace_text}
                    onChange={(e) => setProfile((prev) => ({ ...prev, workplace_text: e.target.value }))}
                    placeholder="e.g. Queen Mary Hospital"
                    maxLength={500}
                    required
                  />
                </FieldGroup>
                <FieldGroup label="Department" required>
                  <Input
                    value={profile.department_text}
                    onChange={(e) => setProfile((prev) => ({ ...prev, department_text: e.target.value }))}
                    placeholder="e.g. Cardiology"
                    maxLength={500}
                    required
                  />
                </FieldGroup>
              </div>
              {profileStatus && <StatusBanner status={profileStatus} />}
              <div className="mt-md flex items-center justify-between">
                <Button type="button" variant="outline" onClick={() => setStep(2)}>
                  Back
                </Button>
                <ContinueWithHint missing={professionalMissing}>
                  <Button type="submit" disabled={profilePending || !professionalStepValid}>
                    {profilePending ? 'Saving…' : 'Continue'}
                  </Button>
                </ContinueWithHint>
              </div>
            </SectionCard>
          </form>
        )}

        {step === 4 && (
          <div className="space-y-md">
            <SectionCard icon="verified" title="Licence">
              <p className="font-body-md text-body-md text-on-surface-variant m-0 mb-md">
                Declare a licence to release CME/CPD points at that accrediting body.
              </p>
              {hasLicence ? (
                <ul className="flex flex-col m-0 p-0 list-none mb-md">
                  {licences.map((l) => (
                    <li key={l.id} className="record-row flex flex-wrap items-center gap-sm">
                      <span className="material-symbols-outlined text-[calc(1.125rem*var(--text-scale))] text-[color:var(--on-primary-container)]" aria-hidden data-fill="1">
                        check_circle
                      </span>
                      <span className="text-body-md font-semibold text-on-surface">{l.body_short_name ?? 'Body'}</span>
                      <span className="font-mono font-body-md text-body-md text-on-surface-variant">{l.licence_number}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <form onSubmit={onDeclareLicence} className="flex flex-col gap-md">
                  <div className="grid gap-md md:grid-cols-2">
                    <FieldGroup label="Accrediting body" required>
                      <select
                        value={bodyId}
                        onChange={(e) => setBodyId(e.target.value)}
                        required
                        disabled={licencePending}
                        className="h-11 w-full min-w-0 rounded-lg border border-outline bg-transparent px-2.5 py-1 text-base outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-solid focus-visible:outline-ring md:text-base"
                      >
                        <option value="">Select a body…</option>
                        {activeBodies.map((b) => (
                          <option key={b.id} value={b.id}>{b.short_name} — {b.full_name}</option>
                        ))}
                      </select>
                    </FieldGroup>
                    <FieldGroup label="Licence number" required>
                      <Input
                        value={licenceNumber}
                        onChange={(e) => setLicenceNumber(e.target.value)}
                        required
                        placeholder="e.g. M12345"
                        maxLength={120}
                        disabled={licencePending}
                      />
                    </FieldGroup>
                  </div>
                  {licenceStatus && <StatusBanner status={licenceStatus} />}
                  <div className="flex items-center justify-end gap-md">
                    {(!bodyId || !licenceNumber.trim()) && (
                      <p className="font-body-md text-body-md text-on-surface-variant m-0 text-right">
                        Choose an accrediting body and add your licence number to declare.
                      </p>
                    )}
                    <Button type="submit" disabled={licencePending || !bodyId || !licenceNumber.trim()}>
                      {licencePending ? 'Declaring…' : 'Declare licence'}
                    </Button>
                  </div>
                </form>
              )}
            </SectionCard>

            <SectionCard icon="account_circle" title="Photo (optional)">
              <p className="font-body-md text-body-md text-on-surface-variant m-0 mb-md">
                Optional. JPEG, PNG, or WebP, up to 6MB.
              </p>
              <div className="flex items-center gap-md flex-wrap">
                <input
                  type="file"
                  accept={PICTURE_ACCEPT}
                  onChange={(e) => setAvatarFile(e.target.files?.[0] ?? null)}
                  disabled={avatarPending}
                  className="font-body-md text-body-md text-on-surface-variant"
                />
                <Button type="button" variant="outline" onClick={onUploadAvatar} disabled={!avatarFile || avatarPending}>
                  {avatarPending ? 'Uploading…' : 'Upload'}
                </Button>
              </div>
              {avatarStatus && <StatusBanner status={avatarStatus} />}
            </SectionCard>

            <div className="flex items-center justify-between">
              <Button type="button" variant="outline" onClick={() => setStep(3)}>
                Back
              </Button>
              <div className="flex items-center gap-md">
                {!hasLicence && (
                  <p className="font-body-md text-body-md text-on-surface-variant m-0 text-right">
                    {licenceTyped
                      ? 'Your licence is not declared yet. Select Declare licence, or clear the fields to skip.'
                      : 'You can add a licence later from your profile. Credit is released only for events you check in to after you declare a licence.'}
                  </p>
                )}
                <Button type="button" onClick={onFinish} disabled={licenceTyped || licencePending || avatarPending}>
                  Done
                </Button>
              </div>
            </div>
          </div>
        )}
      </StepPanel>
    </div>
  );
}

// Step slide (motion pattern 4): the new step enters from the side it logically
// comes from (next = right, back = left), 350ms, inside an overflow-clip frame.
// Remounts on stepKey change, then flips into its entered state on the next
// frame. Reduced motion: no slide, instant swap. The clip margin keeps focus
// rings at the panel edges from being cut off.
function StepPanel({
  children,
  stepKey,
  direction,
}: {
  children: React.ReactNode;
  stepKey: number;
  direction: 'next' | 'back';
}) {
  return (
    <div className="overflow-clip [overflow-clip-margin:8px]">
      <StepPanelInner key={stepKey} direction={direction}>{children}</StepPanelInner>
    </div>
  );
}

function StepPanelInner({ children, direction }: { children: React.ReactNode; direction: 'next' | 'back' }) {
  const [entered, setEntered] = useState(false);
  useEffect(() => {
    const id = requestAnimationFrame(() => setEntered(true));
    return () => cancelAnimationFrame(id);
  }, []);
  const from = direction === 'back' ? '-translate-x-full' : 'translate-x-full';
  return (
    <div
      className={`transition-[translate] duration-[350ms] ease-[cubic-bezier(0.77,0,0.175,1)] motion-reduce:transition-none motion-reduce:translate-x-0 ${
        entered ? 'translate-x-0' : from
      }`}
    >
      {children}
    </div>
  );
}

// Step indicator — ui-ux-pro-max Forms §8 (multi-step-progress: "show step
// indicator or progress bar; allow back navigation"). Four small dots
// with labels; current step filled, completed steps show a check.
function StepIndicator({ current }: { current: number }) {
  // Below sm the four labels cannot fit beside their dots (about 12px each at 375px), so the
  // dots carry the position and one "Step N of 4: Label" line names the current step.
  return (
    <div className="py-xs">
    <ol className="flex items-center gap-sm m-0 p-0 list-none" aria-label="Progress">
      {STEP_LABELS.map((label, i) => {
        const n = i + 1;
        const done = n < current;
        const active = n === current;
        return (
          <li key={label} className="flex items-center gap-xs flex-1 min-w-0">
            <div className="flex items-center gap-xs flex-1 sm:flex-none min-w-0">
              <span
                aria-current={active ? 'step' : undefined}
                className={`shrink-0 w-6 h-6 rounded-full flex items-center justify-center text-label-md font-semibold ${
                  done
                    ? 'bg-primary-fixed text-primary-ink'
                    : active
                      ? 'bg-primary text-on-primary'
                      : 'bg-surface-container text-on-surface-variant'
                }`}
              >
                {done ? (
                  <span className="material-symbols-outlined text-[14px]" aria-hidden data-fill="1">check</span>
                ) : (
                  n
                )}
              </span>
              <span
                className={`sr-only sm:not-sr-only shrink-0 font-label-md text-label-md ${
                  active ? 'text-on-surface font-semibold' : 'text-on-surface-variant'
                }`}
              >
                <span className="reserve-bold" data-text={label}>{label}</span>
              </span>
            </div>
            {n < STEP_LABELS.length && <span className="h-px flex-1 bg-outline-variant" aria-hidden />}
          </li>
        );
      })}
    </ol>
    <p className="sm:hidden mt-sm mb-0 font-label-md text-label-md text-on-surface-variant">
      Step {current} of {STEP_LABELS.length}: <span className="font-semibold text-on-surface">{STEP_LABELS[current - 1]}</span>
    </p>
    </div>
  );
}

function SectionCard({ icon, title, children }: { icon: string; title: string; children: React.ReactNode }) {
  return (
    <section className="bg-surface-container-lowest border border-outline-variant rounded-card p-lg shadow-sm">
      <div className="flex items-center gap-md mb-md">
        <div aria-hidden className="w-10 h-10 rounded-full bg-primary-fixed text-primary-ink flex items-center justify-center">
          <span className="material-symbols-outlined text-[calc(1.25rem*var(--text-scale))]">{icon}</span>
        </div>
        <h2 className="font-headline-sm text-title-lg text-on-surface">{title}</h2>
      </div>
      {children}
    </section>
  );
}

// Names the fields keeping Continue disabled, right beside the button.
function ContinueWithHint({ missing, children }: { missing: string[]; children: React.ReactNode }) {
  const list = missing.length < 2 ? missing.join('') : `${missing.slice(0, -1).join(', ')} and ${missing[missing.length - 1]}`;
  return (
    <div className="flex items-center gap-md">
      {missing.length > 0 && (
        <p className="font-body-md text-body-md text-on-surface-variant m-0 text-right">
          Add your {list} to continue.
        </p>
      )}
      {children}
    </div>
  );
}

function FieldGroup({ label, required, children }: { label: string; required?: boolean; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="block font-label-md text-label-md text-on-surface-variant mb-xs">
        {label}
        {required && <span className="text-error ml-xs" aria-label="required">*</span>}
      </span>
      {children}
    </label>
  );
}

function StatusBanner({ status }: { status: NonNullable<Status> }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className={`mt-md font-body-md text-body-md rounded-lg px-md py-sm border ${
        status.kind === 'success'
          ? 'text-on-success-container bg-success-container border-success-container'
          : 'text-on-error-container bg-error-container border-error-container'
      }`}
    >
      {status.message}
    </div>
  );
}
