---
status: draft
issue: 224
spec: spec/2026-12-21-224-approval-click-guard.md
tiers:         # every step is done by the manager, in one session
  1: "heavy — consent: decides which clicks and keys count as an approval"
  2: "heavy — consent: what the owner is told before approving"
  3: "heavy — the end-to-end check of the consent path"
reviewers:
  - codex (plan)   # agent-team default: independent read of the draft
  - codex (diff)   # agent-team default: fresh read of the finished diff
files:
  - intent/2026-12-21-224-approval-click-guard.md
  - spec/2026-12-21-224-approval-click-guard.md
  - plan/2026-12-21-224-approval-click-guard.md
  - app/static/index.html
  - app/server.py
  - app/lang/en.json
  - app/lang/nb.json
  - app/lang/pl.json
  - tests/approve_e2e_fit.mjs          # new: real page and server, trusted clicks
  - tests/test_approve_e2e_fit.py      # new: starts them
  - tests/test_approvals.py            # reaches_out() and the event fields
  - tests/test_agent_approvals.py      # the agent card's event fields
  - tests/agent_approve_fit.mjs        # waits out the guard before its clicks; new head line
  - tests/stage_focus_fit.mjs          # only if its approval clicks land inside the guard
  - graphify-out/**                    # `graphify update .` after code changes (AGENTS.md)
dependencies: []
---

# Plan: approval cards ignore carried-over clicks, and say plainly what they allow

A click or key meant for one approval card can answer the next one, which appears in the
same place. Decisions carried over from the approved spec:

- **Guard, in the page only:** for 500 ms after a card is shown, no click or key answers
  it. The buttons are dimmed and then wake up. Voice answers are not held. The server's
  click key and its rules do not change.
- **Wording:** a line under the question, `#apWho`, says `who · where`. It starts with
  "This reaches beyond your computer." for a click-only send, `WebFetch`, `WebSearch`,
  and Bash commands that run `git push`, `gh`, `curl`, `wget`, `ssh`, `scp`, `rsync` or
  `nc`. It is a label, never a gate: a missed case only lacks the line.
- **Out of scope:** `#plugCons` and `#consentCard`; they are not queued.

Found while reading the code for this plan, all inside the approved outcomes:

- **Held Enter (O2):** the button keeps focus from one card to the next and Enter
  auto-repeats, so a key held longer than 500 ms would still answer the next card. Repeated
  keydowns (`e.repeat`) on the card's buttons are therefore always ignored.
- **"Answer in the terminal" (O1):** `[data-term]` also dismisses a card and shows the
  next one, so it gets the same guard.
- **Bridge permission cards (O3):** `Approvals.ask_bridge()` is a third publisher of the
  `approve` event, not named in the spec; it carries the same two fields.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 a click in the first moment after a card appears does not answer it, and the buttons become active | `test_approve_e2e_fit.py`: early click ignored for yes, no and terminal; dimmed, then active | pre-merge |
| O2 answering one card never answers the next, by double-click, second click or held key | `test_approve_e2e_fit.py`: double-click, and Enter held for 1200 ms | pre-merge |
| O3 every card says who would act and on what, and says first when it reaches beyond the computer | `test_approve_e2e_fit.py`, `test_approvals.py`, `test_agent_approvals.py`, `test_lang.py` | pre-merge |
| O4 a real server and page: denied keeps the file, allowed removes it | `test_approve_e2e_fit.py`: deny and allow | pre-merge |
| O5 voice answers work as today | `test_approve_e2e_fit.py`: "yes" inside 500 ms answers; `test_agent_approve_fit.py` | pre-merge |

## Steps

1. `app/static/index.html`, guard. → verify by `test_approve_e2e_fit.py` guard cases, red first
   - `nextApproval()` (4978): when it shows a card, set `apArmAt=performance.now()+500`,
     add class `arming` to `#appr`, and remove it with one timer (cleared on each call).
     Every call that shows a card shows a new request, so no id comparison is needed.
   - Click listener (5024): return before both branches (`[data-ans]`, `[data-term]`)
     while `performance.now()<apArmAt`. A click made by Enter or Space comes through here too.
   - New `keydown` listener on `#appr`: for Enter or Space on a button, `preventDefault()`
     when `e.repeat` or while arming.
   - CSS after line 766: `#appr button{transition:opacity .5s}` and
     `#appr.arming button{opacity:.45;pointer-events:none}`.
   Deps: none.
   Traps: `answer()` is also the voice path, so the check must not go inside it. The time
   check is the guard; the CSS only shows it.
2. Wording: `app/server.py`, the three language files, `app/static/index.html`. → verify by
   `test_approvals.py`, `test_agent_approvals.py`, `test_lang.py`, red first
   - `reaches_out(tool, inp) -> bool` after `click_only()` (1088): true for `WebFetch` and
     `WebSearch`; for Bash, true when `click_only(cmd)` or when a command word in the line is
     in the list. A command word is the first word after the start, a newline, or any of
     `; & | ( ) {`, a backtick or `$(`, skipping `NAME=value` and `sudo`, `env`, `exec`,
     `command`, `nohup`, `time`; a leading path is dropped (`/usr/bin/curl`). `git push`
     also matches with options before `push` (`git -C dir push`).
   - One helper builds the event fields `beyond` and `beyond_text` (`lang.t("approve.beyond")`,
     empty when not beyond). Used by `Approvals.ask()` (1235), `ask_bridge()` (1270; beyond
     when `confirm == "click"` or `reaches_out("Bash", {"command": detail})`) and
     `AgentApprovals.ask()` (1373).
   - The spoken line `say` of all three starts with the beyond sentence when it applies.
   - `approve.beyond` in `en.json`, `nb.json`, `pl.json`; en: "This reaches beyond your computer."
   - Page: `<div id="apWho">` between `.q` and `#apCmd`, filled with `textContent`:
     beyond text, then `agentName(a.agent)` or `Nixi`, then ` · ` and `a.project`, else for an
     edit tool the folder of the file, else nothing. An agent card's head becomes the same
     question as Nixi's own; bridge cards keep `a.q`.
   - `Approvals.ask()` adds `project` for edit tools: the name of the edited file's folder.
   Deps: 1.
   Traps: agent text is untrusted, so `textContent` only. `fitCard()` measures the card
   height after the text is set.
3. `tests/approve_e2e_fit.mjs` and `tests/test_approve_e2e_fit.py`, on the harness of
   `tests/test_agent_approve_fit.py`. → verify by running it on the finished page, and its
   guard cases on the old page (must fail)
   - Deny and allow a real `rm` of a file in the test's temporary folder: the test posts to
     `/api/approve`, clicks with trusted CDP mouse events, and removes the file only when
     the server answers `ok: true`.
   - Double-click 80 ms apart with two requests queued: the first is answered, the second is
     still pending, then is denied after the guard.
   - Early click on yes, no and "Answer in the terminal": ignored; the same click after the
     guard works, so the case can't pass on a dead button.
   - Enter held for 1200 ms over two queued cards: only the first is answered.
   - Voice: a stubbed recogniser returns "yes" inside 500 ms and the card is answered.
   - The beyond line shows for `curl https://example.org` and not for `ls`.
   - Existing page tests that click a card (`agent_approve_fit.mjs`, `stage_focus_fit.mjs`)
     wait until `.arming` is gone. No test shortens or turns off the guard.
   Deps: 1, 2. The guard cases are written with step 1, so its red run exists before the fix.
   Traps: `nixi_env.server_env`, headless Chromium with `--disable-gpu`, `click_key` needed
   for a yes on click-only cards. Nothing is ever fetched: `curl` is only shown on a card.

## Tests

- `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_approve_e2e_fit.py test_agent_approve_fit.py test_approvals.py test_agent_approvals.py test_lang.py`
- The full suite, **including** the slow character files (`test_character_fit.py`,
  `test_new_character_fit.py`, `test_accessories_fit.py`): skipping them hid a CI failure in #223.

## Rollback

Revert the PR. No stored data, config or API contract changes; the event only gains fields.

## Deviations

None yet.

## Evidence

## Review triage
