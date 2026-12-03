/** @vitest-environment jsdom */
import { vi } from 'vitest';

// ProfileClient imports 'use server' actions; jsdom cannot load 'server-only'.
// Mock the whole module so both actions are stubbed.
vi.mock('../actions', () => ({
  updateMyProfessionalProfile: vi.fn(async () => ({
    ok: true as const,
    data: { profile_created: false },
  })),
  declareMyLicence: vi.fn(async () => ({
    ok: true as const,
    data: { licence_id: 'lic-new-1' },
  })),
  addMyAppointment: vi.fn(async () => ({
    ok: true as const,
    data: { appointment: { id: 'appt-new-1', institution_name: 'St. Teresa Hospital', title: 'Visiting Fellow', display_order: 0 } },
  })),
  deleteMyAppointment: vi.fn(async () => ({ ok: true as const, data: { deleted: true as const } })),
  addMySocietyMembership: vi.fn(async () => ({
    ok: true as const,
    data: { membership: { id: 'soc-new-1', society_code: 'HKMA', role_title: null, society_label: null } },
  })),
  deleteMySocietyMembership: vi.fn(async () => ({ ok: true as const, data: { deleted: true as const } })),
}));

import { afterEach, describe, expect, it } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { ProfileClient } from './ProfileClient';
import { addMyAppointment, addMySocietyMembership, declareMyLicence } from '../actions';
import type { AccreditingBodyView, AppointmentView, LicenceRowView, SocietyMembershipView } from '../schema';

afterEach(cleanup);

const activeBodies: AccreditingBodyView[] = [
  { id: 'body-1', short_name: 'HKCP', full_name: 'Hong Kong College of Physicians', jurisdiction: 'HK' },
  { id: 'body-2', short_name: 'MCHK', full_name: 'Medical Council of Hong Kong', jurisdiction: 'HK' },
];

const existingLicences: LicenceRowView[] = [
  {
    id: 'lic-1',
    body_id: 'body-1',
    body_short_name: 'HKCP',
    licence_number: 'M12345',
    licence_type: null,
    track: null,
    status: 'declared',
    is_primary: true,
    declared_at: '2026-09-01T12:00:00.000Z',
    verified_at: null,
    cycle_started_on: null,
  },
];

