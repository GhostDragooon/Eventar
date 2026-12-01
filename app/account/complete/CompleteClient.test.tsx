/** @vitest-environment jsdom */
import { vi } from 'vitest';

// Spec 001 FR-005: the wizard's last step ("Done") hands the visitor on to the
// destination the page gave it, defaulting to the portal home. Only the hand-off
// is under test here; the actions are stubbed because nothing submits.
const { push, saveAvatar, upload, getUser } = vi.hoisted(() => ({
  push: vi.fn(),
  getUser: vi.fn(async () => ({ data: { user: { id: 'u1' } as { id: string } | null }, error: null as Error | null })),
  saveAvatar: vi.fn(async () => ({ ok: true as const, data: { avatar_url: 'x' } })),
  upload: vi.fn(async () => ({ error: null })),
}));
vi.mock('@/lib/supabase/browser', () => ({
  supabaseBrowser: () => ({
    auth: { getUser },
    storage: { from: () => ({ upload }) },
  }),
}));
vi.mock('next/navigation', () => ({ useRouter: () => ({ push, replace: vi.fn() }) }));
vi.mock('../actions', () => ({
  declareMyLicence: vi.fn(),
  updateMyAccount: vi.fn(),
  updateMyProfessionalProfile: vi.fn(),
  saveAvatar,
}));
vi.mock('./actions', () => ({ acceptRequiredConsents: vi.fn() }));

import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { CompleteClient } from './CompleteClient';

beforeEach(() => push.mockReset());
afterEach(cleanup);

const CONSENT_LABEL = 'I agree to Eventar using my details this way. I know the full terms and privacy policy are not published yet.';

const account = {
  id: 'u1',
  full_name: 'Alice Wong',
  first_name: 'Alice',
  last_name: 'Wong',
  salutation: null,
  preferred_name: null,
  phone: null,
  phone_country_code: null,
  country_code: null,
  display_language: 'en',
  locale: 'en',
  timezone: 'Asia/Hong_Kong',
};
const licence = {
  id: 'l1',
  body_id: 'b1',
  body_short_name: 'HKCP',
  licence_number: 'M12345',
  licence_type: null,
  track: null,
  status: 'declared' as const,
  is_primary: true,
  declared_at: '2026-10-24T00:00:00Z',
  verified_at: null,
  cycle_started_on: null,
};

function atLicenceStep(next?: string, licences = [licence]) {
  render(
    <CompleteClient
      initialStep={4}
      initialAccount={account}
      initialProfile={null}
      initialLicences={licences}
      activeBodies={[]}
      professions={[]}
      positions={[]}
      specialties={[]}
      next={next}
    />,
  );
}

describe('CompleteClient — where "Done" goes', () => {
  it('lands on the destination the page carried through the wizard', () => {
    atLicenceStep('/account/claim');
    fireEvent.click(screen.getByRole('button', { name: /^done$/i }));
    expect(push).toHaveBeenCalledExactlyOnceWith('/account/claim');
  });

  it('defaults to the portal home (/account/registrations) when there is no destination', () => {
    atLicenceStep(undefined);
    fireEvent.click(screen.getByRole('button', { name: /^done$/i }));
    expect(push).toHaveBeenCalledExactlyOnceWith('/account/registrations');
  });

  // Ivan 2026-11-04: a licence is not required to finish; the account is flagged on the portal until one is declared.
  it('lets a visitor finish without a licence and go on to the destination', () => {
    atLicenceStep('/account/claim', []);
    const done = screen.getByRole('button', { name: /^done$/i });
    expect(done).toBeEnabled();
    fireEvent.click(done);
    expect(push).toHaveBeenCalledExactlyOnceWith('/account/claim');
  });
});

// Every attendee page sends an incomplete account here (Registrations, Check-in, History, Account, Claim, Profile),
// with no reason on the way, so this lead is the only place that can say what happened and what is next. The
// registrations are saved ("any": a brand-new account has none, and the page does not know); finishing puts them under Registrations, and History is where past events go.
describe('CompleteClient — the lead explains the redirect', () => {
  const LEAD =
    'Takes about two minutes. After that, registering only asks about the event.';

  it.each([1, 4])('step %i: says any registrations are saved (true with none too) and where they are after finishing', (step) => {
    render(
      <CompleteClient
        initialStep={step as 1 | 4}
        initialAccount={account}
        initialProfile={null}
        initialLicences={[licence]}
        activeBodies={[]}
        professions={[]}
        positions={[]}
        specialties={[]}
      />,
    );
    expect(screen.getByText(LEAD)).toBeTruthy();
    expect(screen.queryByText(/aren.t accessible/)).toBeNull();
  });
});

