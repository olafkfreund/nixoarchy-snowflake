---
status: approved
issue: 298
spec: spec/2026-12-31-298-visit-commands.md
tiers:
  1: "heavy: the door lets another machine start something here"
  2: "heavy: it runs commands, exactly once, and only after the right permission"
  3: "heavy: the click that allows a command"
  4: "standard: phrases, sentences and the asking side"
  5: "standard: the scene and the list in Settings"
  6: "standard: two test Nixis end to end, the machine test, guide and showcase"
reviewers:
  - codex (plan)    # another machine can start something here: a second reader before any code
  - codex (diff)    # a reader who did not write it
files:
  - intent/2026-12-31-298-visit-commands.md
  - spec/2026-12-31-298-visit-commands.md
  - plan/2026-12-31-298-visit-commands.md
  - app/visit_serve.py
  - app/visit_wire.py
  - app/visit_commands.py
  - app/visits.py
  - app/peers.py
  - app/quick.py
  - app/server.py
  - app/static/index.html
  - app/lang/*.json
  - nix/visit.nix
  - nix/visit-module.nix
  - flake.nix   # checks only, no input changes
  - tests/nixi_env.py
  - tests/visit_vm.nix
  - tests/test_visit_serve.py
  - tests/test_visit_commands.py
  - tests/test_visit_phrases.py
  - tests/test_visit_command_fit.py
  - tests/visit_command_fit.mjs
  - tests/test_visit_two.py
  - tests/test_peers.py
  - docs/GUIDE.md
  - docs/SHOWCASE.md
  - docs/media/coverage.py
  - docs/media/promo/inventory.md
dependencies: []
---

# Plan: run a command from a fixed list on another machine (#298)

razer asks and p620 runs in this text; any two machines work the same way. No coders: each step builds on the one before, so the manager
does them in one session. Line numbers are commit 3b49d55.

## Approved decisions

1. **Four commands**, fixed in the code: `lock`, `pause`, `restart-nixi`, `suspend`. razer sends a name, a random id and a look; nothing it
   sends reaches a process argument.
2. **The machine that runs it decides.** `services.nixi-visit.callers.*.commands` has one option per command: `lock` and `pause` take `ask` or
   `allow`, the other two only `ask`. All are unset by default, and then nothing can run. They reach the door as arguments.
3. **A second key.** A caller with commands needs `commandKeyFile`. The build fails when it is missing or a path used before; the door does not
   start when two keys have the same content. Each key gets 403 on the other key's requests.
4. **Two requests:** `POST /v1/command` `{cmd, id, look}`, and `POST /v1/command/status` `{id, cancel}`. The limits of visits apply; commands
   have their own "one every 2 seconds", status requests one per second.
5. **An id runs once, for good.** The record is written to disk before anything starts. The list keeps 200 entries, but every id ever used stays
   in a file of its own (33 bytes each). If either can't be read or written, nothing runs, and Settings says so.
6. **`allow` runs at once**, also while the screen is locked or there is a meeting. **`ask` shows a card**; Allow needs a real mouse, pen or touch
   click with the click key. No answer in 60 seconds counts as No. **One step decides**, under one lock: the card is still open, 60 seconds and
   6 seconds have not passed by the clock, nobody holds, visits are still on and allowed for that machine. Only then is "authorised" recorded.
7. **Nobody there:** locked, in a meeting or hidden, an `ask` command is refused at once. This is checked again at the click.
8. **razer goes quiet** for 6 seconds: the card is withdrawn. "Stop" on razer withdraws it at once: a cancel is never refused for coming too
   soon. What has started is not undone. An id belongs to the machine that sent it: another one can neither ask about it nor cancel it.
9. **One command at a time** on p620; a second one gets "busy".
10. **Done means seen:** lock when the screen is locked within 3 seconds, pause when no player plays, restart when the new Nixi finds the
    request in its record. Suspend is never claimed as done: "p620 is going to sleep".
11. **Your words only.** Commands start from a sentence typed or spoken to Nixi on razer, or your click on a quick action you saved with that
    sentence (the intent allows a click). A full match in English, Norwegian or Polish, for a machine with a command key. No agent tool, no automatic second try. A lost answer is "I don't know whether p620 did it."
12. **Visits off**, or off for that machine, stops its commands too.
13. **The record:** time, machine, command and result of the last 200, on p620, with refused and withdrawn ones. Settings shows the last 20.
    p620's Nixi first says what it will do ("I'll lock the screen"), then how it went.
14. **Known limit:** an agent on razer runs as the owner and can read the key. It gets no further than locking and pausing.
15. **Not in this version:** commands of your own, root, deploys, restarting the machine.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 "Ask p620 to lock its screen" makes p620's Nixi visit, do it and report | `test_visit_two.py` with stand-in programs; once each on the real machines after the setup | post-merge |
| O2 only commands on the running machine's list, no free text, never a shell | `test_visit_serve.py`, `test_visit_commands.py` | pre-merge |
| O3 the running machine decides: a click, or allowed without; a click is the default | `test_visit_commands.py`, `test_visit_command_fit.py`, flake check `visit-module` | pre-merge |
| O4 with nothing configured nothing runs, and visits work as now | `test_visit_serve.py`, the visit tests of #291 unchanged | pre-merge |
| O5 a record of who, what, when and the result, shown | `test_visit_commands.py`, `test_visit_command_fit.py` | pre-merge |
| O6 a key of its own | `test_visit_serve.py`, machine test `visit-door` | pre-merge |

## Steps

1. **The door.** `app/visit_wire.py`: `COMMANDS`, `CLICK_ONLY`, `clean_command`, `clean_status`, `clean_command_reply`; an id is 32 hex digits; a reply is a
   state from a fixed list, a look, and nothing else. `app/visit_serve.py:104` (`Handler`), `:128` (`read_callers`), `:147` (`main`): the two requests, the
   second key from the credential `<name>.command` (a caller's name can't contain a dot), `--commands NAME=lock:allow,suspend:ask`, separate rate
   limits. `nix/visit-module.nix:27`: `commands` and `commandKeyFile` with their checks. → verify by `test_visit_serve.py` and the flake check
   `visit-module`: strangers, either key on the other's request, equal keys, unknown and unlisted names, extra fields, oversized bodies,
   `allow` for suspend, commands without a key; a cancel straight after a status request gets through; a caller asking about another's id gets 403.
   The module check also reads the arguments and credentials the module makes, not only that it builds.
   Deps: none
   Traps: the door is standard library only and reads nothing itself. A caller without commands must behave as today, byte for byte.
   Skills: none
2. **Running it.** New `app/visit_commands.py`, imported by the server, without importing it: the record, the states, one at a time, the time limits and the
   four commands with their checks. `app/visits.py:165` (`Desk._one`) passes command lines on. `app/server.py:13904`: what it needs is handed in: allowed, hold,
   locked (`:5409`), players, restart, suspend, number of running tasks.
   - Fixed argument lists, no shell, 10 seconds at most.
   - Quick results come with the first answer (up to 0.7 seconds); others with a status request.
   - Restart: `restart_nixi()` (`app/server.py:14028`) refuses while the click key works, and keeps doing so for its own button. The part that starts
     the launcher becomes a helper that both use. Order: record "authorised", answer, restart.
   - At start: an "authorised" `restart-nixi` younger than two minutes becomes done; any other authorised entry becomes "unknown"; one that was
     still waiting for a click becomes withdrawn and never runs.
   - Players: a failed look at the players is "failed", not "nothing plays" (`media.players()` returns an empty list for both today).
   - Suspend: 2 seconds after razer has fetched the answer, at most 4 after the click.
   → verify by `test_visit_commands.py`, with stand-ins that count their runs: same id twice, at the same moment and across a restart; record not
   writable or damaged; the first id again after 201 commands and a restart; hold, visits off and this machine switched off, each before and at
   the click; a click just after 60 seconds; silence, cancel before, during and after the click; two at once; each failure; the record read again
   from disk.
   Deps: 1
   Traps: tests must never lock, pause, restart or suspend this computer: the stand-ins are on by default in `tests/nixi_env.py`, and the module has
   no default that runs a real program. A test server needs its own `XDG_RUNTIME_DIR`.
   Skills: none
3. **The click.** `app/server.py`, beside `/api/grant` (`:14960`): `/api/visit/allow` `{id, answer}`, the window's token only (not in `TOOL_PATHS`), Allow only with
   `_click()`. `app/static/index.html`: the card with the machine, the command, the number of running tasks, and for suspend that it can't be woken from
   there. → verify by `test_visit_command_fit.py`: a script's click, the keyboard, a spoken "yes" and an old card allow nothing; a real click allows once. The same against the server directly,
   with a card open: no click key, a wrong one, and the tool token are refused, and the count of started programs stays zero.
   Deps: 2
   Traps: a waiting approval card goes first. The card must not take the keyboard focus. Text is set as text, never as HTML.
   Skills: none
4. **Asking.** `app/peers.py:48` reads `command_key_file`. `app/visits.py:292` (`Asker`): send, ask for the result every 2 seconds, stop, and the sentences.
   `app/quick.py:531`: the phrases, in `app/lang/*.json`. The page ends an unanswered
   visit after 12 seconds (`app/static/index.html:4913`); one that waits for a click stays for 75. `/api/visit/end`, a click on the window and
   `STOP_HOOKS` all send the same cancel. → verify by `test_visit_phrases.py` and `test_visit_commands.py`: near misses are
   ordinary speech; every state has a sentence in three languages; a lost answer is never sent again; an agent's reply and a
   phone message with the same words start nothing.
   Deps: 1
   Traps: `quick.handle` has several callers (`app/media.py:250`, `app/server.py:15309`); only `/api/quick`, with the window's token, may start one.
   Skills: none
5. **The scene and the record.** `app/static/index.html:4895`: the visit window with the result; p620's small scene says who did what; the last 20 in Settings under
   visits. → verify by `test_visit_command_fit.py`, with reduced motion and the notch layout as well.
   Deps: 3, 4
   Traps: headless Chromium with `--disable-gpu` only. Nothing is drawn behind the lock screen.
   Skills: none
6. **Together.** `tests/test_visit_two.py`: two test Nixis and the real door run all four with stand-ins, with both
   sentences of the visitor, a click after 30 seconds, and "stop" straight after a status request. `tests/visit_vm.nix`: a listed command reaches
   the desk with its policy first; then the wrong key and an unlisted command are refused. `docs/GUIDE.md`, `docs/SHOWCASE.md`, `docs/media/coverage.py`, `docs/media/promo/inventory.md`. → verify by those tests, `nix flake check`, and
   `test_showcase.py`.
   Deps: 1, 2, 3, 4, 5
   Traps: the guide states the known limit (decision 14) in plain words.
   Skills: none

## Post-merge

1. Own small changes, each with its own plan: `peers.*.commandKeyFile` in nixi-nixarchy, then the key and the list in nixos_config, shown to the owner first.
2. O1 on the real machines: each command once, suspend last and only with the owner at p620.

## Tests

- The files named in the steps, each failing first. Then the full suite, the slow character tests, the plugin sandbox tests and `nix flake check`.
- Mutations: remove, one at a time, the click check, the record before the start, the list check in the door, and the check of the second key. A test must
  fail for each.

## Rollback

Remove `commands` from the configuration and deploy: the door then refuses both requests. Or revert the commit; the record file is ignored.

## Deviations

- Step 3: the card says whether Nixi is working, not a number of tasks: Nixi runs one task at a time, so there is no count to show.
- Steps 4 and 6: `tests/test_visit_command_ask.py` and `tests/test_visit_two_commands.py` are files of their own, so the slow parts run at the same time.

## Evidence

- 1: 5b198db
- 1 red: `run_tests.py test_visit_serve.py` before the code → errors in the new door tests, such as `test_a_listed_command_with_its_policy`
- 1: `run_tests.py test_visit_serve.py test_visits.py` → 40 and 33 tests pass; the visit tests also run on a door with commands
- 1: `nix build .#checks.x86_64-linux.visit-module` → builds
- 2: 2162ef2
- 2 red: `run_tests.py test_visit_commands.py` on the first version → a damaged record raised TypeError instead of refusing
- 2: `run_tests.py test_visit_commands.py` → 31 tests pass, with programs only written down
- 3: 5d7e551
- 3: `run_tests.py test_visit_command_fit.py test_grant_fit.py` → both pass
- 3: `run_tests.py test_visit_commands.py` → the route refuses no key, a wrong key and the tool token, and nothing is started
- 4: 890eebf
- 4: `run_tests.py test_visit_phrases.py test_visit_command_ask.py test_peers.py` → 14, 17 and 8 tests pass; the asking tests have a file of their own so both run at once
- 5: 4975c35
- 5: `run_tests.py test_visit_command_fit.py test_visit_fit.py` → both pass, the second unchanged
- 6: cd691bd
- 6: `run_tests.py test_visit_two_commands.py test_visit_two.py test_showcase.py` → all pass, with a click after 30 seconds and a restart
- 6: `nix build .#checks.x86_64-linux.visit-door` → passes: a listed command arrives with its policy, an unlisted one and both wrong keys get 403
- Mutations: without the click check, either save before the start, the list check, the second key, or the page's own click check, a test fails each time (6 of 6)
- O2: `run_tests.py test_visit_serve.py test_visit_commands.py` → 40 and 31 tests pass
- O3: `run_tests.py test_visit_commands.py test_visit_command_ask.py test_visit_command_fit.py` → 31, 20 and 1 tests pass; `nix build .#checks.x86_64-linux.visit-module` → builds
- O4: `run_tests.py test_visits.py test_visit_voice.py test_visit_fit.py` → pass, files unchanged
- O5: `run_tests.py test_visit_commands.py test_visit_command_fit.py` → pass
- O6: `nix build .#checks.x86_64-linux.visit-door` → passes
- Full suite: 167 of 169 files passed at 87f35e9; `test_visit_command_ask.py` (its timing, fixed in 03a506b) passed 4 of 4 after that and `test_camera_fit.py` 2 of 2
- Also: 17 of 17 slow character tests, 37 of 37 plugin sandbox tests and `nix flake check` pass

## Review triage

- codex-plan r1: 7 findings
- codex-plan r1 F1 [blocker] an id could run again once its record is gone => fixed (plan/2026-12-31-298-visit-commands.md)
- codex-plan r1 F2 [blocker] the restart helper refuses while the click key works, and recovery mixed up two states => fixed (plan/2026-12-31-298-visit-commands.md)
- codex-plan r1 F3 [blocker] settings, time limits and the caller were not checked at the click => fixed (plan/2026-12-31-298-visit-commands.md)
- codex-plan r1 F4 [blocker] the page ends a visit after 12 seconds, and a cancel could be refused as too soon => fixed (plan/2026-12-31-298-visit-commands.md)
- codex-plan r1 F5 a saved quick action looks the same as typed words => rejected: the owner saved the sentence and clicks it, which the intent allows
- codex-plan r1 F6 refusals could pass for the wrong reason => fixed (plan/2026-12-31-298-visit-commands.md)
- codex-plan r1 F7 no check for the first sentence, the stored results and a failed look at the players => fixed (plan/2026-12-31-298-visit-commands.md)
- codex-diff r1: 11 findings
- codex-diff r1 F1 [blocker] a second Nixi could write an old copy of the record => fixed (7928a24)
- codex-diff r1 F2 [blocker] the desk doesn't check that the door is the one asking => rejected: only the desktop user and the door's group reach the socket, and a program running as that user can lock or suspend the machine and edit the record without Nixi
- codex-diff r1 F3 [blocker] a status request after 6 silent seconds revived the card => fixed (7928a24)
- codex-diff r1 F4 [blocker] stop was not looked at before sending, and waited for a request on its way => fixed (7928a24)
- codex-diff r1 F5 [blocker] a missing or damaged list of ids was taken for a new one => fixed (7928a24)
- codex-diff r1 F6 [blocker] a waiting card still ran after the record broke => fixed (7928a24)
- codex-diff r1 F7 [blocker] whether somebody is there is looked up just before the lock, not under it => rejected: the look-up can take a second and must not block the door's answer; the click itself, on a card on the screen, shows that somebody is there
- codex-diff r1 F8 stop here did nothing before the card was drawn => fixed (7928a24)
- codex-diff r1 F9 200 refused requests could push the open command out of the list => fixed (7928a24)
- codex-diff r1 F10 Settings said a machine went to sleep, which nobody saw => fixed (7928a24)
- codex-diff r1 F11 two new test files are not in the plan's list => fixed (plan/2026-12-31-298-visit-commands.md)