describe('ProfileClient — Licences SectionCard', () => {
  it('renders the empty-state hint when the caller has no licences', () => {
    render(
      <ProfileClient
        initialProfile={null}
        initialLicences={[]}
        activeBodies={activeBodies}
      />,
    );
    expect(screen.getByText(/no licences declared yet/i)).toBeInTheDocument();
    // Submit disabled until both fields filled.
    const submit = screen.getByRole('button', { name: /declare licence/i }) as HTMLButtonElement;
    expect(submit.disabled).toBe(true);
  });

  it('renders existing licences with body short_name, number, and status pill', () => {
    render(
      <ProfileClient
        initialProfile={null}
        initialLicences={existingLicences}
        activeBodies={activeBodies}
      />,
    );
    expect(screen.getByText('HKCP')).toBeInTheDocument();
    expect(screen.getByText('M12345')).toBeInTheDocument();
    expect(screen.getByText(/^declared$/i)).toBeInTheDocument();
    // Primary badge is suppressed when the caller has a single licence
    // (user-lens CONFUSING fix — a lone licence is trivially primary at
    // its body, and the badge just reads as unexplained jargon).
    expect(screen.queryByText(/^primary$/i)).not.toBeInTheDocument();
  });

  it('suppresses the Primary badge when two licences sit at DIFFERENT bodies (C6)', () => {
    // C6 — Primary is per-body, not per-caller. A single HKCP licence is
    // trivially primary at HKCP; a single MCHK licence alongside doesn't
    // make either badge-worthy.
    render(
      <ProfileClient
        initialProfile={null}
        initialLicences={[
          existingLicences[0],
          {
            ...existingLicences[0],
            id: 'lic-2',
            body_id: 'body-2',
            body_short_name: 'MCHK',
            licence_number: 'D67890',
            is_primary: false,
          },
        ]}
        activeBodies={activeBodies}
      />,
    );
    expect(screen.queryByText(/^primary$/i)).not.toBeInTheDocument();
  });

  it('shows the Primary badge only once a second licence lands AT THE SAME BODY (C6)', () => {
    render(
      <ProfileClient
        initialProfile={null}
        initialLicences={[
          existingLicences[0],
          {
            ...existingLicences[0],
            id: 'lic-2',
            licence_number: 'M99999',
            is_primary: false,
          },
        ]}
        activeBodies={activeBodies}
      />,
    );
    expect(screen.getByText(/^primary$/i)).toBeInTheDocument();
  });

  it('LicenceStatusPill carries a screen-reader-friendly aria-label with the "Status:" prefix', () => {
    render(
      <ProfileClient
        initialProfile={null}
        initialLicences={existingLicences}
        activeBodies={activeBodies}
      />,
    );
    // The pill's visible text is bare "declared"; the accessible name comes
    // from the aria-label. User-lens CONFUSING: a screen reader must not
    // hear "declared" without context.
    expect(screen.getByLabelText(/status: declared, pending verification/i)).toBeInTheDocument();
  });

  it('successful declare appends the licence to the list, clears the form, shows the success banner', async () => {
    render(
      <ProfileClient
        initialProfile={null}
        initialLicences={[]}
        activeBodies={activeBodies}
      />,
    );
    // Fill both fields and submit.
    const select = screen.getByLabelText(/accrediting body/i) as HTMLSelectElement;
    const number = screen.getByLabelText(/membership \/ registration number|fellowship number|registration number/i) as HTMLInputElement;
    fireEvent.change(select, { target: { value: 'body-1' } });
    fireEvent.change(number, { target: { value: 'M99999' } });
    await act(async () => {
      fireEvent.submit(number.closest('form')!);
    });
    expect(declareMyLicence).toHaveBeenCalledWith({
      body_id: 'body-1',
      licence_number: 'M99999',
    });
    // Empty-state hint is gone; new row rendered.
    expect(screen.queryByText(/no licences declared yet/i)).not.toBeInTheDocument();
    expect(screen.getByText('M99999')).toBeInTheDocument();
    // Success banner copy — specific enough to not collide with the F4
    // checklist item ("Declared licence for the accrediting body") in the
    // combined-readiness banner at the top of the page.
    expect(screen.getByText(/credit release also needs a confirmed email/i)).toBeInTheDocument();
    // Form cleared.
    expect((screen.getByLabelText(/membership \/ registration number|fellowship number|registration number/i) as HTMLInputElement).value).toBe('');
  });

  it('already_declared error renders the specific "you\'ve already declared" copy and keeps the list unchanged', async () => {
    vi.mocked(declareMyLicence).mockResolvedValueOnce({
      ok: false as const,
      error: 'already_declared' as const,
    });
    render(
      <ProfileClient
        initialProfile={null}
        initialLicences={existingLicences}
        activeBodies={activeBodies}
      />,
    );
    const select = screen.getByLabelText(/accrediting body/i) as HTMLSelectElement;
    const number = screen.getByLabelText(/membership \/ registration number|fellowship number|registration number/i) as HTMLInputElement;
    fireEvent.change(select, { target: { value: 'body-1' } });
    fireEvent.change(number, { target: { value: 'M12345' } });
    await act(async () => {
      fireEvent.submit(number.closest('form')!);
    });
    expect(screen.getByText(/already declared this licence number/i)).toBeInTheDocument();
    // List is untouched — still one row with M12345.
    expect(screen.getAllByText('M12345')).toHaveLength(1);
  });

  it('body_inactive error renders the specific "isn\'t accepting new licences" copy', async () => {
    vi.mocked(declareMyLicence).mockResolvedValueOnce({
      ok: false as const,
      error: 'body_inactive' as const,
    });
    render(
      <ProfileClient
        initialProfile={null}
        initialLicences={[]}
        activeBodies={activeBodies}
      />,
    );
    const select = screen.getByLabelText(/accrediting body/i) as HTMLSelectElement;
    const number = screen.getByLabelText(/membership \/ registration number|fellowship number|registration number/i) as HTMLInputElement;
    fireEvent.change(select, { target: { value: 'body-1' } });
    fireEvent.change(number, { target: { value: 'M12345' } });
    await act(async () => {
      fireEvent.submit(number.closest('form')!);
    });
    expect(screen.getByText(/isn’t accepting new licences/i)).toBeInTheDocument();
  });

  it('F3+F4 readiness banner: shows F3 "done" but F4 "not yet" when profile is complete and no licence is declared', () => {
    // User-lens BLOCKER guard: the pre-existing F3-only banner would turn
    // green here and lie about CPD readiness. The combined banner must
    // stay in the "not yet" tone whenever F4 is unmet.
    render(
      <ProfileClient
        initialProfile={{
          workplace_text: 'Queen Mary Hospital',
          workplace_organisation_id: null,
          position_code: 'consultant',
          position_other: null,
          profession_code: 'medicine',
          specialty_code: 'cardiac_cardiovascular',
          specialty_other: null,
          department_text: null,
          biography: null,
          expertise_codes: null,
          presentation_languages: null,
          speaker_discovery_opt_in: false,
          speaker_discovery_opt_in_at: null,
          degree_codes: null,
        }}
        initialLicences={[]}
        activeBodies={activeBodies}
      />,
    );
    // Status must NOT be in the "ready" state.
    expect(screen.queryByText(/points release automatically after check-in/i)).not.toBeInTheDocument();
    // Checklist must call out the licence gap as the remaining hurdle.
    expect(screen.getByText(/declared licence for the accrediting body/i)).toBeInTheDocument();
    // The missing licence links to the Licences section on the same page.
    expect(screen.getByRole('link', { name: 'Declare a licence' })).toHaveAttribute('href', '#licences');
  });

  it('F3+F4 readiness banner: goes green ONLY when profile + a non-terminal licence are both present', () => {
    render(
      <ProfileClient
        initialProfile={{
          workplace_text: 'Queen Mary Hospital',
          workplace_organisation_id: null,
          position_code: 'consultant',
          position_other: null,
          profession_code: 'medicine',
          specialty_code: 'cardiac_cardiovascular',
          specialty_other: null,
          department_text: null,
          biography: null,
          expertise_codes: null,
          presentation_languages: null,
          speaker_discovery_opt_in: false,
          speaker_discovery_opt_in_at: null,
          degree_codes: null,
        }}
        initialLicences={existingLicences}
        activeBodies={activeBodies}
      />,
    );
    expect(screen.getByText(/points release automatically after check-in/i)).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Declare a licence' })).not.toBeInTheDocument();
  });

  it('F3+F4 readiness banner: specialty missing alone keeps the banner in the "not yet" state (F3 gate widen)', () => {
    // dev-review finding: f3Ready predated migration 20260916020000 (F3 now
    // also requires specialty_code/specialty_other) and never checked it —
    // a profile with workplace/position/profession but no specialty would
    // have shown the green "in place" banner here, then silently failed
    // the real F3 gate at check-in. Everything else in this fixture matches
    // the green-banner test above; only specialty is missing.
    render(
      <ProfileClient
        initialProfile={{
          workplace_text: 'Queen Mary Hospital',
          workplace_organisation_id: null,
          position_code: 'consultant',
          position_other: null,
          profession_code: 'medicine',
          specialty_code: null,
          specialty_other: null,
          department_text: null,
          biography: null,
          expertise_codes: null,
          presentation_languages: null,
          speaker_discovery_opt_in: false,
          speaker_discovery_opt_in_at: null,
          degree_codes: null,
        }}
        initialLicences={existingLicences}
        activeBodies={activeBodies}
      />,
    );
    expect(screen.queryByText(/points release automatically after check-in/i)).not.toBeInTheDocument();
  });

  it('F3+F4 readiness: a lapsed licence does NOT satisfy F4', () => {
    // Non-terminal statuses (declared, verified) satisfy F4; terminal
    // states (lapsed, revoked, superseded) do not — otherwise a user
    // whose licence expired last year would trip the same silent
    // check-in gate the BLOCKER fix closed.
    render(
      <ProfileClient
        initialProfile={{
          workplace_text: 'Queen Mary Hospital',
          workplace_organisation_id: null,
          position_code: 'consultant',
          position_other: null,
          profession_code: 'medicine',
          specialty_code: 'cardiac_cardiovascular',
          specialty_other: null,
          department_text: null,
          biography: null,
          expertise_codes: null,
          presentation_languages: null,
          speaker_discovery_opt_in: false,
          speaker_discovery_opt_in_at: null,
          degree_codes: null,
        }}
        initialLicences={[{ ...existingLicences[0], status: 'lapsed' }]}
        activeBodies={activeBodies}
      />,
    );
    expect(screen.queryByText(/points release automatically after check-in/i)).not.toBeInTheDocument();
    expect(screen.getByText(/declared licence for the accrediting body/i)).toBeInTheDocument();
  });

  it('replaces the declare form with a genuine empty-state message when no bodies are open for self-declare (H5)', () => {
    render(
      <ProfileClient
        initialProfile={null}
        initialLicences={[]}
        activeBodies={[]}
      />,
    );
    // The picker + declare form should not render — a disabled picker was
    // the pre-H5 state, and it left the attendee with no explanation.
    expect(screen.queryByLabelText(/accrediting body/i)).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /declare licence/i })).not.toBeInTheDocument();
    expect(
      screen.getByText(/no accrediting bodies are open for self-declare/i),
    ).toBeInTheDocument();
  });
});