// S2-5: a disabled Continue must say which field is missing, and required
// fields must be marked.
function atStep(step: number, profile: Record<string, string | null> = {}) {
  render(
    <CompleteClient
      initialStep={step}
      initialAccount={{ ...account, phone: '+852 1234' }}
      initialProfile={{
        profession_code: 'medicine',
        specialty_code: null,
        specialty_other: 'Cardiology',
        position_code: 'consultant',
        position_other: null,
        workplace_text: 'QMH',
        department_text: null,
        ...profile,
      } as never}
      initialLicences={[]}
      activeBodies={[]}
      professions={[{ code: 'medicine', label_en: 'Medicine' }]}
      positions={[{ code: 'consultant', label_en: 'Consultant' }]}
      specialties={[]}
    />,
  );
}

describe('CompleteClient — why Continue is disabled', () => {
  it('names the missing department next to the disabled Professional Continue', () => {
    atStep(3);
    expect(screen.getByRole('button', { name: 'Continue' })).toBeDisabled();
    expect(screen.getByText('Add your department to continue.')).toBeInTheDocument();
  });

  it('lists several missing fields and clears the hint once complete', () => {
    atStep(3, { workplace_text: null });
    expect(screen.getByText('Add your workplace and department to continue.')).toBeInTheDocument();
    cleanup();
    atStep(3, { department_text: 'Cardiology' });
    expect(screen.getByRole('button', { name: 'Continue' })).toBeEnabled();
    expect(screen.queryByText(/to continue\./)).not.toBeInTheDocument();
  });

  it('marks required Professional fields', () => {
    atStep(3);
    expect(screen.getByText('Department').parentElement?.querySelector('[aria-label="required"]')).not.toBeNull();
  });

  it('names the missing Identity field', () => {
    render(
      <CompleteClient
        initialStep={2}
        initialAccount={account}
        initialProfile={null}
        initialLicences={[]}
        activeBodies={[]}
        professions={[]}
        positions={[]}
        specialties={[]}
      />,
    );
    expect(screen.getByText('Add your phone to continue.')).toBeInTheDocument();
  });

  it('says a licence can wait, and what Declare licence is waiting for, on the Licence step', () => {
    atLicenceStep(undefined, []);
    expect(screen.getByRole('button', { name: 'Done' })).toBeEnabled();
    expect(
      screen.getByText(
        'You can add a licence later from your profile. Credit is released only for events you check in to after you declare a licence.',
      ),
    ).toBeInTheDocument();
    expect(screen.queryByText('Declare a licence to finish.')).toBeNull();
    expect(screen.getByText('Choose an accrediting body and add your licence number to declare.')).toBeInTheDocument();
  });
});

// Decide 3 (Ivan 2026-11-04): the terms and privacy pages are not published, so the wizard must not say the visitor
// accepts documents they cannot read.
describe('CompleteClient: the consent step', () => {
  it('promises documents to be published, not ones to accept now', () => {
    render(
      <CompleteClient
        initialStep={1}
        initialAccount={account}
        initialProfile={null}
        initialLicences={[]}
        activeBodies={[]}
        professions={[]}
        positions={[]}
        specialties={[]}
      />,
    );
    expect(
      screen.getByText(/By continuing you agree to Eventar using your details for this\. The full terms and privacy policy are not published yet\. We will show them to you before launch\./),
    ).toBeInTheDocument();
    expect(screen.getByLabelText(CONSENT_LABEL)).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/you accept the current/i);
  });

  it('says why Continue is disabled until the box is ticked, and drops the hint once it is (re-walk 2026-11-06 MINOR 3)', () => {
    render(
      <CompleteClient initialStep={1} initialAccount={account} initialProfile={null} initialLicences={[]}
        activeBodies={[]} professions={[]} positions={[]} specialties={[]} />,
    );
    expect(screen.getByText('Tick the box above to continue.')).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText(CONSENT_LABEL));
    expect(screen.queryByText('Tick the box above to continue.')).toBeNull();
  });
});

