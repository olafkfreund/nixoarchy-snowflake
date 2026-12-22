---
status: approved
issue: 224
author: olafkfreund
---

# Intent: approval cards ignore carried-over clicks, and say plainly what they allow

## Problem

When Nixi or another agent asks to run something, the page shows one approval card
(`#appr`, `app/static/index.html:1334`). When it is answered, `answer()` calls
`nextApproval()` (`index.html:5018`), and the next waiting card appears at once, in the
same place, with its **yes** button where the last one was. A double-click, or a second
click a moment late, therefore answers a card the owner has not read. For a "send" that
only a real click may confirm (`confirm: "click"`), that click carries the click key, so
it is trusted.

The card's wording also differs by source: Nixi's own card says "Can I run this?", while
another agent's says "Claude Code · project wants to run". Neither says when the action
reaches beyond this computer (a send, a web page, a push).

Veda (github.com/vahmoh/Veda, reviewed 2026-12-21) handles both: each new approval card
ignores clicks for a moment, and its line under the question says who would act, on
what, and "This reaches beyond your computer." when it does. It also tests the whole
path: a denied delete leaves the file, an allowed one removes it.

Our tests check the card in the page with the server's answer faked
(`tests/agent_approve_fit.mjs`); no test crosses the page-server boundary for a deny and
an allow.

## Proposed outcome

- **O1.** A click that lands on an approval card in the first moment after the card
  appears or changes does not answer it; the owner sees the card's buttons become active.
- **O2.** Answering one card never answers the next one, whether by double-click, a
  second click or a held key.
- **O3.** Every approval card says, under its question, who would act and on what
  (`Claude Code · ~/project`), and says "This reaches beyond your computer." first when
  the action sends, fetches or publishes.
- **O4.** A test drives a real server and page: denying a file deletion leaves the file,
  allowing it removes it.
- **O5.** Voice answers ("yes" / "no") keep working as today, except where a click is
  already required.

## Affected users and systems

- Everyone who approves commands in Mechanic trust, and everyone using the desktop
  agents bridge (Claude Code, Codex, agy) through Nixi's card.
- `app/static/index.html` (card, `answer()`, `nextApproval()`), `app/server.py`
  (`Approvals`, `approval_text`, `approval_say`), `app/lang/*.json` (wording, three
  languages), `tests/`.

## Constraints

- Must not slow down a deliberate answer more than a fraction of a second.
- Must not weaken the click key for sends (`CLICKKEY`, `confirm: "click"`).
- New wording needs English, Norwegian and Polish lines in `app/lang/`.
- Tests that start the server use `tests/nixi_env.py`; page tests run in headless
  Chromium with `--disable-gpu`.

## Open questions

1. How long should a new card ignore clicks? Veda uses a short moment; 400-600 ms is
   typical. A number, or "you pick"?
2. Should the guard also hold keyboard answers (Enter on a focused **yes**), or only
   pointer clicks?
3. Which tools count as "reaches beyond your computer": sends, `WebFetch`, `WebSearch`,
   `git push`, `gh` — anything else you want on that list?