// Change email section moved to /account (AccountClient) after the user-lens
// BLOCKER 1 finding — attendees look for account controls on /account, not on
// /account/profile (professional profile). Tests for it live in
// AccountClient.test.tsx now.

// WP-B enrichment (2026-09-16) — additional appointments + society
// memberships. Profile-page-only sections, sibling to Licences.
describe('ProfileClient — WP-B enrichment sections', () => {
  const existingAppointment: AppointmentView = {
    id: 'appt-1',
    institution_name: 'Queen Elizabeth Hospital',
    title: 'Honorary Consultant',
    display_order: 0,
  };
  const existingMembership: SocietyMembershipView = {
    id: 'soc-1',
    society_code: 'HKCS',
    society_label: 'Hong Kong College of Cardiology',
    role_title: 'Fellow',
  };

  it('renders existing appointments and society memberships', () => {
    render(
      <ProfileClient
        initialProfile={null}
        initialLicences={[]}
        activeBodies={activeBodies}
        initialAppointments={[existingAppointment]}
        initialMemberships={[existingMembership]}
        societies={[{ code: 'HKCS', label_en: 'Hong Kong College of Cardiology' }]}
      />,
    );
    expect(screen.getByText('Queen Elizabeth Hospital')).toBeInTheDocument();
    expect(screen.getByText(/honorary consultant/i)).toBeInTheDocument();
    // Appears twice: once as the membership's rendered label, once as the
    // (still-selectable) dropdown option — getAllByText, not getByText.
    expect(screen.getAllByText('Hong Kong College of Cardiology').length).toBeGreaterThanOrEqual(1);
    // \bfellow\b, not /fellow/i — the section's own description text
    // ("Councils, fellowships or roles…") also contains the substring.
    expect(screen.getByText(/\bfellow\b/i)).toBeInTheDocument();
  });

  it('adding an appointment calls the action and appends the row', async () => {
    render(
      <ProfileClient
        initialProfile={null}
        initialLicences={[]}
        activeBodies={activeBodies}
        initialAppointments={[]}
      />,
    );
    const institution = screen.getByLabelText(/^institution$/i) as HTMLInputElement;
    const title = screen.getByLabelText(/^title$/i) as HTMLInputElement;
    fireEvent.change(institution, { target: { value: 'St. Teresa Hospital' } });
    fireEvent.change(title, { target: { value: 'Visiting Fellow' } });
    await act(async () => {
      fireEvent.submit(title.closest('form')!);
    });
    expect(addMyAppointment).toHaveBeenCalledWith({
      institution_name: 'St. Teresa Hospital',
      title: 'Visiting Fellow',
    });
    expect(screen.getByText('St. Teresa Hospital')).toBeInTheDocument();
  });

  it('adding a society membership calls the action and appends the row', async () => {
    render(
      <ProfileClient
        initialProfile={null}
        initialLicences={[]}
        activeBodies={activeBodies}
        initialMemberships={[]}
        societies={[{ code: 'HKMA', label_en: 'Hong Kong Medical Association' }]}
      />,
    );
    const select = screen.getByLabelText(/^society$/i) as HTMLSelectElement;
    fireEvent.change(select, { target: { value: 'HKMA' } });
    await act(async () => {
      fireEvent.submit(select.closest('form')!);
    });
    expect(addMySocietyMembership).toHaveBeenCalledWith({ society_code: 'HKMA', role_title: null });
    // Now appears twice: the dropdown option (still selectable) and the
    // newly-appended membership row — getAllByText, not getByText.
    expect(screen.getAllByText('Hong Kong Medical Association').length).toBe(2);
  });

  it('shows a genuine empty state when no societies are available to add', () => {
    render(
      <ProfileClient
        initialProfile={null}
        initialLicences={[]}
        activeBodies={activeBodies}
        societies={[]}
      />,
    );
    expect(screen.getByText(/no societies available to add/i)).toBeInTheDocument();
  });
});

