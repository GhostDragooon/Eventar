// Test clients + fixture users for real-DB integration tests.
// Service-role client sets up fixtures (BYPASSRLS); per-user anon clients
// authenticate with password sign-in to probe RLS as real JWTs.
import { randomUUID } from 'node:crypto';
import { createClient, type SupabaseClient } from '@supabase/supabase-js';
import { Client as PgClient } from 'pg';
import { loadEnvLocal } from './env';

loadEnvLocal();

const url = process.env.NEXT_PUBLIC_SUPABASE_URL!;
const anonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!;
const serviceKey = process.env.SUPABASE_SERVICE_ROLE_KEY!;

// Hard guard, found 2026-08-14: this suite (tests/rls, tests/audit,
// tests/cron, plus the two whitelisted tests/cpd/ files) writes real rows —
// two of the cpd files post PERMANENT, undeletable credit_ledger entries by
// design (see docs/DEFERRED.md). `.env.local` in this repo has pointed at the
// live Seoul project before; every test file imports its client from here, so
// this is the one place that can refuse to run before any client is even
// created, rather than relying on every future session remembering to check.
// Gated on RLS_TESTS — the exact condition every file's own
// `describe.skipIf(!process.env.RLS_TESTS)` already uses — because this
// module is imported unconditionally even by a bare `vitest run` that means
// to skip these files entirely; an ungated throw here would turn a graceful
// skip into a hard failure for every other test file, not just gate a real
// RLS_TESTS=1 run. Matches on 127.0.0.1/localhost — the only two forms the
// local stack's `supabase status -o env` API_URL ever takes.
if (process.env.RLS_TESTS && !/^https?:\/\/(127\.0\.0\.1|localhost)(:\d+)?(\/|$)/.test(url)) {
  throw new Error(
    `tests/helpers/clients.ts: NEXT_PUBLIC_SUPABASE_URL is "${url}", which is not the local stack. ` +
      'This suite writes permanent, undeletable rows and must never run against a hosted project. ' +
      'Point .env.local at the local stack, or export NEXT_PUBLIC_SUPABASE_URL from `supabase status -o env` before running test:rls.',
  );
}

export const admin: SupabaseClient = createClient(url, serviceKey, {
  auth: { persistSession: false, autoRefreshToken: false },
});

export type TestUser = {
  email: string;
  id: string;
  client: SupabaseClient;
};

export function createAnonClient(): SupabaseClient {
  return createClient(url, anonKey, {
    auth: { persistSession: false, autoRefreshToken: false },
  });
}

const PASSWORD = 'rls-test-Password-1234!';

export async function createTestUser(localPart: string): Promise<TestUser> {
  const email = `${localPart}@rls-test.invalid`;
  // Idempotent: delete any leftover from a crashed previous run. Direct
  // lookup, not listUsers(): that returns one page (50 of ~180 local users),
  // so a leftover past page 1 was never found and createUser then failed.
  const [leftover] = await sqlSuperuserQuery<{ id: string }>(
    'select id from auth.users where lower(email) = lower($1)',
    [email],
  );
  if (leftover) {
    // Fail visibly: an undeletable leftover (e.g. a non-cascading FK row from
    // a crashed run) otherwise surfaces as a misleading "already registered".
    const { error: delErr } = await admin.auth.admin.deleteUser(leftover.id);
    if (delErr) throw new Error(`deleting leftover ${email} (${leftover.id}): ${delErr.message}`);
  }

  const { data, error } = await admin.auth.admin.createUser({
    email,
    password: PASSWORD,
    email_confirm: true,
  });
  if (error || !data.user) throw new Error(`createUser ${email}: ${error?.message}`);

  const client = createClient(url, anonKey, {
    auth: { persistSession: false, autoRefreshToken: false },
  });
  const { error: signInError } = await client.auth.signInWithPassword({
    email,
    password: PASSWORD,
  });
  if (signInError) throw new Error(`signIn ${email}: ${signInError.message}`);

  return { email, id: data.user.id, client };
}

export async function deleteTestUser(user: TestUser): Promise<void> {
  await user.client.auth.signOut();
  const { error } = await admin.auth.admin.deleteUser(user.id); // cascades public.users
  // Not thrown (a throw here could turn unrelated green suites red), but never silent: an undeletable user
  // (a non-cascading FK row such as practitioner_licences) otherwise fails the NEXT run's createTestUser.
  if (error) console.error(`deleteTestUser ${user.email} (${user.id}): ${error.message}`);
}

// Direct superuser connection to the LOCAL Postgres, bypassing PostgREST and
// its role grants entirely — needed only for fixtures against definer-only
// tables that have no INSERT-capable RPC yet (e.g. event_occurrences: its
// sole writer is the events-insert trigger; C2 doesn't add an
// organiser-facing occurrence RPC, that's C5). `admin` (the service_role
// Supabase client) can't do this — event_occurrences table-level REVOKEs
// service_role INSERT/UPDATE/DELETE by design (Hard Rule 11).
// Mirrors scripts/demo/lib.ts's sqlLocal(): same hardcoded local connection
// string, same reasoning. Safe to hardcode here specifically because the
// module-load guard above already refuses to load this file at all when
// RLS_TESTS is set against a non-local URL — this helper is unreachable
// against a hosted project.
export async function sqlSuperuser(sql: string): Promise<void> {
  const c = new PgClient({ connectionString: 'postgresql://postgres:postgres@127.0.0.1:54322/postgres' });
  await c.connect();
  try {
    await c.query(sql);
  } finally {
    await c.end();
  }
}

// Same connection as sqlSuperuser, but for reads that need rows back —
// e.g. asserting catalog facts (pg_publication_tables, has_table_privilege)
// that PostgREST doesn't expose. Kept a separate function rather than
// widening sqlSuperuser's return type so its 9 existing fire-and-forget
// callers are untouched.
export async function sqlSuperuserQuery<T = Record<string, unknown>>(
  sql: string,
  params?: unknown[],
): Promise<T[]> {
  const c = new PgClient({ connectionString: 'postgresql://postgres:postgres@127.0.0.1:54322/postgres' });
  await c.connect();
  try {
    const res = await c.query(sql, params);
    return res.rows as T[];
  } finally {
    await c.end();
  }
}

// Unique per call. Timestamp tails (4 to 6 digits) collided with rows earlier runs left behind: attended fixtures
// carry permanent credit_ledger rows, so they cannot be deleted.
export function fixtureCode(prefix: string): string {
  return `WK-${prefix}${randomUUID().replaceAll('-', '').slice(0, 8).toUpperCase()}`;
}
