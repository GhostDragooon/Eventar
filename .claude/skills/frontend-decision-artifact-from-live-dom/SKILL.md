---
name: frontend-decision-artifact-from-live-dom
description: Use when building a before/after Artifact of a live page.
category: frontend-design
---

# Decision artifact: the "before" is the live DOM captured once

Capture the real page's markup and stylesheet rules from the local app, read-only, then build one self-contained HTML file. The "before" is the captured DOM. The "after" is the same DOM with one option's changes applied by script. Publish it with the Artifact tool, then exercise its controls.

1. Run `scripts/capture-live-dom.mjs` once per page, against the worktree's own :3100 server. It writes one JSON file per page: `html`, `htmlClass`, `bodyClass` and `css`.
2. Keep the capture read-only. It navigates and reads. Click nothing that writes data.
3. Inline every font the page uses as a base64 `data:` URL. A relative font URL does not load inside an Artifact. The `css` field already has absolute `url()` values for `@font-face` rules.
4. Keep `htmlClass` and `bodyClass` on the root elements. Tailwind selectors depend on them.
5. Build each option's "after" by changing the captured DOM with a script. Do not retype the markup as CSS.
6. Before publishing, read `getBoundingClientRect()` (top, left, width, height) for the same rows in the captured before and the live page. Deltas must be 0 px. Check every page the artifact shows, at 375 px and at desktop, not one width. Read the before frame through its iframe (`contentFrame()`), so the numbers come from what the user sees, not from the captured JSON. Then check that before and after differ in the measured values the option changes.
Fidelity read, before publishing: for every page the artifact shows, at 375 px and at 1440 px, print the `top/left/width/height` of each row of the same selector, once from the artifact's before iframe and once from the live page. Print one `same` or `DIFF` line per page and put those lines in the reply. Any `DIFF` blocks the publish. On 2026-11-27 five pages (check-in, team, event details, registrations, participants) printed `same` with identical boxes at 375 px.
7. Publish, then click every control and read every readout in the Browser pane. Name the controls you exercised in the reply. Publishing the same file path again updates the same URL; a new path makes a second artifact. An artifact is private to its owner and anyone the owner shares with. Say so when the page is for someone else, and read the sharing state before you say who can open it.

- Phone-width artifacts need a side gutter. Pad the page with `padding-left:max(16px,env(safe-area-inset-left,0px))` and the matching right value, and add `<meta name="claude:viewport-fit-sides" content="cover">`, so content does not touch the edge of the phone frame. Then read `scrollWidth` against `innerWidth` at 375 px and check the dark theme.

Staff and attendee pages need a session: add cookies from a cookie file kept outside the repo. Never copy values from `.env.local`.
Capture and frame the "before" signed in. The default preview config runs review mode, and its banner covered the fixed bottom bar in the 2026-11-27 frames. Re-take the before with the real session, hide the banner with injected CSS, and caption it as simulated, per `eventar-live-verify-worktree`.

8. Frame capture: a screenshot call can reset the page scroll, so a "before" shot may show the wrong region. Before each frame, scroll the target into view with `scrollIntoView({ block: 'start' })`, wait about 500 ms, screenshot, then open the frame and confirm the target sits inside it. Re-take any frame that does not. Use a viewport tall enough for the target and its context.
9. Readouts: never print `JSON.stringify` of selection or multi-line text. Escaped `\n` shows raw in the frame. Join lines with a visible separator, and read the joined string back.

- Before publishing, scan the built HTML for secrets and PII: `eyJ` JWTs, `sb_secret_` or `sb_publishable_` keys, auth cookie names, the owner's email, `/invite/<token>` paths, and the hosted Supabase host. Walk output pasted into an artifact is shareable once published. Redact or remove every hit before publish.
- `node --check` passes on a script that throws at runtime. Load the artifact in headless Chrome, collect `pageerror`, and fail on any. An undefined helper (`el is not defined`) makes every control check report "not done" until it is defined.

Runner: `scripts/capture-live-dom.mjs`.
