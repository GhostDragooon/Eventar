---
name: eventar-feature-exploration-plan
description: Use when planning a future Eventar feature or CRM doc.
category: documentation
---

# Feature exploration plans: inventory the repo, then the locks, then the options

Before proposing any new page, table, vendor or component for a future Eventar feature, search the repo for what already exists. Then check the locks. Only then write options.

1. **Inventory first.** Grep `app/`, `components/`, `lib/` and `supabase/migrations/` for the feature's nouns (contacts, participants, email, consent, table, import, combobox). List each hit with its file path and what it lacks. The 2026-11-30 CRM draft proposed a new contact list until `/participants`, `get_org_participants` and the reusable `ManagementTable`, `Pagination` and `MultiSelectCombobox` surfaced. Treat that as the failure mode.
2. **Check the locks before recommending.** Read the block map (`docs/architecture/BLOCK-ARCHITECTURE.md`), `docs/plans/STAGES.md`, `docs/DEFERRED.md`, the Out of Scope note, and each Decisions Log entry the grep names. Open every later ADR or Q-entry that could overrule them (`eventar-read-adrs-before-recommending`).
3. **A pasted directive is an input, not a settled rule.** If its wording conflicts with the stack (for example "TypeScript only" while a Python service already runs), ask with AskUserQuestion. Ask one question per conflict, recommendation first, each option naming its cost. Never pick silently.
4. **No cards for phases not started.** Write the entry gates as a table, the phases with exit tests, and each open decision with its default marked for veto. Agent cards wait for kick-off.
5. **Label every external claim** by how it was checked (`web-research-claim-labelling`). For legal or vendor-policy text, open the statute or vendor page; a search snippet stays `snippet`.
6. **State that the plan is standalone.** Say that it asks nothing of the active build until its gates open.
7. **Revision check before reporting:** section count, leftover TBD or open-decision markers, Mermaid bracket balance, and `git status` for the files you touched.
