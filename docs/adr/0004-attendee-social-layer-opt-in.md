# Attendee social layer: allowed, opt-in, mutual, private

Logged 2026-12-09 (Ivan). Status: **decided in principle, not scheduled**. Roadmap record: vault `20 — Roadmap/Roadmap — Two-Layer Capture (2026-12-09).md`. Decisions Log: Q56.

## Context

`30 — Reference/Out of Scope.md` listed "attendee-to-attendee networking / community features" as **never by default**, requiring an ADR that shows alignment with the product philosophy. PRD §10 listed "no leaderboards, no social sharing, no public transcripts" as a non-goal. A later roadmap proposal (mutual QR card exchange, saved connection cards, "Who I Know Is Here", a private My Record, a recap card) needs that ban lifted first.

## Decision

1. Attendee-to-attendee connection is **allowed**, under the limits below.
2. It is **opt-in per event**. `social_opt_in` defaults to false.
3. A connection exists only after **mutual acceptance**. An unaccepted request can be declined silently and expires 7 days after the event ends.
4. This supersedes the "never by default" row in `Out of Scope.md` and the "no social sharing" line in PRD §10, for the **recap card only**. "No leaderboards" and "no public transcripts" stay.

## Hard limits

- Organisers and sponsors have **no read access** to connection cards, blocks, "Ask Me About" lines or takeaways. Their only view is aggregate (see the sponsor decision, which is still open).
- The recap card never shows other attendees' names, photos or "Ask Me About" lines.
- A block suppresses visibility in both directions, across all events.
- Deleting a card removes the owner's copy only. The other person's saved snapshot is unchanged.
- No background behavioural tracking. Every data point is captured explicitly at a user action.
- Measurement versus inference (CLAUDE.md pivot rule) applies: nothing here acts on an inferred signal.

## Not settled here (each must close before any code)

1. **Block placement.** No block in `docs/architecture/BLOCK-ARCHITECTURE.md` owns this. It needs a block-map entry and the new-work admission checklist.
2. **Multi-tenancy exception.** `connection_cards` and `blocked_users` are person-owned and cross-organisation. The `organisation_id` plus RLS rule has no person-owned exception. Adding one changes a pivot-era hard rule and needs Ivan's sign-off.
3. **Retention and erasure.** ADR-0003 covers CPD history, which cannot be erased on demand. It does not cover cards. A PDPO assessment is owed, including the vCard field set.
4. **Attendee navigation.** The two-persona doctrine (`docs/plans/DOCTRINE-two-persona-2026-10-30.md`) fixes the attendee sidebar and has no social item. Adding one changes a locked nav.

## Stage

Post-Stage 13, with S-Attendee. Not scheduled. Open item 1 is the first gate.

## Consequences

- `Out of Scope.md` networking row now points here.
- The sponsor impact report is **not** unlocked by this ADR. It stays an open decision (PRD "no sponsored content, no data-selling monetisation, ever").
- Vocabulary for later specs: "attestation" not "evidence tier", "accrediting body" not "accreditor", "concurrent sessions" not "multi-track".
