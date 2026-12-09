---
name: eventar-rolled-back-db-backtest
description: Use when backtesting Eventar SQL functions or RPCs in psql.
category: verification
---

# Backtest SQL functions in one rolled-back psql script

Run every refusal and the success path of a function in one script that ends in `rollback;`. Record each result in a temp table, so one refusal does not stop the rest. Start from `templates/rolled-back-backtest.sql`.

- Audit tables are permanent. Inserting an accrediting body fires `accrediting_bodies_rule_content_audit`, which writes an `audit_events` row that no later rollback removes once committed. Keep every write inside `begin ... rollback`. Count `audit_events` before and after each run. One probe that ran outside the rollback left a permanent `body_rule_content_changed` row.
- Local stack only: `127.0.0.1:54322` through `/opt/homebrew/opt/libpq/bin/psql`. Never Seoul, never the Supabase MCP.
- Build fixtures as postgres, then `set local role service_role` before the calls. The calls then meet the same grants and RLS the app meets.
- Read the `seen` table, not psql's error stream. Each line is one step: `ok` with the result, or a SQLSTATE and message.
- Chunk fixtures: `chunks.content_sha256` is the SHA-256 of the UTF-8 text. Build it as `sha256(convert_to(text, 'UTF8'))`. A placeholder such as `sha256('x'::bytea)` makes the approval guard refuse with "an approved citation points at a chunk whose text has changed". That refusal is correct: fix the fixture, not the guard.
- A refusal that prints a raw constraint name, such as `form_fields_rect_check`, is a finding for the card's message. Name it. Do not count it as a pass.
- Assert in the same script that audited tables carry no direct service-role insert: `select has_table_privilege('service_role', 'public.form_fields', 'insert')` must print `f` (CLAUDE.md hard rule 11).
- After the run, check the leftover count for every fixture prefix. Paste the `seen` output verbatim into the hand-back.
- Prove each guard clause does work with clause mutants. In a rolled-back transaction, replace the function with a copy missing one clause, then run the probe that names that clause. Each probe runs in a block that records the result and then raises sentinel `ZZ001`, so it always rolls back. A mutant counts as killed only when its named probe flips from refused to approved. Restore the real function and compare `md5(pg_get_functiondef(...))` before and after.
- Before calling a function edit done, diff its old body against the new body: `diff <(sed -n '/function public.<name>(/,/^end \$\$;/p' <old migration>) <(sed -n '/function public.<name>(/,/^end \$\$;/p' <new migration>)`. Only the intended lines may differ.
- A comparison guard (which of two rows is newer) needs a probe matrix: both keys set and different, one key null, both null, equal keys, and a newer row that is itself superseded. Each mutant must be killed by at least one named row. A mutant no row kills marks a missing case, not a passing guard.
