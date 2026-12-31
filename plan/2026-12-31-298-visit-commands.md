---
status: draft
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
5. **An id runs once.** The record is written to disk before anything starts. If it can't be written, nothing runs.
6. **`allow` runs at once**, also while the screen is locked or there is a meeting. **`ask` shows a card**; Allow needs a real mouse, pen or touch
   click with the click key. No answer in 60 seconds counts as No.
7. **Nobody there:** locked, in a meeting or hidden, an `ask` command is refused at once. This is checked again at the click.
8. **razer goes quiet** for 6 seconds: the card is withdrawn. "Stop" on razer withdraws it at once. What has started is not undone.
9. **One command at a time** on p620; a second one gets "busy".
10. **Done means seen:** lock when the screen is locked within 3 seconds, pause when no player plays, restart when the new Nixi finds the
    request in its record. Suspend is never claimed as done: "p620 is going to sleep".
11. **Your words only.** Commands start from a sentence typed or spoken to Nixi on razer, as a full match in English, Norwegian or Polish, for a
    machine with a command key. No agent tool, no automatic second try. A lost answer is "I don't know whether p620 did it."
12. **Visits off**, or off for that machine, stops its commands too.
13. **The record:** time, machine, command and result of the last 200, on p620. Settings shows the last 20.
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
   `allow` for suspend, commands without a key.
   Deps: none
   Traps: the door is standard library only and reads nothing itself. A caller without commands must behave as today, byte for byte.
   Skills: none
2. **Running it.** New `app/visit_commands.py`, imported by the server, without importing it: the record, the states, one at a time, the time limits and the
   four commands with their checks. `app/visits.py:138` (`Desk._one`) passes command lines on. `app/server.py:13904`: what it needs is handed in: allowed, hold,
   locked (`:5409`), players, restart, suspend, number of running tasks.
   - Fixed argument lists, no shell, 10 seconds at most.
   - Quick results come with the first answer (up to 0.7 seconds); others with a status request.
   - Restart: record, answer, then restart. At start, an open `restart-nixi` entry younger than two minutes becomes done; any other open
     entry becomes "unknown"; a card still open becomes withdrawn.
   - Suspend: 2 seconds after razer has fetched the answer, at most 4 after the click.
   → verify by `test_visit_commands.py`, with stand-ins that count their runs: same id twice, at the same moment and across a restart; record not
   writable; hold before and at the click; silence, cancel before, during and after the click; two at once; each failure.
   Deps: 1
   Traps: tests must never lock, pause, restart or suspend this computer: the stand-ins are on by default in `tests/nixi_env.py`, and the module has
   no default that runs a real program. A test server needs its own `XDG_RUNTIME_DIR`.
   Skills: none
3. **The click.** `app/server.py`, beside `/api/grant` (`:14960`): `/api/visit/allow` `{id, answer}`, the window's token only (not in `TOOL_PATHS`), Allow only with
   `_click()`. `app/static/index.html`: the card with the machine, the command, the number of running tasks, and for suspend that it can't be woken from
   there. → verify by `test_visit_command_fit.py`: a script's click, the keyboard, a spoken "yes" and an old card allow nothing; a real click allows once.
   Deps: 2
   Traps: a waiting approval card goes first. The card must not take the keyboard focus. Text is set as text, never as HTML.
   Skills: none
4. **Asking.** `app/peers.py:48` reads `command_key_file`. `app/visits.py:292` (`Asker`): send, ask for the result every 2 seconds, stop, and the sentences.
   `app/quick.py:531`: the phrases, in `app/lang/*.json`. `STOP_HOOKS` cancels. → verify by `test_visit_phrases.py` and `test_visit_commands.py`: near misses are
   ordinary speech; every state has a sentence in three languages; a lost answer is never sent again.
   Deps: 1
   Traps: `quick.handle` has several callers; a command may come only from the typed or spoken one, so the others must not start it.
   Skills: none
5. **The scene and the record.** `app/static/index.html:4895`: the visit window with the result; p620's small scene says who did what; the last 20 in Settings under
   visits. → verify by `test_visit_command_fit.py`, with reduced motion and the notch layout as well.
   Deps: 3, 4
   Traps: headless Chromium with `--disable-gpu` only. Nothing is drawn behind the lock screen.
   Skills: none
6. **Together.** `tests/test_visit_two.py`: two test Nixis and the real door run all four with stand-ins. `tests/visit_vm.nix`: the second key and an unlisted
   command. `docs/GUIDE.md`, `docs/SHOWCASE.md`, `docs/media/coverage.py`, `docs/media/promo/inventory.md`. → verify by those tests, `nix flake check`, and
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

None yet.

## Evidence

None yet.

## Review triage

None yet.
