# Handoff 2026-12-17: B9 Gate 2 close

## §0 Ivan's action list

**Decide**
1. Gate 4 scope: do G4-1 (coverage 0.784 on holdout against 0.85) and G4-4 (scope and key defects) come first? Recommendation: G4-4 first, because it creates false abstentions on legitimate questions. Any fix makes a new configuration, and the holdout is spent: it needs new holdout cases.
2. Authorise authoring more unanswerable cases (G4-2). The 9-case holdout can show at best "up to 28%".

**Execute**
1. Nothing is pushed. Push only when you say so. Branch `rag-build`, local commits through `1a7268b2`.
2. Review `supabase/rollbacks/` (a new directory convention I introduced).

**Queued for Claude**
- G4-1 to G4-5 in Decisions Log Q58.
- Gate 3: `make e2e-hkcp`, 8-hour cap in a versioned rule config, HKAM portability, pinned LibreOffice.

**Other sessions**
- Peer edits in the main tree (`fill_docx.py`, `test_fill_docx.py`, `B9-S5-PARSERS.md`, `.claude/skills/*`) are not mine and are untouched.
- Docker and Supabase local stack are still running (started earlier by me).

## Result

Frozen configuration (commit `f3062963`, config hash `3b8b25d655278ebc6e529fb6d3802e8699371734468e1bb691c7f184448de70c`): arctic dense + word search by RRF, MiniLM reranker over the fused top 20, scope check, query-key span check, reranker minimum 2.85.

| | Tune (136) | Holdout (60, run once) |
|---|---|---|
| R@5 / MRR@10 | 0.971 / 0.895 | 0.980 / 0.922 |
| Unanswerable false passes | 2/17 (v1-0120, v1-0122); upper bound 0.326 | 0/9; upper bound 0.283 |
| Answerable coverage | 104/119 = 0.874 | 40/51 = 0.784 |
| False-pass rate (all cases) | 2/136 | 0/60 |

Targets: R@5 ≥ 0.90 met; false-pass 0 met on holdout but not shown (tune 2/17, bound 28%); coverage ≥ 0.85 met on tune, **missed on holdout**. Holdout abstentions: 11 answerable (LOW_CONFIDENCE): v1-0012, 0028, 0029, 0056, 0071, 0073, 0095, 0096, 0098, 0099, 0100. Holdout recall miss: v1-0138. Unanswerable v1-0109 stopped by the key check; the other eight by LOW_CONFIDENCE.

Live API matched the emulation on tune: 0 status mismatches, 119/119 identical top 5.

## Checks run
- Suite: 874 passed, 7 skipped, 5 deselected, 3 xfailed. Ruff clean on changed files.
- ponytail-review ran: net -1 line (applied).
- Dev review: block verdict on scope and key defects, recorded as G4-4, not fixed. User review: README fixed; response detail field recorded as G4-5.
- Backtest: live API against the local database, tune and holdout, fixture user torn down (rows left 0).

The vault graph refresh used the merge path plus `graphify cluster-only .` (backup in the vault's `graphify-out/2026-12-17/`); nodes 936 to 937, links 1628 to 1630, INFERRED unchanged at 144. Repo graph: 13996 to 14195 nodes, INFERRED 698 to 770.

Closing: repo graph done (2026-12-17) · vault note done (20 — Roadmap/B9 Gate 2 — Frozen Configuration and Holdout (2026-12-17).md) · vault graph done (2026-12-17)
