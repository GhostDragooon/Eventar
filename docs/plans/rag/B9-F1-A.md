# B9-F1-A forms schema and grant tests

STATUS: DONE. Cards and approval holes committed 2026-11-30 (`ee2dd51`); version order, link and unlink committed in `c196d6e`; all pushed and on Seoul through `20261126150000` since 2026-12-01 (reported by session [MVP readiness walk]). **Retire (`20261126160000`) is committed (`d553d10`) and pushed 2026-12-01; on Seoul since 2026-12-02.** CI `replay` and `ledger-tests` passed on `f839247` (run 46680179909). Run, mutant and gate notes below say what was true when each step ran.

Changed: `supabase/migrations/20261126100000_rag_forms_schema.sql`, `20261126110000_rag_forms_definer_functions.sql` (spec text, byte-compared); **`20261126120000_rag_forms_approval_guards.sql`** (replaces `rag_approve_form_map` and `rag_add_form_field_citation`); `supabase/seed.sql` (final `-- B9 forms.` block only); `scripts/ci/replay-and-verify.sh` (check 7); `tests/rls/rag_audited_table_writes.rls.test.ts`; `tests/rls/rag_read_scope.rls.test.ts` (its `mustDelete` hunk is older work); `docs/db/SCHEMA_SUMMARY.md` (generated; also lists another session's four `20261125*` migrations); this file. Later, committed in `c196d6e`: `20261126130000_rag_forms_version_order.sql`, `20261126140000_rag_forms_revision_link.sql`, the `-- B9 revision links.` seed block, check 7 table list, tests, card B9-F2-A.

What approval now refuses:
1. An older draft after a newer map version of the same template version was approved, also when that newer map is now superseded.
2. A draft on a template version that is superseded, withdrawn, archived or outside its effective dates.
3. A map whose cited chunk text changed after the citation was added. A citation now stores the SHA-256 of the quoted chunk text; `chunks.content_sha256` plays no part.
4. (`20261126130000_rag_forms_version_order.sql`, Ivan 2026-11-30: "Yes, refuse it") A map on an older version once a newer version **of the same document** has an approved or superseded map. Newer = later `effective_from` when both are set and differ, else later upload (implementer's choice, veto-able). The check locks every version of the document. **Replaced 2026-12-03 (`20261203100000`, ruling 2c): newer = later `effective_from` alone; two versions with a missing or equal date are refused; a version whose latest approval row is `withdrawn` takes no part (2b). Hand-back: `B9-rulings-2-3-5.md`.**
5. (`20261126140000`) A map on a form that has a newer **linked revision** with an approved or superseded map.

Revision links (`20261126140000`, Ivan 2026-12-01: "Yes, link them"):
- `rag_link_form_revision(version of the new PDF, template of the old form, actor, role)`, `eventar_staff` only, writes one `document_relationships` `supersedes` row and one `rag_form_revision_linked` audit event. A repeat returns the same id and audits nothing.
- Refuses: unknown ids, a family other than `template_form`, the same document, another body or scope, a loop, a second revision of one form, a second predecessor.
- Approving a map retires approved maps of every older form in the chain. Linking does the same at once when the new side already has an approved map.
- A global advisory lock (`rag_form_revisions`) serialises link and approval.
- `service_role` can no longer insert, update or delete `document_relationships` (Hard Rule 11; changes the Stage 1 grant posture). Matrix row, seed block and CI check 7 added. `rag_form_chain` is executable by no API role.
- Card B9-F2-A: `register --supersedes <template-id>`; `show` adds file name and declared version; teardown deletes `document_relationships`.
- Implementer's choices, veto-able: the grant revoke; one predecessor and one successor per form; same body and scope; retire at link time; the global lock.

Revision unlink (`20261126150000`, Ivan 2026-12-01: "Yes, add unlink"):
- `rag_unlink_form_revision(template of the replaced form, reason, actor, role)`, `eventar_staff` only, `service_role` execute only. Removes the `supersedes` row that replaces that form and returns its id. Audit `rag_form_revision_unlinked`: reason and the removed row.
- Retired maps stay `superseded`. Staff create and approve a new draft.
- Refuses: another actor role, a blank reason, an unknown template, a form with no revision.
- Implementer's choices, veto-able: the row is deleted (history lives in the audit chain); the replaced form's template id names the link.

Retire (`20261126160000`, Ivan 2026-12-01: "Yes, after commit"; committed and pushed 2026-12-01; on Seoul since 2026-12-02):
- `rag_retire_form_map(template, reason, actor, role)`, `eventar_staff` only, `service_role` execute only. Turns one `approved` map into `superseded`; hash and approver stay. Audit `rag_form_map_retired`: document version, map version, map hash, reason.
- Takes the same lock as link, unlink and approval. Changes no blocking rule and records no withdrawal.
- Refuses: another actor role or no actor, a blank reason, an unknown template, a map that is not approved.
- Implementer's choices, veto-able: one template per call; retire cannot be undone (a new map is created and approved).
- Card B9-F2-A: `retire --template-id --reason`; the "withdrawn revision" procedure is rewritten.

Applied: `supabase migration up --local`. `20261126120000` was then edited (review fix) and re-applied with `psql --single-transaction`; local migration history holds its first text; database functions match the file [X]. Seoul not touched. Execute on both functions: `service_role` only [X]. `service_role` insert on the three form tables: `f` [X].

`pnpm test:rls` runs: 18, all under the lock.

| Run | Purpose | Result [X] |
|---|---|---|
| 1 | fail first, cards | 21 failed, 628 passed, 31 skipped (expected RAG failures, 4 audit-chain timeouts) |
| 2 | grant injected | 1 failed (the injected grant), 679 passed; revoked |
| 3 | card final | 680 of 680 |
| 4 | fail first, three holes | 9 failed (the 9 new refusals), 681 passed |
| 5 | after the migration | 690 of 690 |
| 6 | fail first, citation hash | new case failed as expected; also 1 test timeout (5 s) and 1 hook timeout (10 s) under load, 24 skipped |
| 7 | final | 694 of 694 |
| 8 | fail first, version order | 8 failed: the 7 new refusals and 1 audit-chain statement timeout (57014); 694 passed |
| 9 | after `20261126130000` | 702 of 702 |
| 10 | fail first, revision links | 16 failed: the 14 new checks and 2 load timeouts; 701 passed |
| 11 | after `20261126140000` | 717 of 717 |
| 12 | 3 tests added | 720 of 720 |
| 13 | 2 tests added after the dev review | 722 of 722 |
| 14 | fail first, unlink | 7 failed (the 7 new checks); 722 passed |
| 15 | after `20261126150000` | 729 of 729 |
| 16 | fail first, retire | 7 failed (the 7 new checks, function not found); 729 passed |
| 17 | after `20261126160000` | 736 of 736 |
| 18 | audit actor and organisation test added | 737 of 737 |

Mutants, rolled back [X]: 12 of 12 guard clauses killed; version order: 8 of 8 killed, and removing the version lock let a second session edit dates mid-approval.
Two sessions [X]: while an approval is open, withdrawing the template version and approving the older map both block; rewriting the cited chunk goes through (see Not covered). Run before the citation-hash edit; the lock statements did not change.
Backtest, rolled back [X]: every earlier refusal still fires; supersede and audit payload correct; chain 0 broken.

Gates, committed cards: tsc 0 · eslint 0 errors, 11 warnings · vitest 248 files passed, 67 skipped; 2431 passed, 737 skipped · build 0 [X]
Gates with refusal 4: tsc 0 · eslint 0 · **vitest NOT CLEAN**: 2441 passed, 6 failed, 745 skipped at load 13 to 19; the 6 files rerun alone 67 of 67 · build 0 [X]
Reviews of refusal 4: dev lens no blocker, 2 major. User lens 1 blocker (revision = new document), 3 major.
Revision links [X]: 21 of 21 clause mutants killed, rolled back. Two sessions, 6 of 6: with both functions intact the second session waits on the revision lock; without the lock in either one it waits on the audit chain lock, after its checks ran.
Gates with refusal 5, on `HEAD` plus the changed test file (a peer session was editing the tree, so the shared tree was not gated): tsc 0 · eslint 0 errors, 11 warnings · **vitest NOT CLEAN**: 2309 passed, 4 failed, 740 skipped; the 3 failing files (`PublishDraftButton`, `NewEventForm`, `MagicLinkSignInForm`) rerun alone 96 of 96 · build 0. After the last 2 tests: tsc 0, eslint 0 on that file.
Backtest of the link: `test:rls` calls both functions through PostgREST as `service_role` and reads rows and audit payloads back.
Reviews of refusal 5: separate dev and user agents. Dev lens: no blocker, 1 major (no undo). User lens: 3 blockers (wrong link, wrong direction, retracted revision), all the missing undo.
Unlink [X]: 11 of 11 clause mutants killed, rolled back; two sessions 4 of 4 (waits on the revision lock; without it, on the audit chain lock). tsc 0 and eslint 0 on the test file; vitest and build not re-run for it (no application code changed).
Reviews of the unlink: dev lens no blocker, no major (220 random rolled-back operations, never two approved maps in a chain). User lens 2 blockers in card procedures (restore of a cited map; a withdrawn revision), 4 major; card text changed for all that need no ruling.
Retire [X]: 14 of 14 clause mutants killed, rolled back; two sessions 4 of 4 (waits on the revision lock; without it, on the audit chain lock). `has_function_privilege`: anon f, authenticated f, service_role t. tsc 0 and eslint 0 on the test file; vitest and build not re-run (no application code changed).
Reviews of retire: separate agents. Dev lens: no blocker, no major, 5 minor. User lens: 2 blockers and 6 major in the card procedure; card text changed for all that need no ruling. The new card text was not re-probed.
Python gates: pytest 146 passed / 0 failed / 1 skipped (S2-A tree, unchanged since)

Reviews of `20261126120000`: dev lens and user lens, separate agents, no blocker. Fixed: a stored chunk hash that disagreed with its text could block every approval, or let a rewrite through; two missing test cases.

Not covered, revision links (reviewer-executed unless marked [I]):
- Undo exists since `20261126150000`. A retired map still has to be created and approved again.
- ~~A map with a field that needs a citation cannot be restored~~ `cite` added 2026-12-03 (a map export is still missing; `show` prints each citation's chunk id and quote).
- Registering the same PDF under another `declared_version` gets past the out-of-effect refusal [reviewer X].
- Unlink takes only the replaced form's template id, so a stale re-run can remove a newer, correct link. The command prints the removed pair; nothing asks to confirm.
- Not asserted in the suite: a same-document row during unlink (mutant killed outside it), approval after a middle split, audit actor and organisation.
- Retire does not record a withdrawal. `withdraw-document` (2026-12-03) calls `rag_record_document_approval(..., 'withdrawn')`, which stops a new map until the version is approved again.
- ~~No card command lists a document's templates, shows links or shows effective dates~~ `show` does since 2026-12-03 (approved template ids of the file, links, dates).
- `unlink` before `retire` is accepted and can end with two approved forms; only the card text orders the two [reviewer X].
- `retire` on the old form, when the revision was never approved, succeeds and leaves no approved form [reviewer X].
- Linking after a retire keeps the old map approved and refuses a corrected new map for the old form [reviewer X; the refusal I]. The card says not to link the withdrawn PDF again.
- Versions of one document: after retiring the newer one, the older one stays refused and unlink does not apply [reviewer X].
- Refusals still say a newer map "has an approved map" when that map is retired.
- A revision registered without `--supersedes` is silent: both forms can be approved. A re-saved old PDF has new bytes and is unlinked too.
- A middle edition that arrives late cannot be inserted into a chain. Card F2-A now gives the unlink and relink order.
- Body and scope are checked at link time only. `service_role` can still update `documents.body_id`; approval then retires the other body's map. No code writes that column [I].
- Two global forms with no `body_id` link to each other. The planned `register` always sends a body [I].
- The function returns only the relationship id. Refusals name no blocking template.
- Nothing tests the advisory lock in the committed suite.

Not covered, earlier:
- A chunk or cited rule version changed during or after approval: not locked. The map hash pins the cited text hash.
- Advance approval: a template version that starts tomorrow is refused. Dates are UTC `current_date`, so a version effective today in Hong Kong is refused until 08:00.
- Refusals name no field or citation. A staff member cannot find the stale citation from the message.
- Refusal 4 alone does not cover a publisher revision (refusal 5 covers a linked one). Card B9-F2-A `register` keys a document on the PDF SHA-256, so new bytes make a new document; two such documents can both hold approved maps. Confirmed in the card text and `rag_create_form_template` (template hash comes from the document) [I]; two documents approved side by side [reviewer X].
- ~~A withdrawn newer version still blocks the older one~~ fixed 2026-12-03 (2b; `withdraw-document` records the withdrawal).
- ~~An older edition uploaded later with no `effective_from` counts as newer~~ fixed 2026-12-03 (2c: refused; `register --effective-from`).
- ~~Mixed dated and undated versions can order in a circle~~ fixed 2026-12-03 (2c). Refusal 4 does not read `document_relationships`. Dates edited after approval are not rechecked.
- The new refusal names no blocking version and no next step.
- ~~`service_role` can set `document_versions.review_status` directly~~ revoked 2026-12-03 (ruling 3, `20261203100000`; insert and update).
- Older minors: blank quote `' '` accepted; duplicate `pdf_field_name`, condition cycles and a wrong registry version accepted; raw constraint names on duplicate or malformed citations.
- No RLS test for cross-organisation citation or approval-time source ineligibility (backtest covers both).

Deviations: gates ran on an rsync copy; `--maxWorkers=4` and `--reporter=verbose`; two test timeouts raised (20 s describe, 30 s hook).
Needs from other cards: B9-F2-A has no command that adds a citation. The ingestion card must define `chunks.content_sha256` (forms no longer depend on it).
Executor: Claude Sonnet 5.5, Claude Code
Committed: 2026-11-30 on `main`; pushed 2026-12-01.
Fixtures created: none left in tables. **One permanent local audit row** (`body_rule_content_changed`, body `BTF2-BODY`, since deleted): the two-session probe committed a body insert, which a trigger audits. 6 `b9s1a-r-*` organisations and 2 staff rows dated 2026-11-21 predate this card.
Suggested commit message: `feat(rag): B9-F1-A form template schema, definer functions, approval guards and tests`
