import { configDefaults, defineConfig } from 'vitest/config';
import path from 'node:path';

// These files run DDL inside a transaction or hold registration row locks across transactions. Run beside other
// files they deadlock, so they run last, one at a time, under `vitest run` and `pnpm test:rls` alike.
// A new test file that holds row locks across transactions goes in this list.
const LOCK_HOLDING = [
  'tests/audit/chain_timezone.test.ts',
  'tests/rls/registration_contact_edit.rls.test.ts',
  'tests/rls/event_soft_delete_privacy.rls.test.ts',
  'tests/rls/registrations_link_immutability.rls.test.ts',
  'tests/rls/registrations_insert_forgery.rls.test.ts',
  // Drops the one-group-per-body index for part of its run; a parallel file then fails its ON CONFLICT with 42P10.
  'tests/cpd/attendance_issuance.rls.test.ts',
];

// node_modules/dist are excluded by default; spawned-session worktrees under .claude/ carry a full repo copy and
// would double every test.
const EXCLUDE = [...configDefaults.exclude, '**/.next/**', '.claude/**'];

export default defineConfig({
  resolve: {
    alias: {
      '@': path.resolve(__dirname, '.'),
    },
  },
  test: {
    setupFiles: ['./vitest.setup.ts'],
    projects: [
      { extends: true, test: { name: 'parallel', exclude: [...EXCLUDE, ...LOCK_HOLDING], sequence: { groupOrder: 0 } } },
      {
        extends: true,
        test: { name: 'serial', include: LOCK_HOLDING, exclude: EXCLUDE, fileParallelism: false, maxWorkers: 1, sequence: { groupOrder: 1 } },
      },
    ],
  },
});
