---
status: approved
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
  - tests/stage_focus_fit.mjs          # waits out the guard before it probes the card
  - graphify-out/**                    # `graphify update .` after code changes (AGENTS.md)
dependencies: []
---

# Plan: approval cards ignore carried-over clicks, and say plainly what they allow

A click or key meant for one approval card can answer the next one, which appears in the
same place. Decisions carried over from the approved spec:

- **Guard, in the page only:** for 500 ms after a card is shown, no click or key answers
  it. The buttons are dimmed and then wake up. Voice answers are not held. The server's
  click key and its rules do not change.
- **Wording:** a line under the question, `#apWho`, says `who · where`. It starts with one
  fixed sentence for a click-only send, `WebFetch`, `WebSearch`, and Bash commands that run
  `git push`, `gh`, `curl`, `wget`, `ssh`, `scp`, `rsync` or `nc`. It is a label, never a
  gate: a missed case only lacks the line.
- **Out of scope:** `#plugCons` and `#consentCard`; they are not queued.

**Change to the approved spec, for the owner to decide with this plan:** the sentence becomes
"This **may reach** beyond your computer." instead of "This reaches beyond your computer."
`gh --version` or a local `rsync` match the approved list but stay on the machine, so the
firm sentence would sometimes be false. Approving this plan approves the new sentence.

Found while reading the code, all inside the approved outcomes:

- **Enter on a focused "no" approves (a bug on main today):** the page-wide shortcut
  (6968) takes Enter for any visible card and answers yes, even when the **no** button has
  the focus. Confirmed in headless Chromium on fcaf584: focus on no, press Enter, the page
  sends `yes`.
- **Page-wide shortcuts (O1, O2):** Enter, Y, N and Escape answer a card from anywhere on
  the page, past the card's own listeners, and auto-repeat. They get the same guard.
- **Hidden window (O1):** a card can be waiting while the window is hidden, so the 500 ms
  start when the window is shown, not when the card is queued.
- **A press that spans two cards (O2):** a card can time out between press and release. A
  click counts only for the card that was up when the press began.
- **"Answer in the terminal" (O1):** it also dismisses a card, so it gets the same guard.
- **Bridge permission cards (O3):** `Approvals.ask_bridge()` is a third publisher of the
  `approve` event and carries the same fields.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 a click in the first moment after a card appears does not answer it, and the buttons become active | `test_approve_e2e_fit.py`: early yes, no, always and terminal; card shown from a hidden window | pre-merge |
| O2 answering one card never answers the next, by double-click, second click or held key | `test_approve_e2e_fit.py`: second click on a visible next card, repeated keys, a press spanning two cards, Enter on no | pre-merge |
| O3 every card says who would act and on what, and says first when it may reach beyond the computer | `test_approve_e2e_fit.py`, `test_approvals.py`, `test_agent_approvals.py`, `test_lang.py` | pre-merge |
| O4 a real server and page: denied keeps the file, allowed removes it | `test_approve_e2e_fit.py`: deny and allow | pre-merge |
| O5 voice answers work as today | `test_approve_e2e_fit.py`: a recognised "yes" reaches the server while arming; `test_agent_approve_fit.py` | pre-merge |

## Steps

1. `app/static/index.html`, guard. → verify by `test_approve_e2e_fit.py` guard cases, red first
   - `armCard()`: while `hiddenNow`, `apArmAt=Infinity`; otherwise `apArmAt=performance.now()+500`.
     Adds class `arming` to `#appr`; one timer removes it. Called by `nextApproval()` (4978)
     when it shows a card, and, if a card is up, by `nixiHidden` (6738), `nixiShown` (6739)
     and the restore path that clears `hiddenNow` (6749).
   - `apHeld()` is true while `performance.now()<apArmAt`.
   - `pointerdown` and `keydown` on `#appr` (capture) record `apPress=pendingAppr`. The
     click listener (5024) returns before both branches (`[data-ans]`, `[data-term]`) when
     `apHeld()`, or when `apPress` is set and is not the current card; it then clears
     `apPress`. A click with no press (assistive tools) only has to pass the time check.
   - Page-wide `keydown` (6957), the `pendingAppr` line (6968): for its four keys,
     `preventDefault()` and return when `e.repeat` or `apHeld()`. For Enter on a focused
     button of an ordinary card, return without answering, so the button does what it says.
     Click-only cards keep refusing Enter and Y as today.
   - `keydown` on `#appr`: a repeated Enter or Space on a button is prevented.
   - CSS after line 766: `#appr button{transition:opacity .5s}` and
     `#appr.arming button{opacity:.45;pointer-events:none}`.
   Deps: none.
   Traps: `answer()` is also the voice path, so no check goes inside it. The time check is
   the guard; the CSS only shows it.
2. Wording: `app/server.py`, the three language files, `app/static/index.html`. → verify by
   `test_approvals.py`, `test_agent_approvals.py`, `test_lang.py`, red first
   - `reaches_out(tool, inp) -> bool` after `click_only()` (1088): true for `WebFetch`,
     `WebSearch` and a `click_only()` command. Any other Bash command is split with `shlex`
     (`posix=True, punctuation_chars=True`, comments on), as `send_detail()` does, with
     newlines read as `;`. In each segment, skip `NAME=value` and `sudo`, `env`, `exec`,
     `command`, `nohup`, `time`, drop a leading path, and compare the first word with the
     list. For `git`, skip options and the values of `-C`, `-c`, `--git-dir` and
     `--work-tree`; the next word must be `push`. If `shlex` can't split it, any listed word
     in the text counts.
     True: `curl x`, `cd a && git -C b push`, `X=1 /usr/bin/ssh h`, `ls; gh pr list`.
     False: `echo 'x; curl'`, `ls # curl`, `git -C push status`, `git pushy`, `curly`.
     Known misses, no line shown: `bash -c "curl x"`, a script that uses the network.
   - One helper builds `beyond` and `beyond_text` (`lang.t("approve.beyond")`, empty when
     not beyond) from structured fields, never from display text:
     `Approvals.ask()` (1235) from `tool, inp`; `AgentApprovals.ask()` (1373) from its
     normalised `cmd` for Bash, else `tool, inp`, and never from `confirm`, which is
     "click" on every agent card; `ask_bridge()` (1270) from `confirm == "click"` (a send)
     or a new `command` argument that its caller (8346) fills from `o.get("command")`.
   - The spoken line `say` of all three starts with the beyond sentence when it applies. It is
     added where the event is published; `approval_say()` keeps its exact output.
   - `approve.beyond` in `en.json`, `nb.json`, `pl.json`; en: "This may reach beyond your computer."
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
   - Setup asserts Mechanic trust and that the page shows the request the test sent, by id.
   - Deny and allow a real `rm` of a file in the test's temporary folder: the file exists
     first; the test clicks with trusted CDP mouse events, requires an explicit `ok: false`
     or `ok: true` (a timeout fails the test), and removes the file only on `ok: true`.
   - Early click on yes, no and always (an ordinary request) and on "Answer in the
     terminal" (an agent request): zero answer or release posts, and the same click after
     the guard works, so the case can't pass on a dead button.
   - Second click: wait until card B is on screen, click inside its guard, and check on the
     server that A has its answer and B is still pending, by request id.
   - Repeated keys, sent as explicit `autoRepeat` events both inside and after B's guard,
     for Enter, Y, N and Escape, with the focus on a button and outside the card: B stays
     pending. A fresh key press after the guard answers it.
   - Press on A with the mouse, and separately with Space, let A end by `approve_done`,
     release after B's guard: B stays pending; a fresh click answers B.
   - Focus on no, press Enter: the server gets `no`. On fcaf584 it gets `yes`.
   - Hidden window: `nixiHidden()`, queue a card, wait 700 ms, `nixiShown()`, click at once:
     ignored; after the guard it works.
   - Voice: the recogniser is stubbed at the transcript, not at `answer()`; its "yes"
     reaches the real server while the card is still arming.
   - Wording: actor, folder or project, question and beyond line are read from the page for
     one card of each publisher, with and without the beyond line.
   - Existing page tests that click a card (`agent_approve_fit.mjs`, `stage_focus_fit.mjs`)
     wait until `.arming` is gone (`stage_focus_fit.mjs` probes with `elementFromPoint`,
     which `pointer-events:none` changes). No test shortens or turns off the guard.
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

- Step 3: the setup proves the card was asked by waiting for the request's own command on
  the page, not by asserting "Mechanic trust": `/api/approve` follows Nixi's own `trust`
  setting (default `ask`), and Mechanic is the bridge's level, not used on this path.
- Step 3: the Space press cannot fail on the old page either: Space is push-to-talk and
  never activates a card button. The case stays, as a guard against that changing.
- Step 2: `nb` and `pl` lines: "Dette kan nå ut over datamaskinen din." and "To może wyjść
  poza twój komputer."
- Step 3: the edit case asks for a file in a git repository's hooks: an ordinary edit inside
  the project gets no card at all (`edit_needs_card`), so it could not show a folder.
- Step 2: `test_agent_approvals.py` waits for the card event: `start()` returns once the
  request is pending, and the card is published just after.
- Step 1 (codex-diff r1): a card is also out of sight in a background tab and behind the
  password prompt; it waits there and arms when it can be seen (`visibilitychange`,
  `pwClose`). A mouse press and an activating key are recorded apart, so a key on the next
  card can't vouch for a mouse press that began on the card before.
- Step 2 (codex-diff r1): `reaches_out()` reads a command line by line, so a comment ends
  with its line; a quoted newline falls back to the word search.
- Step 1 (codex-diff r2): picture consent on top of a card holds it too, and the card arms
  when consent closes. An activating key that made no click leaves no record.
- Step 2 (codex-diff r2): a redirection target is a file, not a command; a line
  continuation joins the word. Quoted punctuation (`echo ';' curl`) still shows the line
  needlessly; it is a label, so that errs on the side of saying it.
- Step 1 (codex-diff r3): the 500 ms count from the frame after the filled-in card is drawn
  (two animation frames), not from when it was queued. Until then the card is held; with no
  frames nothing is drawn, so it waits (r4 removed a 1 s fallback that could start the count
  before a draw).
- Step 2 (codex-diff r3): an agent's edit card with no usable project folder names the
  edited file's folder, like Nixi's own.
- Step 1 (codex-diff r5): the guard compares the input's own time (`e.timeStamp`), so a key
  pressed inside the 500 ms but handled late by a busy page is still held; mouse presses are
  recorded per pointer (two fingers, two cards). The per-pointer record has no automated
  test: the headless harness drives one pointer.
- Step 1 (owner asked for agy and Fable reviews; agy-diff r1, fable r1): a press is recorded
  with its time and only on its first keydown (a repeat is the same press), so a held Space
  can't move to the next card and a Space pressed inside the 500 ms and released after it is
  held. Only Enter's or Space's own release ends the key record (a Shift release no longer
  does); records end on window `blur`, and a pointer's record ends just after its release
  anywhere. A click without a pointer id uses one shared mouse record.
- Step 3 (same reviews): the Space cases run with Settings open, the one state where Space
  reaches a card button (push-to-talk takes it otherwise, and an open ask box takes the
  focus); a first case proves Space answers there. The password prompt case opens the real
  prompt (`askpass` event) over an armed card. Two pointers are tested with synthetic
  PointerEvents, the release and its click in one task as a browser sends them. Two-card
  cases wait for the first card before asking for the second: two requests at once reached
  the page in either order, which made the test flaky.
- Step 2 (agy-diff r1): in `reaches_out()` a separator resets a pending redirection, and
  `<(` / `>(` start a new command.
- Step 1: the command path that shows a hidden window (`hiddenNow=false; restore(15000,true)`,
  6761) also arms a waiting card, like `nixiShown`.

## Evidence

- 1 red: `nix develop .#ci -c python3 -B tests/test_approve_e2e_fit.py` on the page before step 1 (086b95d) → FAILED, 13 checks, among them "Enter on a focused no answers no {"ok":true}"
- 1: `nix develop .#ci -c python3 -B tests/test_approve_e2e_fit.py` → OK, all 25 checks passed
- 1: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_agent_approve_fit.py test_stage_focus_fit.py` → 2/2 files passed
- O1: `nix develop .#ci -c python3 -B tests/test_approve_e2e_fit.py` → ok early clicks on yes, no, always and Answer in the terminal; ok card shown from a hidden window
- O2: `nix develop .#ci -c python3 -B tests/test_approve_e2e_fit.py` → ok second click, repeated keys, press spanning two cards, Enter on a focused no
- O4: `nix develop .#ci -c python3 -B tests/test_approve_e2e_fit.py` → ok deny keeps the file, allow removes it
- O5: `nix develop .#ci -c python3 -B tests/test_approve_e2e_fit.py` → ok a spoken yes reaches the server while the card is arming
- 2 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_approvals.py test_agent_approvals.py` before the server change → FAILED (test_reaches_out, test_beyond_on_the_card_and_aloud, test_detail_and_publication)
- 2 red: `nix develop .#ci -c python3 -B tests/test_approve_e2e_fit.py` with the wording checks, before the page change → FAILED (TypeError: no #apWho)
- 2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_approvals.py test_agent_approvals.py test_lang.py test_lang_words.py` → 4/4 files passed, 3 of 3 runs
- 2: `nix develop .#ci -c python3 -B tests/test_approve_e2e_fit.py` → all passed, 2 of 2 runs
- 2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_agent_approve_fit.py test_stage_focus_fit.py test_approvals.py test_agent_approvals.py test_lang.py test_lang_words.py test_consent_fit.py` → 7/7 files passed
- O3: `nix develop .#ci -c python3 -B tests/test_approve_e2e_fit.py` → ok who and where on Nixi's own, an edit, another agent's and a bridge card, with and without the beyond line
- O3: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_approvals.py test_agent_approvals.py test_lang.py` → 3/3 files passed
- 1 red: `nix develop .#ci -c python3 -B tests/test_approve_e2e_fit.py` with the r1 checks on 4960ffa → FAILED, 5 checks: a key vouching for an earlier press, a card behind the password prompt, a card in a background tab
- 1: `nix develop .#ci -c python3 -B tests/test_approve_e2e_fit.py` → all passed, with fresh Y, N, Escape and Enter, clicks with no press on no and always, and a spoken yes sent while the card is held
- 2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_approvals.py test_agent_approvals.py` → 2/2 files passed (with `ls # note` then `curl x`)
- 1 red: `nix develop .#ci -c python3 -B tests/test_approve_e2e_fit.py` with the r2 checks on 4dada74 → FAILED, 3 checks: Y under the consent dialog, a card shown when consent closes
- 1: `nix develop .#ci -c python3 -B tests/test_approve_e2e_fit.py` → all passed, the cross-card cases now assert each card is on screen and the fresh answer
- 2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_approvals.py test_agent_approvals.py test_consent_fit.py test_consent.py` → 4/4 files passed, 3 of 3 runs
- 1 red: `nix develop .#ci -c python3 -B tests/test_approve_e2e_fit.py` with the r3 check on 527ceaa → FAILED: a key soon after a slow first draw
- 1: `nix develop .#ci -c python3 -B tests/test_approve_e2e_fit.py` → all passed
- 2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_approvals.py test_agent_approvals.py test_agent_approve_fit.py test_stage_focus_fit.py` → 4/4 files passed
- 1: `nix develop .#ci -c python3 -B tests/test_approve_e2e_fit.py` after codex-diff r4 → all passed; the slow-draw check still fails on 527ceaa
- 2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_approvals.py test_agent_approvals.py` after codex-diff r4 → 2/2 files passed
- 1 red: `nix develop .#ci -c python3 -B tests/test_approve_e2e_fit.py` with the r5 check on 5fac12d → FAILED: a key pressed inside the guard, handled 153 ms after it
- 1: `nix develop .#ci -c python3 -B tests/test_approve_e2e_fit.py` after codex-diff r5 → all passed
- 2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_approvals.py test_agent_approve_fit.py test_stage_focus_fit.py` after codex-diff r5 → 3/3 files passed
- 3: `nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py --exclude test_accessories_fit.py --exclude test_new_character_fit.py` on 4fdcfa8 → 138/138 files passed
- 3: `nix develop ..#ci -c python3 -B -m unittest test_character_fit`, `test_new_character_fit`, `test_accessories_fit` on 4fdcfa8, each alone → OK (10, 6 and 1 tests); under the runner's 300 s limit, shared with the main suite, all three timed out without a failure
- 1 red: `nix develop .#ci -c python3 -B tests/test_approve_e2e_fit.py` with the agy/Fable checks on 4fdcfa8 → FAILED, 2 checks: a held Space that began on the first card, a Space pressed inside the guard and released after it
- 1 red: the same test on 5fac12d (one press record for all pointers) → FAILED, among them "pointer A's release does not answer the card pointer B is pressing"
- 1: `nix develop .#ci -c python3 -B tests/test_approve_e2e_fit.py` → all passed, 4 of 4 runs, two at a time
- 2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_approvals.py test_agent_approvals.py test_agent_approve_fit.py test_stage_focus_fit.py` → 4/4 files passed
- 3: `nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py --exclude test_accessories_fit.py --exclude test_new_character_fit.py` on 39e9abb → 138/138 files passed

## Review triage

- codex-plan r1: 8 findings
- codex-plan r1 F1 [blocker] the page-wide key handler answers cards past the guard => fixed (plan/2026-12-21-224-approval-click-guard.md)
- codex-plan r1 F2 [blocker] the timer can run out while the window is hidden => fixed (plan/2026-12-21-224-approval-click-guard.md)
- codex-plan r1 F3 [blocker] a press can start on one card and end on the next => fixed (plan/2026-12-21-224-approval-click-guard.md)
- codex-plan r1 F4 [blocker] the double-click and held-key tests pass without a guard => fixed (plan/2026-12-21-224-approval-click-guard.md)
- codex-plan r1 F5 [blocker] the firm sentence and the command-word rule can be wrong => fixed (plan/2026-12-21-224-approval-click-guard.md)
- codex-plan r1 F6 [blocker] publishers are classified from the wrong fields => fixed (plan/2026-12-21-224-approval-click-guard.md)
- codex-plan r1 F7 [blocker] O1, O4 and O5 tests can pass vacuously => fixed (plan/2026-12-21-224-approval-click-guard.md)
- codex-plan r1 F8 stage_focus_fit.mjs must change; keep approval_say() output => fixed (plan/2026-12-21-224-approval-click-guard.md)
- codex-diff r1: 7 findings
- codex-diff r1 F1 [blocker] a card behind the password prompt is answerable as soon as it shows => fixed (app/static/index.html)
- codex-diff r1 F2 [blocker] a card in a background tab keeps its timer running => fixed (app/static/index.html)
- codex-diff r1 F3 [blocker] a keydown on the next card replaces the press record of a held mouse press => fixed (app/static/index.html)
- codex-diff r1 F4 [blocker] early-input tests could pass with a broken time guard (fresh keys, clicks with no press, always) => fixed (tests/approve_e2e_fit.mjs)
- codex-diff r1 F5 [blocker] the voice test proves only an eventual answer, not one sent while held => fixed (tests/approve_e2e_fit.mjs)
- codex-diff r1 F6 a key that activates nothing leaves a stale press that drops the next assistive click => fixed (app/static/index.html)
- codex-diff r1 F7 a shell comment hides the warning for the next line's command => fixed (app/server.py)
- codex-diff r2: 5 findings
- codex-diff r2 F1 [blocker] picture consent can cover a card while its guard runs, and Y or N reach the card => fixed (app/static/index.html)
- codex-diff r2 F2 [blocker] the cross-card tests could pass with the next card still queued => fixed (tests/approve_e2e_fit.mjs)
- codex-diff r2 F3 a stale key record can drop the first assistive click => fixed (app/static/index.html)
- codex-diff r2 F4 reaches_out() treats a redirection target as a command and splits a line continuation => fixed (app/server.py)
- codex-diff r2 F5 the publication test still reads the event list before the card is published => fixed (tests/test_agent_approvals.py)
- codex-diff r3: 4 findings
- codex-diff r3 F1 [blocker] the 500 ms start before the card is filled in and drawn => fixed (app/static/index.html)
- codex-diff r3 F2 the wording check could read a dismissed card => fixed (tests/approve_e2e_fit.mjs)
- codex-diff r3 F3 an agent edit with no project folder loses its folder label => fixed (app/server.py)
- codex-diff r3 F4 a numbered redirection (2>/dev/null curl x) hides the command => fixed (app/server.py)
- codex-diff r4: 5 findings
- codex-diff r4 F1 [blocker] the slow-draw test could install its stub after the card arrived => fixed (tests/approve_e2e_fit.mjs)
- codex-diff r4 F2 the 1 s fallback could start the count with no frame drawn => fixed (app/static/index.html)
- codex-diff r4 F3 the early-click test checked the server, not that nothing was sent; always untested after the guard => fixed (tests/approve_e2e_fit.mjs)
- codex-diff r4 F4 an agent edit folder with spaces lost its label => fixed (app/server.py)
- codex-diff r4 F5 sudo -u root curl and 2>&1 curl hid the command => fixed (app/server.py)
- codex-diff r5: 4 findings
- codex-diff r5 F1 [blocker] a key pressed inside the guard but handled late by a busy page is accepted => fixed (app/static/index.html)
- codex-diff r5 F2 [blocker] overlapping pointers share one press record => fixed (app/static/index.html)
- codex-diff r5 F3 the early-yes test did not prove the early click was ignored => fixed (tests/approve_e2e_fit.mjs)
- codex-diff r5 F4 a path-qualified sudo (/usr/bin/sudo ssh h) hid the command => fixed (app/server.py)
- agy-diff r1: 5 findings
- agy-diff r1 F1 [blocker] a held or early Space on a focused card button gets past the guard and the press check; any keyup ended the key record => fixed (app/static/index.html)
- agy-diff r1 F2 a key record could outlive a press whose release happened outside the card => fixed (app/static/index.html)
- agy-diff r1 F3 pointer records had no time, no fallback without a pointer id, and stayed after a release outside the card => fixed (app/static/index.html)
- agy-diff r1 F4 reaches_out() missed a command after a quoted > before && and inside <( ) => fixed (app/server.py)
- agy-diff r1 F5 the Space case could not exercise the guard; the password case faked the prompt => fixed (tests/approve_e2e_fit.mjs)
- fable r1: 3 findings
- fable r1 F1 [blocker] a held Space's repeats move its record to the next card => fixed (app/static/index.html)
- fable r1 F2 the existing Space case is vacuous while push-to-talk takes Space => fixed (tests/approve_e2e_fit.mjs)
- fable r1 F3 [blocker] a key pressed inside the 500 ms and released after it answers => fixed (app/static/index.html)
