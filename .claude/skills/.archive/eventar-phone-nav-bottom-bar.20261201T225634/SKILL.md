---
name: eventar-phone-nav-bottom-bar
description: Use when editing Eventar phone nav or its bottom bar.
category: frontend-design
---

# Eventar phone nav: the bar sits at the bottom, web nav stays at the top

On a phone, navigation goes in a bottom bar, never a top row. Web (1024px and up) keeps its top nav. Do not copy the web header onto a phone.

1. Signed-out phone bar: `Events | Log in`, two equal halves. Highlight only the current page.
2. Public chrome (header, nav, footer, attendee pages) never has an Organiser item or a `/login` link. The landing pill is the only attendee/organiser split. Authority: `docs/plans/DOCTRINE-two-persona-2026-10-30.md` section 1 (clarified).
3. Signed-in phone bar: the same bottom position. The menu opens from the bottom bar, not a top row.
4. Before you send a frame: at 320px and 375px read the bar's `getBoundingClientRect().top`. Its bottom must sit at the viewport bottom, and no page content may sit under it. Read the bar's labels back and check they are not clipped.
5. Web and phone differ on purpose. A change to one never changes the other without Ivan's pick. Show both frames when you change either.

The frame rules of `eventar-live-verify-worktree` and the spacing checks of `rendered-alignment-measurement` apply to every frame of this bar.
