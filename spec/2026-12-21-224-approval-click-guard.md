---
status: approved
issue: 224
intent: intent/2026-12-21-224-approval-click-guard.md
---

# Spec: approval cards ignore carried-over clicks, and say plainly what they allow

## Answers to the intent's open questions (proposed; change them here before approving)

1. **How long:** 500 ms from the moment a card appears or its content changes. Long
   enough to catch a double-click (the OS double-click window is usually 400-500 ms) and a
   late second click, short enough not to slow a deliberate answer.
2. **Keyboard too:** yes. Enter or Space on a focused card button is held for the same
   500 ms, so a held key can't answer the next card. Voice answers are not held (O5): the
   owner hears the question before saying "yes", and a send still needs a click.
3. **"Reaches beyond your computer":** a click-only send (`click_only()`: WhatsApp, gog
   mail and chat, herdr, flux), `WebFetch`, `WebSearch`, and Bash commands whose first word
   of any command in the line is `git push`, `gh`, `curl`, `wget`, `ssh`, `scp`, `rsync`
   or `nc`. Anything else stays unmarked. A missed case shows no line; it never blocks.

## Design

### Click guard (O1, O2), page only

`app/static/index.html`, the approval card `#appr` (markup line 1334) and its handlers:

- `nextApproval()` (line 4978, which fills `#apQ`, `#apCmd`) sets
  `apEl.dataset.armAt = performance.now() + 500` and adds class `arming` to `#appr`
  whenever it shows a card whose `id` differs from the last one shown, or whose text
  changed. A timer removes `arming` at `armAt`.
- The click handler (line 5024) and a new `keydown` handler on `#appr` ignore any
  `[data-ans]` activation while `performance.now() < armAt`. Ignored means: no `answer()`
  call, no click key sent, and the event's default is prevented.
- `answer()` (5010) already calls `nextApproval()` after the first answer; the next card
  therefore arms itself, and a second click inside 500 ms falls on an arming card (O2).
- CSS: `#appr.arming [data-ans]{opacity:.45;pointer-events:none}` plus a 500 ms
  `transition:opacity` so the owner sees the buttons wake up. `pointer-events:none` alone
  is not relied on (a key can still activate); the time check is the guard.
- Voice answers go through `answer()` from the recogniser, not through the click or key
  handler, so they are not held (O5).
- `#plugCons` (plugin consent in Settings) and `#consentCard` (picture recipients) are
  out of scope: they are not queued one after another.

### Wording (O3), server and page

- `app/server.py`: a helper `reaches_out(tool, inp) -> bool` next to `click_only()`
  (line 1088), implementing answer 3. `Approvals.ask()` (1212) and
  `AgentApprovals.ask()` add `beyond: bool` to the `approve` event they publish.
- The card gets a second line under the question, `#apWho`, filled by the page:
  `who · where`. `who` is `agentName(a.agent)` for another agent and `Nixi` for his own
  card; `where` is `a.project`, else the folder of an edited file, else nothing. When
  `a.beyond`, the line starts with the sentence "This reaches beyond your computer."
  The current head line for agents (`Codex · proj wants to run`) becomes `Can I run
  this?` like Nixi's own, since `#apWho` now carries who and where.
- New line `approve.beyond` in `app/lang/en.json`, `nb.json`, `pl.json`. The server owns
  the `approve.*` lines (the page has none), so the event carries the translated sentence
  as `beyond_text` next to `beyond`; the page joins it with `who · where`, where `who` comes
  from its own `agentName()`. English is the fallback when a language lacks the line.
- The spoken line (`approval_say`) gains the beyond sentence first, so voice users hear it.

### End-to-end test (O4)

New `tests/approve_e2e_fit.mjs` + `tests/test_approve_e2e_fit.py`, same harness as
`tests/test_agent_approve_fit.py` (server under `nixi_env.server_env`, headless Chromium
`--disable-gpu`), with the server set to Mechanic trust so cards are asked:

1. The test plays the agent's hook: it posts `/api/approve` with the tool token and
   `{"tool":"Bash","input":{"command":"rm <tmp>/victim"}}` from a thread, waits for the
   card, clicks **no** with a trusted CDP mouse click after the guard, gets `ok: false`,
   and does not run the command: the file is still there.
2. Same request, **yes**: `ok: true`; the test runs the command as the agent would; the
   file is gone.
3. Two requests queued; a double-click (two trusted clicks 80 ms apart) on **yes**
   answers the first only; the second is still pending, then answered **no** after 600 ms.
4. A held key: Enter on the focused **yes** of a fresh card within 500 ms does nothing.
5. Voice: a recognised "yes" within 500 ms still answers a non-click card (O5).
6. The beyond line shows for `curl https://example.org` and not for `ls`.

`tests/test_approvals.py` gains unit cases for `reaches_out()`.

## Alternatives rejected

- **Moving the next card or its buttons** so a click misses: changes layout under the
  pointer, worse for people who expect the button where it was.
- **A confirm step for every card:** doubles the clicks for the common case.
- **Guarding on the server** (refusing answers within 500 ms of publishing): the server
  can't tell when the card was drawn; a slow page would refuse honest clicks. The page
  owns the timing; the server keeps the click key.
- **Holding voice answers too:** voice is deliberate, and the intent keeps it as today.

## Risks

- A fast, deliberate owner clicks within 500 ms and sees nothing happen. The buttons are
  dimmed while arming, so the reason is visible; the click is simply not taken.
- `reaches_out()` misses a command that does reach out (e.g. a script that pushes): the
  line is missing, nothing else changes. It is a label, not a gate.
- Three language files must get the new lines; `tests/test_lang.py` checks the keys match.
- All hosts with Nixi get it on the next bump; no deploy risk beyond the page and server.

## Verification

- O1: `test_approve_e2e_fit.py` cases 3 and 4 (a click or key inside 500 ms is ignored;
  the buttons are dimmed, then active).
- O2: `test_approve_e2e_fit.py` case 3 (double-click answers only the first card).
- O3: `test_approve_e2e_fit.py` case 6 and `tests/test_approvals.py` unit cases for
  `reaches_out()`; `tests/test_lang.py` for the three languages.
- O4: `test_approve_e2e_fit.py` cases 1 and 2 (denied: file kept; allowed: file gone).
- O5: `test_approve_e2e_fit.py` case 5, and the existing `tests/agent_approve_fit.mjs`
  voice and click-key checks still pass.
