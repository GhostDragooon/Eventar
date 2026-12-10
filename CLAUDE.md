# CLAUDE.md — Eventar repo

> **For Claude (any session, any subagent): READ THIS BEFORE TOUCHING ANY CODE.**
> **Also read `AGENTS.md`** (shipped by Next 16 scaffold) — it warns that Next 16 has breaking changes vs training data. ==Verify Next-specific APIs against `node_modules/next/dist/docs/` before writing any code that uses them.==

---

# Coding Behavior Contract (14 Rules)

## Core
1. Think before coding. State your assumptions. Surface tradeoffs.
   Ask before guessing. Push back when a simpler approach exists.
2. Simplicity first. Minimum code that solves the problem. No
   speculative features. No abstractions for single-use code.
3. Surgical changes. Touch only what is asked. Do not "improve"
   adjacent code, comments, or formatting. Match existing style.
4. Goal-driven execution. Define success criteria and loop until
   verified. Report against those criteria, with a short note at each milestone or decision point.
5. Do not make the model do non-language work. Retry policies,
   routing, escalation thresholds belong in deterministic code.
6. Hard token budgets, no exceptions. Stop and ask if a task is
   trending past its budget.
7. Surface conflicts, do not average them. If two parts of the
   codebase disagree, flag the disagreement and ask which to follow.
8. Read before you write. Understand adjacent code (the file and
   nearby siblings) before adding new code.
9. Tests are required but are not the goal. A passing test that
   tests nothing useful is a failure. Tests must check behavior.
10. Long-running operations require checkpoints. After every
    significant step, summarize what was done and confirm before
    proceeding.
11. Convention beats novelty. In an established codebase, match
    the existing pattern even if a "better" one exists.
12. Fail visibly, not silently. Surface every skipped record,
    every rolled-back transaction, every constraint violation.
    Never report success when something was bypassed.
13. Default to expanding the mental model, not redirecting the
    action. When the user mentions work outside the active phase,
    treat it as a forward-looking constraint to hold in mind on
    the current build — NOT as consent to switch what you are
    building. Confirm explicitly before changing the active task.
    Active phase + carried-forward considerations live in
    `docs/plans/PROJECT_STATE.md`. Get it from the graphify context
    first (injected at session start; `/graphify query` for more).
    Open the file itself only when the graph lacks the answer, or
    before you edit it.
14. Investigate before you escalate. When a bug, issue, correction
    or flag surfaces — your own, a review agent's, a lint rule's,
    a user report — dispatch an agent to establish (a) whether it
    is actually valid, (b) its full extent, and (c) a proposed
    mitigation or fix, BEFORE presenting the case to Ivan. Bring
    him the investigated case, not the raw finding.
    Why: a finding presented raw asks him to decide on incomplete
    information, and a fix scoped to the reported symptom leaves
    every sibling broken (see the ponytail root-cause rule). Both
    failure modes are on the record here — six instances of "a
    control one layer above where the write happens", and on
    2026-08-05 three safety claims asserted from reading only the
    code that CONSUMED a value, never the code that produced it.
    One of those reached Ivan as a guarantee and he decided on it;
    it was false.
    Not a stall, and not for typos or one-line obvious fixes —
    judgement applies. Mark clearly in the write-up what was
    verified by execution versus what rests on vendor docs or
    inference.
    NOTE for future sessions: some harnesses default to "do not
    spawn agents unless the user asks". Ivan asked, here, on
    2026-08-05 — this rule IS that standing request.

## Project-specific rules below this line

---

## What this repo is

> ⚠️ **PIVOT — 2026-07-03.** Eventar pivoted from internal workshop manager to a **CPD/CME/CE event + credit platform** for regulated professions (HK launch, HKCP first accrediting body). Canonical record + frozen design baseline: vault `20 — Roadmap/Pivot — CPD Platform (2026-07-03).md` + Decisions Log **Q20**. Active plan: vault `20 — Roadmap/CPD Roadmap — Backend First.md` — backend first. ⚠️ **That note's frontend freeze is LIFTED (2026-08-01) — see the pivot-era rules below.** The vault note has not been updated and still reads "post-M4"; it is wrong on this point. Current phase: `docs/plans/PROJECT_STATE.md`. Pre-pivot vault notes are historical unless they say otherwise.

