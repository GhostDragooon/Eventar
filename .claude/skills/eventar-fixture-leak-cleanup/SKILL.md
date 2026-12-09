---
name: eventar-fixture-leak-cleanup
description: Use when test fixtures leak rows into the local DB: ZZ- titles, B9S1A org slugs, staff names or auth emails left after a run.
category: verification
---

# Clean leaked test fixtures: count in a rolled-back dry run, then commit

Delete leaked fixtures only after a rolled-back dry run has printed the planned counts, and only inside the set bounded by the run's start time and the fixture prefix. Start from `templates/clean-fixture-leaks.sql`. Run it against 127.0.0.1:54322 only.

- Scope: rows created after the run started AND carrying the fixture title prefix or email domain. Older rows and unprefixed rows are drift to report, not delete.
- Dry run first: the file ends in `rollback;`. Read the planned and left counts. Then commit a copy whose last line is `commit;`. Never run a delete you have not counted.
- Fixture prefixes are not only `ZZ-`. The B9 RAG suite uses `B9S1A` (org slugs `b9s1a-…`, staff names `B9S1A…`). On 2026-11-30 its leftovers from earlier runs read 6 orgs by slug and 2 staff by name. After any `pnpm test:rls` run, count each suite's prefix in `organisations.slug`, `staff.full_name` and `auth.users.email`. Find the prefix in the suite's test file before counting. Report non-zero leftovers as drift, by name.
- `pnpm test:rls` writes permanent `credit_ledger` rows. One run on 2026-11-30 moved the count from 1757 to 1760. Count before and after the run, report the delta, and never delete them (CLAUDE.md hard rule 11).
- Find dependent tables from `information_schema.columns` on each run. Cast `::text` on both sides of every user_id comparison: `auth.refresh_tokens.user_id` is varchar, and `user_id in (select id from lu)` fails with `operator does not exist: character varying = uuid`.
- Never delete from `credit_ledger` or `audit_events` (Hard rule 11). If a leaked row is referenced by `credit_ledger`, stop and ask Ivan. If only `audit_events` reference the fixture, do not delete it: soft-delete the fixture (below) and name the audit residue.
- Do not set `session_replication_role = replica` to get past FK or trigger order: it switches off the triggers that guard invariants. If a delete hits an FK, delete that child first and re-run the dry run. If the blocking child is itself permanent, or its delete is refused, stop the hard delete and soft-delete the fixture events instead: `update events set deleted_at = now() where title like 'ZZ-%' and deleted_at is null;` inside `begin; ... commit;`. Recount with `deleted_at is null` as the filter. Name the hidden rows and the audit residue in the hand-back. Hiding is not clearing: the rows stay in the database.
- After COMMIT, recount and name what remains. A count that differs from the last baseline is drift to report, not zero.
- `audit_events` grows during any run that another session shares the DB with. Attribute audit rows to fixtures by their fixture id or title, not by the count delta. Report the unattributed remainder by name as drift, and never delete it.
- Stop leaks at the source: wrap every `afterAll` cleanup delete in `mustDelete(...)` from `tests/helpers/mustDelete`. A bare `admin.from(...).delete()` returns an error nobody reads, so the fixture stays behind.
- Manual state toggles for a frame or a refusal test (soft-delete a fixture event, set a fixture staff role to force a real refusal) run inside try/finally. Restore the prior value by query, then read it back: `deleted_at` to null, the role to the value it had before. Record each restored row in the hand-back. A toggle left set is a leak of this same class.
- Delete children before parents in teardown. `practitioner_licences` goes before `accrediting_bodies` because its user FK is NO ACTION; then the body; then the auth user.
- An auth user that a backtest created through the real sign-in action is a fixture too. Look up its id in `auth.users` on 127.0.0.1:54322, then `DELETE $API_URL/auth/v1/admin/users/<id>` with the local service-role key from `supabase status -o env`. Expect HTTP 200, then recount the address. Never read the key from `.env.local`.