// Dev review M2 (Ivan 2026-11-04): Done is optional, but it must not silently drop a licence the visitor typed.
describe('CompleteClient: Done and a half-filled licence', () => {
  const body = { id: 'b1', short_name: 'HKCP', full_name: 'Hong Kong College of Physicians', jurisdiction: 'HK' };
  const GUARD = 'Your licence is not declared yet. Select Declare licence, or clear the fields to skip.';
  function renderNoLicence() {
    render(
      <CompleteClient
        initialStep={4}
        initialAccount={account}
        initialProfile={null}
        initialLicences={[]}
        activeBodies={[body]}
        professions={[]}
        positions={[]}
        specialties={[]}
      />,
    );
  }

  it('a typed licence number disables Done and says what to do; clearing it re-enables Done', () => {
    renderNoLicence();
    const number = screen.getByPlaceholderText('e.g. M12345');
    fireEvent.change(number, { target: { value: 'M123' } });
    expect(screen.getByRole('button', { name: 'Done' })).toBeDisabled();
    expect(screen.getByText(GUARD)).toBeInTheDocument();
    fireEvent.change(number, { target: { value: '' } });
    expect(screen.getByRole('button', { name: 'Done' })).toBeEnabled();
    expect(screen.queryByText(GUARD)).toBeNull();
  });

  it('a chosen body alone also disables Done', () => {
    renderNoLicence();
    fireEvent.change(screen.getByRole('combobox'), { target: { value: 'b1' } });
    expect(screen.getByRole('button', { name: 'Done' })).toBeDisabled();
    expect(screen.getByText(GUARD)).toBeInTheDocument();
  });
});

// Ivan 2026-11-25: 6 MB, pictures only. A 6 MB photo crashed the page, because it travelled through the server action.
describe('CompleteClient — the photo', () => {
  const PNG = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0, 0];
  const choose = (bytes: BlobPart, type: string) => {
    atLicenceStep();
    const input = document.querySelector('input[type=file]') as HTMLInputElement;
    expect(input.accept).toBe('image/jpeg,image/png,image/webp');
    fireEvent.change(input, { target: { files: [new File([bytes], 'a', { type })] } });
    fireEvent.click(screen.getByRole('button', { name: /^upload$/i }));
  };
  beforeEach(() => {
    upload.mockClear();
    saveAvatar.mockClear();
  });

  it('says the limit and promises nothing later', () => {
    atLicenceStep();
    expect(screen.getByText('Optional. JPEG, PNG, or WebP, up to 6MB.')).toBeTruthy();
  });

  it('uploads a picture to the caller\u2019s own path, then has the server save it', async () => {
    choose(new Uint8Array(PNG), 'image/png');
    expect(await screen.findByText('Photo uploaded.')).toBeTruthy();
    expect(upload).toHaveBeenCalledWith('u1/avatar', expect.any(File), { upsert: true, contentType: 'image/png' });
    expect(saveAvatar).toHaveBeenCalledOnce();
  });

  it('says the upload failed, not that you are signed out, when the sign-in check cannot reach the server', async () => {
    const offline = Object.assign(new Error('Failed to fetch'), { name: 'AuthRetryableFetchError' });
    getUser.mockResolvedValueOnce({ data: { user: null }, error: offline });
    choose(new Uint8Array(PNG), 'image/png');
    expect(await screen.findByText('Could not upload right now. Please try again.')).toBeTruthy();
    expect(upload).not.toHaveBeenCalled();
  });

  // Review pick 6A, 2026-11-30: a connection cut during the save showed the crash page.
  it('keeps the step and says the upload failed when the save throws', async () => {
    saveAvatar.mockRejectedValueOnce(new TypeError('Failed to fetch'));
    choose(new Uint8Array(PNG), 'image/png');
    expect(await screen.findByText('Could not upload right now. Please try again.')).toBeTruthy();
  });

  it('keeps the step when the chosen file can no longer be read', async () => {
    const gone = vi.spyOn(Blob.prototype, 'slice').mockImplementationOnce(() => {
      throw new DOMException('gone', 'NotReadableError');
    });
    choose(new Uint8Array(PNG), 'image/png');
    expect(await screen.findByText('Could not upload right now. Please try again.')).toBeTruthy();
    expect(upload).not.toHaveBeenCalled();
    gone.mockRestore();
  });

  it('refuses a file over 6 MB before it leaves the browser', async () => {
    const big = new Uint8Array(6 * 1024 * 1024 + 1);
    big.set(PNG);
    choose(big, 'image/png');
    expect(await screen.findByText('That photo is over 6MB. Choose a smaller one.')).toBeTruthy();
    expect(upload).not.toHaveBeenCalled();
  });

  it('refuses a file that is not a picture before it leaves the browser', async () => {
    choose('<html>', 'image/png');
    expect(await screen.findByText('Choose a JPEG, PNG, or WebP picture.')).toBeTruthy();
    expect(upload).not.toHaveBeenCalled();
  });
});
