/** @vitest-environment jsdom */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';

vi.mock('./orgActions', () => ({ completeOrgOnboarding: vi.fn(async () => ({ ok: true as const })) }));
vi.mock('next/navigation', () => ({ useRouter: () => ({ refresh: vi.fn() }) }));

import { completeOrgOnboarding } from './orgActions';
import { OrgOnboardingClient } from './OrgOnboardingClient';

afterEach(cleanup);

// UI checks picks 1A and 2A, 2026-12-02: each chip group sat inside a <label>, so a heading click ticked the first chip.
describe.each([
  ['Professions served (optional)', 'Medicine'],
  ['Specialties served (optional)', 'Cardiology'],
])('OrgOnboardingClient — %s', (heading, firstChip) => {
  const mount = () =>
    render(
      <OrgOnboardingClient
        contactEmailDefault="org@example.test"
        professions={[{ code: 'med', label_en: 'Medicine' }, { code: 'nur', label_en: 'Nursing' }]}
        specialties={[{ code: 'car', label_en: 'Cardiology' }, { code: 'gen', label_en: 'General Medicine' }]}
      />,
    );

  it('a click on the heading changes no chip', () => {
    mount();
    const first = screen.getByText(firstChip).closest('button') as HTMLButtonElement;
    const before = first.outerHTML;
    fireEvent.click(screen.getByText(heading));
    expect(first.outerHTML).toBe(before);
  });

  it('names each chip by its own label, toggles it, and does not submit the form', () => {
    mount();
    const first = screen.getByRole('button', { name: firstChip });
    expect(first).toHaveAttribute('aria-pressed', 'false');
    fireEvent.click(first);
    expect(first).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('group', { name: heading })).toContainElement(first);
    expect(first).toHaveAttribute('type', 'button');
    expect(completeOrgOnboarding).not.toHaveBeenCalled();
  });
});
