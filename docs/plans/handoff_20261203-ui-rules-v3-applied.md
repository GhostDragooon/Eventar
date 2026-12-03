# Handoff 2026-12-03: UI Design Rules v3 applied to Eventar (small things)

Session task: turn Ivan's UI rules into a universal UI Design Rules v3, audit the small things (pills, icons, text, padding, spacing), get a ruling on each open decision through interactive Artifact specimens, then apply the rulings. Cards, dashboard and notifications come later (Part 6 of the rules). Master copy: `~/Downloads/UI_Design_Rules_v3.md` (Part 5.1a lists every ruling, "Open: none"). Audit Artifact: https://claude.ai/artifact/2Vcy8HE5SFbgSLe9gDKkvA.

## §0 Ivan's action list

**STATUS:** 11 commits on `main`, `42c8503` to `05f8fc8`. **Not pushed.** Nothing deployed, no migrations, no database change. The UI-rules work is not declared finished: the density, padding and fluid-type rulings are not applied (see Queued).

**Gates on `05f8fc8` (all run in this session, one at a time):** `tsc --noEmit` 0; `check:ui-colours`, `check:ui-primitives`, `check:ui-sizes` (257 files) pass; `check:ui-units` pass at 54 px against a baseline of 55; full `vitest run` 252 files, 2479 passed, 780 skipped, no flake in the last two runs (the old `MagicLinkSignInForm` flake did not fire); `next build` completed after the last commit. eslint ran on the changed folders only, not the whole repo.

**NOT RUN (never report as passed)**
- `pnpm test:rls` (no database change, so not needed for this work).
- Phone widths and touch (phone UI work stopped on your word, 2026-12-01).
- Safari and Firefox.
- A rendered check of Select, Toggle, Accordion and the disabled ghost, destructive and link buttons: nothing on a live page uses them, so only their class strings changed.
- Signed-in staff pages beyond the review-mode ones (`/dashboard`, `/events/new`); the account pages `/account/profile` and `/account/complete` redirect to sign-in in the pane, so the copied Input class strings there were checked by injecting an element with the same classes.
- A separate backtest: this work has no mutation surface; the live measurements in the dev and user lenses stand in for it.
- The wrong-door helper line (needs a real failed log-in; review mode cannot produce one).

**Decide (recommendation first)**
1. **Disabled text contrast.** Your 19B ruling gave disabled ink `#757575` on fill `#ebebeb` (light) and `#8c8c8c` on `#262626` (dark). Measured 3.86:1 in light, 4.50:1 in dark. WCAG exempts disabled text, but the rule says legible. Recommend: keep, since you ruled it. The alternative is a darker light-mode ink; it needs a render of both.
2. **Touch targets under 44px on desktop.** Header and footer text links are 22px, "Log in or sign up" 21px, dashboard row checkboxes 18px and row title links 28px. Recommend: one batch with an interactive artifact first (rule 1B, target_min 44). Same as open item 12 in PROJECT_STATE.
3. **Material font removal.** `app/fonts/MaterialSymbolsOutlined.woff2` (1.1 MB) is still preloaded and is now dead weight. The `Icon` fallback keeps it alive for any glyph name missing from the map. Recommend: remove both after one more sweep for dynamic names (icon names held in data tables); say "remove it" to start.
4. **`SaveToggleButton` shows the grey disabled look while saving** (it used to fade to 50%). This is rule 19B applied. Recommend: keep.

**Execute (only you), in order**
1. Review the 11 commits (`git log 42c8503^..05f8fc8`). Say "push" to push. Per the standing rule, a handoff-quoted go does not carry over: it must be your word in the session that pushes.

**Queued for Claude (no ruling needed)**
- Rulings 14B (comfortable and compact density), 10A (k_py 0.5625 padding), 18A (optical pill padding at call sites that are not Buttons) and 17B (stepped sizes at em breakpoints, no vw in text) are in the rules but not swept through the app. Hard-coded px sizes remain (check:ui-units baseline 55, now 54).
- 12B icon sizes were measured on six routes (`/`, `/events`, `/events/new`, `/dashboard`, `/account/sign-in`, `/login`) with 0 mismatches. Event details, check-in, registrations and the account pages were not measured.
- 1px icon and label drift on four buttons (landing "Browse accredited events", "See how it works"; `/events/new` "Add hosted by", "Add organised by").
- Wrong-door helper line: confirm it appears after two real failed log-ins.
- `check:ui-sizes` exempts any line containing `<Icon `, so a non-icon `text-[…]` on the same line passes (L4 in the dev review). Two lines combine both today (`components/dashboard/EventsHome.tsx:532-533`), both clean.
- Button's `[&_svg:not([class*='size-'])]` rules never match an `Icon` (it carries `size-[1em]`). They still serve the raw lucide svgs in the breadcrumbs, select and accordion, so they stay.

