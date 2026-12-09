  **M3/B1 context:** Revised cards must not run `vitest run` with `RLS_TESTS=1`. Only `pnpm test:rls` sets it, under the lock.

Both blockers were one defect: my cards told agents to run a test command that writes permanent ledger rows.