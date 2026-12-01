// Walk r5 (pick 6A): a cut or mistyped event address reached a uuid column, threw 22P02 and drew "Something broke".
// Every page under an event id must answer not-found before it queries anything.
import { vi } from 'vitest';

const { query } = vi.hoisted(() => ({
  query: vi.fn(() => {
    throw new Error('queried with an unchecked id');
  }),
}));

vi.mock('server-only', () => ({}));
vi.mock('next/navigation', () => ({
  notFound: () => {
    throw new Error('NEXT_NOT_FOUND');
  },
  redirect: (to: string) => {
    throw new Error(`NEXT_REDIRECT:${to}`);
  },
}));
vi.mock('@/lib/auth', async (original) => ({
  ...(await original<typeof import('@/lib/auth')>()),
  requireStaff: async () => ({ id: 'u1', email: 'a@b.co', role: 'organiser_admin', organisation_id: 'org1' }),
}));
vi.mock('@/lib/supabase/server', () => ({ supabaseServer: async () => ({ from: query, rpc: query }) }));
vi.mock('@/lib/supabase/admin', () => ({ supabaseAdmin: () => ({ from: query, rpc: query }) }));

import { describe, expect, it } from 'vitest';
import PosterPage from '../../(public)/events/[id]/poster/page';
import AnalyticsPage from './analytics/page';
import CheckinPage from './checkin/page';
import DetailsPage from './details/page';
import EditPage from './edit/page';
import RegistrationsPage from './registrations/page';

type Page = (props: never) => Promise<unknown>;

describe('event pages given an id that is not a uuid', () => {
  it.each([
    ['details', DetailsPage],
    ['edit', EditPage],
    ['check-in', CheckinPage],
    ['registrations', RegistrationsPage],
    ['analytics', AnalyticsPage],
    ['poster', PosterPage],
  ] as [string, Page][])('%s answers not-found before any query', async (_name, page) => {
    query.mockClear();
    await expect(
      page({ params: Promise.resolve({ id: 'not-a-uuid' }), searchParams: Promise.resolve({}) } as never),
    ).rejects.toThrow('NEXT_NOT_FOUND');
    expect(query).not.toHaveBeenCalled();
  });
});