**Other sessions**
- Uncommitted files in the tree belong to peers and were not touched: `docs/crm/`, `services/rag_api/` forms work, and the `.claude/skills/` ledger files.

## What changed (by commit)

| Commit | Change | Ruling |
|---|---|---|
| `42c8503` | Disabled tokens (`--disabled-fill`, `--disabled-ink`, `--disabled-line`), `--state-pole`, Oklab hover and pressed (8% and 16%), 2px focus outline, Button and Input/Textarea primitives | 19B, 15A, 8A, 7A |
| `61504bf` | Type scale on a 1.125 ratio (14.22, 20.25, 22.78, 28.83, 36.49), line heights on a 2px grid, radii 4 to 20, stepped hero sizes | 2A, 3A, 6A, 13A, 17B |
| `28aade7` | 36 `focus:outline-none focus:ring…` sites become `focus-visible` 2px outline, offset 2 | 8A |
| `22718c0` | Disabled tokens at call sites (date and time pickers, analytics pill, email controls); five `aria-disabled:opacity-50` removed | 19B |
| `82422df` | 15 field sites `border-outline-variant` to `border-outline` (3:1) | 7A |
| `9cbc9df` | 12 copied Input class strings and Breadcrumbs focus | 7A, 8A |
| `cc031de` | One icon family: shared `components/ui/Icon.tsx` maps Material glyph names to lucide; about 150 spans in 60 files | 11B |
| `064bafe` | Icon beside a label is label size × 1.125, even px; 0 mismatches on six routes | 12B |
| `f55a92e` | Dev review H1, M1, M3: labelled icons stay visible to assistive tech, unsized icons 1.5rem, bookmark fill | review |
| `3555bb5` | Base `:focus-visible` 2px outline for every control without its own style (was Chrome's 1px, about 2:1 contrast) | 8A, user review F1 |
| `05f8fc8` | Sign-in keeps the typed email, refocuses, `aria-invalid` and `aria-describedby` on error; select, toggle, accordion and 12 sites swap `opacity` for disabled tokens; ghost, destructive, link disabled states | 19B, review M4, M5 |

## Facts worth keeping
- **Tailwind and the tokens.** `disabled:text-disabled-ink!` in `components/ui/button.tsx` is important on purpose: 14 call sites force `text-on-primary!`, which tailwind-merge keeps next to `text-label-md`. Error outlines need `focus-visible:outline-error!` because `outline-error` sorts before `outline-ring` in the generated CSS.
- **Colour transitions are 150 ms.** Wait for them before reading computed colours or taking a frame.
- **Stale dev CSS.** After editing `app/globals.css` the :3100 server kept serving the old stylesheet; touching the file did not help. Stop your own server by PID and start it again, then re-read.
- **React resets an uncontrolled form after its action completes**, which emptied the sign-in email on a failed attempt. A controlled field fixes it.
- **Icon contract.** `Icon` takes the old Material glyph name, renders 1em (1.5rem when no size class), `data-icon={name}` on the svg. Tests read `data-icon`, not the glyph word. An unmapped name falls back to the Material span and warns once in development; none fired on 11 routes.
- **Lucide has no FILL axis.** `svg.lucide[data-fill='1']` fills with `currentColor`; use it for the saved bookmark. A filled `check_circle` would hide its tick, so state there stays shape-based.
- **Review process.** A dev lens and a separate user lens ran on `42c8503^..HEAD`. The dev lens found 1 high and 4 medium issues; the user lens found the focus-ring gap and the sign-in error. All high and medium findings that were regressions are fixed; the table above names them.
- **Graphs, closing steps.** Repo graph: bare `graphify update .` at `05f8fc8` (12112 to 12256 nodes, 12123 to 12764 edges, INFERRED 115 to 154). Vault: new note merged with `merge-vault-note.py` (925 to 926 nodes, 1598 to 1601 edges, INFERRED 144 unchanged), then `graphify cluster-only .` (66 communities; curated backup in the vault's `graphify-out/2026-12-03/`).

Closing: repo graph done (2026-12-03) · vault note done (20 — Roadmap/UI Rules v3 Applied (2026-12-03).md) · vault graph done (2026-12-03)