> **📛 Roadmap vocabulary is Stage 1–13 ONLY. `docs/plans/STAGES.md` is the authority.** "M1–M4", "Sprint 0–5", "Milestone A–E" and "Phase 7/8/9" are retired — translate via its table. Historical handoffs keep their original wording; every live instruction document does not.

**Eventar** — CPD platform (post-pivot). **Next.js 16** (App Router) + Tailwind v4 + Supabase + Resend.
*Note: vault notes were written assuming Next 15; if you find a discrepancy between vault and Next 16 reality, the Next 16 docs win.*

The shipped workshop loop (registration → confirmation email → 60-min-before reminder with personal QR → on-site check-in → 10-min-after survey) carries forward as the CPD platform's event/attendance backbone.

**Pivot-era hard rules** (extend the "Hard rules" list below; details in the pivot record):

- **Audit insert last.** Any transaction writing `audit_events` emits the audit event as the LAST statement before commit (the chain trigger holds `pg_advisory_xact_lock` until commit).
- **Measurement vs inference.** Automation acts only on deterministic measurements (rate limits, Turnstile, OTP failure counts). Inference signals (behavioural classification) produce flags for humans — never automatic action. No IP-level enforcement on authenticated routes, ever.
- **Multi-tenancy.** Every new domain table carries `organisation_id` + RLS (Q20 reversed old decision 6.3 single-org).
- **Frontend (S-Organiser) is open** (Ivan's M2 unfreeze scope call, 2026-08-01). Plan + admission checklist + staging: `docs/plans/2026-08-01-m2-frontend-unfreeze.md`. **Still off-limits, each for its OWN reason and not because of the freeze:** practitioner compliance math (Q26 + Milestone C gated — the evaluator half of M2 is untouched), the practitioner app / S-Attendee (post-M4), evidence locker + share-and-verify (B6, planned Stage 13), multi-track scheduling (needs a deliberate data-model decision, rule 13). Adopting a design token's *value* without its *role* is how the first live pass broke WCAG AA on every CTA — read the plan's Stage 1 findings before touching the palette.
- **Two paths, one separator (Ivan, 2026-11-22).** The landing pill (Attendee | Organiser) is the only place the attendee and organiser paths separate. No public header, nav, footer or attendee page has an Organiser item or a link to `/login`. The phone bottom bar is `Events | Log in`, equal halves, and only the current page is highlighted. One exception, in the card and never in chrome: after two failed log-ins in the browser, each door page shows a wrong-door helper line ("Organiser? Organiser log in" on `/account/sign-in`, "Attending an event? Attendee log in" on `/login`). The count is client-side, never a lookup of the address, and the line carries no email. When an old doc, test, comment or skill disagrees with this, this wins: fix the stale text in the same change. Authority: `docs/plans/DOCTRINE-two-persona-2026-10-30.md` section 1 (clarified) and skills `eventar-login-door-labels`, `eventar-phone-nav-bottom-bar`.
- **Block architecture guardrail (2026-07-11).** Every new feature/table/module must slot into the block map in `docs/architecture/BLOCK-ARCHITECTURE.md` (kernel K1–K3 / domain blocks B1–B8 / surfaces) and pass its new-work admission checklist before any code. Work that doesn't fit a block is a flagged decision first, not code. Kernel changes are constitutional (Decisions Log + Ivan sign-off).

## Source of truth — the Obsidian vault, reached through graphify

==The Obsidian vault at `/Users/ivan/Desktop/Eventar` is the source of truth for design, architecture, decisions, and cross-cutting concerns.==

**Graph first, files second (Ivan, 2026-11-07 — tokens).** The vault and this repo each have a graphify graph; a SessionStart hook injects both summaries. Find what you need with `/graphify query "<question>" --budget 1500`, then open only the note **section** the graph points to. `docs/plans/PROJECT_STATE.md` is now one screen (~1.2k tokens, replaced 2026-11-14): read it whole at session start. Do not read whole vault notes — `02 — Decisions Log.md` is ~40k tokens. The old 53k-token history is `docs/plans/archive/PROJECT_STATE-full-20261107.md`: grep it, never read it whole. The table below says *which* note owns a topic; read that note through the graph. **If any read or query result is marked compressed or truncated, retrieve the full text (`headroom_retrieve` with the marker's hash) before relying on it.**

Before implementing any feature, **read the relevant vault notes**:

| If your task touches… | Read first |
|---|---|
| Anything at all | `00 — Index.md` (orientation), `02 — Decisions Log.md` (locked choices) |
| How to work — review process, decision-making, conflict resolution, risk, debugging logic | `30 — Reference/Agent Working Method.md` (vault; mirrors `~/.claude/DECISION_PROTOCOL.md` with Eventar worked examples) |
| Database schema or RLS | `10 — Architecture/Data Model.md` |
| Auth, middleware, `requireStaff()` | `10 — Architecture/Auth Flow.md` |
| Emails or cron | `10 — Architecture/Cron + Email.md` |
| Timezones / event date display | `10 — Architecture/Timezone Handling.md` |
| ==Any validation, idempotency, race conditions, PII, secrets, logging, file uploads== | `10 — Architecture/Security + Robustness.md` |
| Where files live, naming, route groups | `10 — Architecture/Repo Structure.md` |
| What we're building next | `20 — Roadmap/Phased Roadmap.md`, `20 — Roadmap/Phase N — *.md` |
| Library choices + alternatives considered | `30 — Reference/Stack.md` |
| **ANY frontend work** — colour, tokens, components, layout, motion, or a design review | ==**vault `30 — Reference/Frontend Design Standard.md` FIRST**== (locked 2026-08-09, Decisions Log **Q32**). It is the authority and supersedes `Design Language.md` on colour doctrine, wordmark and navigation — that older note is still marked `locked` and is wrong on three of its four contested points. Then `docs/plans/2026-07-12-organiser-ia-spec.md` for staff IA. Skills: for design decisions only, the locked pipeline in `~/.claude/CLAUDE.md` § Frontend. Extras come via `frontend-catalog`, and tokens via `design-system-libraries`. |
| Env vars, key rotation | `30 — Reference/Credentials.md` |
| "Can we just add X?" — check if it's deferred | `30 — Reference/Out of Scope.md` |
| CPD domain vocabulary — body, track, licence, point vs hour, FCAA, cycle | `CONTEXT.md` (glossary, keep implementation detail out of it) |
| Categories, points, tracks, the cycle return — the 2026 regulator-source corrections | `docs/adr/0001-model-the-regulators-taxonomy-not-a-simplification.md` |
| Whether Q26 / the versioned `body_rules` evaluator is still deferrable | `docs/doctrine.md` (doctrine D.1 is load-bearing here) |

`10 — Architecture/Data Model.md`'s coverage ends at Slice 0.9 (2026-07-09) — it does not mention `credit_ledger`, `organisation_body_authorisations`, `credit_disputes`, `rate_limits`, or `speaker_checkins`. For those, read the migration that created them plus this file's Hard Rule 11.

## Executable phase plans live in this repo

Bite-sized TDD plans (with full code and commands) live in `docs/plans/`:

- `docs/plans/2026-05-13-eventar-mvp-design.md` — high-level design (mirrors the vault), **pre-pivot, historical**
- `docs/plans/2026-05-13-eventar-phase-1-foundation.md` — Phase 1 executable plan, **pre-pivot, historical**

Both predate the 2026-07-03 pivot. For the live plan, read `docs/plans/STAGES.md` (the stage authority) → `docs/plans/PROJECT_STATE.md` (current phase) → the active `~/.claude/plans/*` plan file PROJECT_STATE.md names, in that order.

When executing a phase, follow its plan task-by-task. Per `~/.claude/CLAUDE.md`'s skill-scoping rule, `superpowers:*` (including `executing-plans` and `subagent-driven-development`) is reserved for new-project planning — do not invoke it by default for ongoing Eventar work; reach for it only if this task is genuinely new-project-scale or Ivan names it.

## Deploy status

Deploy status post-pivot: old Phase 8 (workshop-MVP deploy) is **PAUSED** — needs an explicit user go decision; never deploy by momentum. The CPD deploy path is **Stage 8** (`docs/plans/STAGES.md`). Live Supabase project is Seoul (`ap-northeast-2`); canonical prod will be a fresh **Singapore (`ap-southeast-1`)** project, **still unprovisioned** — an open Stage-8 precondition, not something already done. Its blocking precondition, a green replay-from-zero, was closed 2026-08-10 (`d60b596`).

---

## Hard rules (never break)

These are mirrored from the vault but worth restating because breaking any of them creates large recovery cost:

1. **Staff/user identity keyed on UUID (`auth.users.id`)**, not email. Email is a unique-indexed *mutable attribute*, not the key — people change email (marriage, employer, personal preference), and ledger integrity requires a stable FK that doesn't move when that happens. Supabase Auth uses UUIDs natively; keying on UUID avoids a constant translation layer between auth and application data. Email-change history is captured via `email_changed` audit events, not schema. **Supersedes the pre-CPD-pivot rule** (which keyed on email to ease a future magic-link→MS SSO migration). Sign-in today is an emailed magic link (`signInWithOtp` + `/auth/callback`); password+TOTP MFA is deferred (`docs/DEFERRED.md`, staff MFA row). Known gap: the `staff` table is still matched by email, guarded by a confirmed-address check (Q52). Locked 2026-07-08, see `02 — Decisions Log.md` Q23 item 1. See `10 — Architecture/Auth Flow.md` and `10 — Architecture/Data Model.md`.
2. **Insert `email_log` row FIRST, send email SECOND.** Reverse order risks duplicate sends on retry. See `10 — Architecture/Cron + Email.md`.
3. **`requireStaff()` at the top of every staff Server Action.** No exceptions. See `10 — Architecture/Auth Flow.md`.
   - **Next 16 rename:** the staff-route gate file is `proxy.ts` at repo root (NOT `middleware.ts` — that name is deprecated). Exported function is `proxy`. Matcher syntax unchanged.
4. **Service-role key only in `lib/supabase/admin.ts`** with `'server-only'` import. Never expose to browser.
5. **RLS enabled on every table.** Public writes use **Server Actions** with the service-role client *inside* the action; `/api/*` reserved for Phase 9 cron callbacks + external integration. Anon RLS policies remain enabled as defense in depth. See `02 — Decisions Log#Q11`.
6. **Single `main` branch.** "Min number of branches" per user direction. Atomic commits per logical unit.
7. **Don't add external services prematurely.** Resend is wired (`lib/resend.ts`, Stage 6) and Vercel/pg_cron are not (Stage 8, deferred to Oct/Nov 2026). The stub-vs-real email switch is `lib/email/eventEmails.ts` checking whether `RESEND_API_KEY` is set in `.env.local` — not a phase gate. Currently unset, so sends are stubbed (console.log) regardless of stage.
8. **Three-layer validation** (form → Zod → DB constraint) for every mutation. See `10 — Architecture/Security + Robustness.md` §1.
9. **Three-layer auth** (middleware → `requireStaff` → RLS) for every staff action. Same note §4.
10. **No PII in logs.** UUIDs only. See `Security + Robustness.md` §12.
11. **Audited-mutation tables revoke direct writes at the *grant* level, not just via RLS — `service_role` included.** For every table whose sole write path is a SECURITY DEFINER function, RLS is *not* sufficient: `service_role` has `BYPASSRLS`, so only a table-level `REVOKE` blocks it. The restriction differs by table lifecycle:
    - **Permanent append-only** (`credit_ledger`, `audit_events`): `revoke insert, update, delete … from public, anon, authenticated, service_role`. Nothing edits or deletes a permanent record; corrections are new entries.
    - **Lifecycle, definer-only** (`practitioner_licences`): `revoke insert, update … from public, anon, authenticated, service_role`, but **may retain `service_role` DELETE** for cleanup/erasure (DSR, test teardown) where the table is not a permanent ledger.
    The definer functions are unaffected — `SECURITY DEFINER` runs as the table owner, which keeps its rights. Proven by a **negative test asserting SQLSTATE `42501`** on each forbidden direct write (not a bare "an error occurred" — a partial INSERT fails on a NOT NULL column too, so only the specific `42501` distinguishes grant-denial from constraint-rejection), plus a positive round-trip for any retained grant. This class of hole was caught four times across Sprints 2/3 (D1, the anon gap, `credit_ledger` C3, `practitioner_licences`); the standing guard is `tests/rls/audited_table_writes.rls.test.ts`. Every future audited table ships with its row in that matrix. Revoking a named role is a no-op if `public`/the default ACL still holds the grant — verify with `has_table_privilege`, never by reading the migration.

## Secrets

==Never in code, commits, vault notes, or chat.== They live in two places only:
- `.env.local` (this repo, gitignored)
- The provider dashboard (Supabase, Resend, Vercel)

If you suspect a key has leaked, rotate immediately per `30 — Reference/Credentials.md`.

## Don't confuse this with CENA

If a previous Claude session worked on **CENA** (`/Users/ivan/Desktop/cena`), that's a **different product**:
- Different repo, different stack (CENA = React Native + Expo for mobile + Next.js for web; Eventar = web-only Next.js)
- Different memory notes (cena_naming, cena_build_specs apply to CENA, NOT Eventar)
- The "no Lovable scaffold work" memory rule is CENA-specific

## When in doubt

1. Re-read the relevant vault note.
2. If still unclear, ask the user before guessing.
3. Don't introduce decisions that aren't in `02 — Decisions Log.md` without flagging them.

---

## Project-specific notes on the user-global rules

The user-global rules in `~/.claude/CLAUDE.md` (skill-library-first, phase-completion-protocol) apply here. Eventar-specific concretions:

- **ponytail-review is a gate on every code change** (Ivan, 2026-12-10; full rule in `~/.claude/CLAUDE.md` § ponytail). Run `ponytail:ponytail-review` over the whole diff, untracked files included, apply its cuts, re-run the gates, and name the result (`net -N lines`) in the hand-back before asking for a commit. Python (`services/rag_api`) and TypeScript alike.
- **Static gates** for the phase-completion-protocol means: `pnpm exec tsc --noEmit && pnpm exec eslint . && pnpm exec vitest run && pnpm exec next build`. The vitest count + next.js route count are the running invariants; check the latest phase note for the current expected numbers.
- **⚠️ Local stack only.** `.env.local` points at the Seoul **production** project. Never read or edit it, and never use the Supabase MCP tools, which also reach Seoul. Work against the local stack:
  - DB: `postgresql://postgres:postgres@127.0.0.1:54322/postgres` via `/opt/homebrew/opt/libpq/bin/psql`.
  - Test env: from `supabase status -o env`.
  - App: :3100 via `scripts/demo/dev-local.sh`, which derives its env live from `supabase status`.
  - Migrations: `supabase migration up --local`.

  `pnpm dev` (:3000) is the Seoul-pointed server. Running `pnpm test:rls` or `tests/cpd/` against it posts real, permanently-undeletable `credit_ledger` rows. Never run `supabase db push` or `db reset`. Never `git push` without Ivan's explicit go. Other sessions (Claude and Codex) share this tree and DB: check `ListAgents` and `git status` first, and stage only your own paths.
- **Backtest** for mutation surfaces means executing the Server Action on :3100 and querying the row back from the local DB (recipe: memory `eventar-backtest-recipe`). Hosted-project migrations are Stage 8 work and need Ivan's go. When he gives it, `supabase db push --linked` is the route. Migration history is reconciled, and it wraps each migration in a transaction. MCP `apply_migration` does neither: it assigns its own version from server time, which forces a local rename. A raw `psql -f` leaves a half-applied migration behind when a trailing assertion fails.
- **Do not assume a dev server is on port 3000.** The dev server may be on :3000, :3100 or :3200. Check with `lsof -nP -iTCP -sTCP:LISTEN | grep -E ':(3000|3100|3200) '` before using a port, and still never start a second server in the same project directory — Next 16 allows one per directory.
- **Vault note and handoff doc** are the "summary docs" the protocol says must come AFTER the three checks. Vault notes go to `/Users/ivan/Desktop/Eventar/20 — Roadmap/Phase X — *.md`; handoffs go to `docs/plans/handoff_YYYYMMDD-<slug>.md`, linked from `docs/plans/PROJECT_STATE.md`. **Every handoff, every time, ends with three closing steps, in this order (Ivan, 2026-11-07; order and enforcement 2026-11-14):** (1) refresh the repo graph: `/graphify /Users/ivan/Eventar --update` (follow the `eventar-graph-refresh` skill); (2) update the vault note for this work; (3) refresh the vault graph: `/graphify "/Users/ivan/Desktop/Eventar" --update`. **No handoff is complete until all three are done. They are mandatory and automatic: run them yourself, in order, without asking, as the last work of every handoff.** The handoff's last line must read exactly: `Closing: repo graph done (<date>) · vault note done (<vault note path>) · vault graph done (<date>)`. `pnpm check:handoff` (also run by the pre-commit hook) rejects a handoff dated 2026-11-14 or later without that line. Never write "done" for a step that did not run; if one cannot run, the handoff is not done and §0 must say which step is blocked and why. Every handoff opens with **§0 Ivan's action list**, even when he only says "handoff":
  - **Decide:** recommendation first.
  - **Execute:** what only Ivan can do, in order.
  - **Queued for Claude.**
  - **Other sessions.**