// Review pick 5A, 2026-11-30: "Add a licence" opened the top of the profile.
describe('ProfileClient — the licence link target', () => {
  it('has an anchor on the Licences section', () => {
    render(<ProfileClient initialProfile={null} />);
    expect(document.getElementById('licences')?.querySelector('h2')?.textContent).toBe('Licences');
  });
});

// UI checks pick 2A, 2026-12-02: the chips sat inside a <label>, so a click on the heading ticked the first one.
describe('ProfileClient — degree chips', () => {
  const degrees = [
    { code: 'MBBS', label_en: 'MBBS' },
    { code: 'MD', label_en: 'MD' },
  ];

  it('a click on the heading changes no chip', () => {
    render(<ProfileClient initialProfile={null} degrees={degrees} />);
    const first = screen.getByText('MBBS').closest('button') as HTMLButtonElement;
    const before = first.outerHTML;
    fireEvent.click(screen.getByText('Degrees / fellowships (optional)'));
    expect(first.outerHTML).toBe(before);
  });

  it('names each chip by its own label and says whether it is selected', () => {
    render(<ProfileClient initialProfile={null} degrees={degrees} />);
    const first = screen.getByRole('button', { name: 'MBBS' });
    expect(first).toHaveAttribute('aria-pressed', 'false');
    fireEvent.click(first);
    expect(first).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('group', { name: 'Degrees / fellowships (optional)' })).toContainElement(first);
  });
});
