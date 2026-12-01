// Audit 2026-11-04, Low findings: compute_accreditation_credit (SECURITY DEFINER, no check inside) was callable by
// any signed-in user, which told a caller holding another user's uuid about their licence and attendance; trigger
// functions kept the default EXECUTE for PUBLIC. Migration 20261125110000.
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { createTestUser, deleteTestUser, sqlSuperuserQuery, type TestUser } from '../helpers/clients';

const FN = 'public.compute_accreditation_credit(uuid, uuid, text[], public.event_accreditation_groups)';

describe.skipIf(!process.env.RLS_TESTS)('function EXECUTE grants', () => {
  let user: TestUser;
  beforeAll(async () => {
    user = await createTestUser('fn-grants');
  });
  afterAll(async () => {
    await deleteTestUser(user);
  });

  it('a signed-in user cannot call compute_accreditation_credit (42501)', async () => {
    const { error } = await user.client.rpc('compute_accreditation_credit', {
      p_reg_id: '00000000-0000-0000-0000-000000000000',
      p_user_id: user.id,
      p_role_codes: [],
      p_grp: null,
    });
    expect(error?.code).toBe('42501');
  });

  it('only the owner and service_role hold EXECUTE on it', async () => {
    const [row] = await sqlSuperuserQuery(
      `select has_function_privilege('anon', '${FN}', 'EXECUTE') as anon,
              has_function_privilege('authenticated', '${FN}', 'EXECUTE') as authenticated,
              has_function_privilege('service_role', '${FN}', 'EXECUTE') as service_role`,
    );
    expect(row).toEqual({ anon: false, authenticated: false, service_role: true });
  });

  it('no trigger function of ours is executable by anon or authenticated', async () => {
    const rows = await sqlSuperuserQuery<{ fn: string }>(
      `select p.oid::regprocedure::text as fn
         from pg_proc p join pg_namespace n on n.oid = p.pronamespace
        where n.nspname in ('public', 'app_private')
          and p.prorettype = 'trigger'::regtype
          and not exists (select 1 from pg_depend d where d.objid = p.oid and d.deptype = 'e')
          and (has_function_privilege('anon', p.oid, 'EXECUTE') or has_function_privilege('authenticated', p.oid, 'EXECUTE'))`,
    );
    expect(rows).toEqual([]);
  });
});
