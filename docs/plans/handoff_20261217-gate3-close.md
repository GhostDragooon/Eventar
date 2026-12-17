# Handoff 2026-12-17: B9 Gate 3 close

## §0 Ivan's action list

**Decide**
1. Gate 3 shipped? It is yours to confirm after the Word check below.
2. Gate 4 order. Recommendation: G4-12 (scope check rejects ordinary queries) first, because it hurts Gate 2 users. It is a new configuration and needs a new holdout.

**Execute**
1. Open `scratch-demo/e2e-out/filled.docx` in Word. Confirm the box on "Hybrid" shows ticked, and Online and Face-to-Face do not. Nobody has seen that glyph rendered.
2. Read each filled value against its source quote. Verification proves provenance and placement, not meaning.
3. Nothing is pushed. Branch `rag-build`, local commits through `ccfe6839` plus the closing commit.

**Queued for Claude**
- G4-1 to G4-5 (Q58), G4-6 to G4-14 (Q61 addenda): recompute derived values in `trace`; version the contract and form with hashes in a manifest; contact placement (G4-8); `passed` vs blank required fields (G4-9); run time (G4-10); console and errors (G4-11); scope regression (G4-12); small items (G4-13); extraction fragility (G4-14).

**Other sessions**
- Peer edits in the main tree (`.claude/skills/*`, `B9-S5-PARSERS.md`) are not mine and are untouched.
- Local Supabase stack is stopped. Ollama (`llama3.2:3b`) was started by you and is still running.

## Result
`make e2e-hkcp`: all 10 checks true, `passed: true`, `filled.docx` written. 18 fields filled, 21 dossier keys and 32 form fields in REVIEW_REQUIRED. 17 values right, 1 placement defect (G4-8: F02 is `Dr. Test Contact`). B14 is 8.00, capped from 8.75; `report.json` records `capped_from`.

Commits (local): `316b560f` preconditions, `d98098b8` Gate 3 core, HKAM rules commit, `514f7beb` e2e tightening, `ccfe6839` review fixes.

Preconditions (Q60): exact alias match with lead words, reranker needs a minimum, short-pool warning. Tune rerun: 136 cases, 0 status changes. Holdout untouched.

## Checks run
- Suite: 926 passed, 5 failed, 3 xfailed. The 5 are the known ids: `test_embed_integration` (`test_build_fills_only_the_named_version`, `test_build_refills_a_deleted_row`, `test_reingest_leaves_old_rows_out_of_present`) and `test_hybrid_integration` (`test_assigned_org_gets_hybrid_then_lexical_after_close`, `test_evaluation_override_works_with_no_assignment`). Ruff clean on changed files.
- ponytail-review ran: net 0 lines (one comment tidied) on the review-fix diff; earlier diffs: net 0 and one cut.
- Dev review (separate agent): 4 wrong-value paths and 1 traceability gap, all fixed and tested in `ccfe6839`; scope regression and small items logged G4-12, G4-13.
- User review (separate agent): placement defect G4-8; `passed` meaning G4-9; run time G4-10; console G4-11; fragility G4-14. None changes a value, so none fixed now.
- Backtest: `make e2e-hkcp` against the real Ollama model, the real HKCP form and PDFs, LibreOffice 26.8.3.1 render. Rollback `supabase/rollbacks/20261217-chunk-version-v2.down.sql` tested earlier in one transaction (caveats in Q61).
- Cost of the fixes: 3 fields moved from filled to review (A02, B11, D21).

The vault graph refresh used the merge path plus `graphify cluster-only .` (backup in the vault's `graphify-out/2026-12-17/`); nodes 937 to 938, links 1630 to 1632, INFERRED unchanged at 144. Repo graph: 14195 to 14275 nodes, INFERRED 770 to 788.

Closing: repo graph done (2026-12-17) · vault note done (20 — Roadmap/B9 Gate 3 — Official-Form Fill End to End (2026-12-17).md) · vault graph done (2026-12-17)
