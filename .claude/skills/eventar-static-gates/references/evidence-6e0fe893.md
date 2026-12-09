**B1. The new gate environment runs forbidden tests.** - Why: plain `pnpm exec vitest run` includes `tests/cpd/`. With `RLS_TESTS=1`, `attendance_issuance` and `event_freeze_trigger` run. MVP plan §4 Never item 3 (bound through R2.3) forbids both: they write permanent, undeletable ledger rows.

28 rows since 15:00 UTC, last today 23:22
no test lock

23:21-23:22
A2-SHIP-,ELIG-FIX,IA,MB-ANAES,MB-PATH-,MB-PSYCH,MB-ROLET,RLS-CONF,RLS-CPD-,RLS-FREE,RLS-SEC-
tests/cpd/attendance_issuance.rls.test.ts