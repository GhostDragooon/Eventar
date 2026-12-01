// Audit 2026-11-04 (Low): a user could clear their own deleted_at / pseudonymised_at, and could file a dispute with
// the resolver columns already filled in. Migration 20261125120000 limits both to named columns (grant level).
// A row-level policy also answers 42501, so each refusal asserts "permission denied" (the grant), not just the code.
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { createTestUser, deleteTestUser, sqlSuperuserQuery, type TestUser } from '../helpers/clients';

describe.skipIf(!process.env.RLS_TESTS)('self-write column grants', () => {
  let user: TestUser;
  beforeAll(async () => {
    user = await createTestUser('self-write-cols');
  });
  afterAll(async () => {
    await deleteTestUser(user);
  });

  it.each([
    ['deleted_at', null],
    ['pseudonymised_at', null],
    ['created_at', '2000-01-01T00:00:00Z'],
  ])('a user cannot write their own users.%s', async (column, value) => {
    const { error } = await user.client.from('users').update({ [column]: value }).eq('id', user.id);
    expect(error?.code).toBe('42501');
    expect(error?.message).toMatch(/permission denied/);
  });

  it('a user can still write their profile columns', async () => {
    const { data, error } = await user.client.from('users').update({ preferred_name: 'Cols' }).eq('id', user.id).select('preferred_name');
    expect(error).toBeNull();
    expect(data).toEqual([{ preferred_name: 'Cols' }]);
  });

  it.each(['status', 'resolution_reference', 'resolved_by', 'resolved_at', 'resolution_note'])(
    'a user cannot file a dispute with %s already set',
    async (column) => {
      const { error } = await user.client.from('credit_disputes').insert({
        ledger_entry_id: '00000000-0000-0000-0000-000000000000',
        raised_by: user.id,
        reason: 'grant probe',
        [column]: column === 'status' ? 'open' : null,
      });
      expect(error?.code).toBe('42501');
      expect(error?.message).toMatch(/permission denied/);
    },
  );

  it('the three columns a user raises a dispute with stay granted', async () => {
    const [row] = await sqlSuperuserQuery(
      `select has_column_privilege('authenticated', 'public.credit_disputes', 'ledger_entry_id', 'INSERT') as ledger_entry_id,
              has_column_privilege('authenticated', 'public.credit_disputes', 'raised_by', 'INSERT') as raised_by,
              has_column_privilege('authenticated', 'public.credit_disputes', 'reason', 'INSERT') as reason`,
    );
    expect(row).toEqual({ ledger_entry_id: true, raised_by: true, reason: true });
  });
});
