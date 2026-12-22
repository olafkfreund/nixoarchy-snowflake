---
status: approved
issue: 204
coders:
  1: agy   # owner asked for agy and codex in parallel; codex is on #221
tiers:
  1: "standard — local page and server logic with a regression page test"
reviewers:
  - codex (plan)    # agent-team default plan reviewer
  - codex (diff)    # agent-team diff reviewer: agy implements
files:
  - plan/2026-12-22-204-memory-nixi-mode.md
  - app/server.py
  - app/static/index.html
  - tests/remember_fit.mjs
  - tests/test_remember_fit.py
  - tests/test_memory_bridge.py
  - docs/GUIDE.md
  - graphify-out/**
dependencies: []
---

# Plan: the memory panel and "what do you remember" in Nixi mode

## Why

In Nixi mode (bridged) notes are saved to Nixi's learned facts through the bridge
(#203), but:

- "What do you remember?" answers "I have N notes" from the local `memory.json`, which
  Nixi mode does not use, then opens the panel;
- the panel asks `/api/memory` for `list`, gets 403 and shows nothing, and sets
  `memory_count` to 0;
- the panel's add box ignores 400/409 replies, so a refused save is silent.

The bridge has no structured read or delete of LEARNED.md yet (checked on
nixi-nixarchy origin/master, 2026-12-22), so listing and forgetting stay out of scope.

## Proposed outcome

- **O1.** In Nixi mode, "what do you remember?" says that notes live in Nixi's learned
  facts and how to add one; it never counts local notes.
- **O2.** In Nixi mode the memory panel shows that explanation and the add box, makes no
  `list` request, and shows no count.
- **O3.** In Nixi mode a save from the panel's add box shows its result: the bridge's
  error text when refused (400 or 409), a confirmation when saved.
- **O4.** Outside Nixi mode nothing changes.

## Design

Page only, plus the count. `info.bridge` already tells the page it is in Nixi mode.

- `app/server.py` `state_info()` (~12264, returned by `GET /api/state` ~12318):
  `memory_count` is 0 when `BRIDGED`, without reading the local file (it is not Nixi
  mode's memory). In Nixi mode the Settings Memory entry stays hidden (`.nx`, page 110,
  1312); voice is the entry point.
- `app/static/index.html` `MEM_SHOW` (~5286): when `info.bridge`, reply "In Nixi mode
  what I remember lives in Nixi's learned facts. Say “remember that …” to add one." and
  open the panel.
- Panel `memory` (~5446): when `info.bridge`, skip the `list` request and the count
  update; show that line and the add box only.
- Add box (~5496): read the JSON reply; on `error` show it in the panel (a status line
  under the box) and `poke('sad')`; on `added` show "Saved." and `poke('wink')`. Bridged
  only; the local path keeps reopening the panel.
- `docs/GUIDE.md` (10-12): in Nixi mode "remember that …" and the panel's add box save to
  Nixi's learned facts; listing and forgetting are not available there yet.

Rejected: a bridge list/delete API (needs nixi-nixarchy work first, #248's follow-up);
hiding the panel in Nixi mode (the add box works and is useful).
Risk: low; text-only change in one mode, covered by page tests.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 "what do you remember?" in Nixi mode explains learned facts, no local count | `tests/remember_fit.mjs` | pre-merge |
| O2 the panel in Nixi mode shows the line and add box, no list request, no count | `tests/remember_fit.mjs` | pre-merge |
| O3 a refused panel save shows its error; a saved one confirms | `tests/remember_fit.mjs` | pre-merge |
| O4 outside Nixi mode nothing changes | existing `tests/remember_fit.mjs` cases, `tests/test_memory_bridge.py` | pre-merge |

## Steps

1. `app/server.py` ~12264 and `app/static/index.html` ~5286, ~5446-5450, ~5496 as in
   Design; `docs/GUIDE.md` 10-12. Tests, new bridged cases red first on origin/main:
   `tests/remember_fit.mjs` drives the real `MEM_SHOW` path with a nonzero sentinel
   `memory_count` and asserts the explanation, a visible add box and zero `list`
   requests; the add box gets real 400 and 409 statuses (not the harness's default 200)
   and a success, asserting the visible error or confirmation text after the click.
   `tests/test_memory_bridge.py`: seed one valid local note, assert standalone
   `GET /api/state` reports 1, bridged reports 0. O4 preservation cases (pass before and
   after): standalone, a seeded list, "what do you remember?" says the count and the
   panel renders the note; an add-box save refreshes the list. → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py
   test_remember_fit.py test_memory_bridge.py`, new cases red first on origin/main.
   Deps: none. Traps: page tests use headless Chromium with `--disable-gpu` via
   `tests/_browser.py`, never a desktop browser; server tests use `nixi_env`, never the
   real HOME. Skills: none

## Post-merge

1. On the desk in Nixi mode: ask "what do you remember?", open the panel, add a note.

## Tests

`nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py
--exclude test_accessories_fit.py --exclude test_new_character_fit.py` → all files pass.

## Rollback

Revert the PR.

## Deviations

- Step 1 (codex-diff r1): the bridged add box allows one save at a time, says when a save
  can't be confirmed (network failure, unreadable reply) and keeps the draft, and a late
  success clears the box only if it still holds the saved text. The tests assert the add
  request's text, and one existing case called `reset()` with count and status swapped
  (an invalid status 3); fixed.
- Step 1: the panel's error line uses the theme's `var(--tred,#e06c75)` (the terminal stage's red), not a new colour.

## Evidence

- 1 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_remember_fit.py test_memory_bridge.py` with the new tests on origin/main → 0/2 files passed, 13 failing checks (bridged MEM_SHOW, panel, add-box 400/409 cases; state memory_count 1 != 0)
- 1: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_remember_fit.py test_memory_bridge.py` → 2/2 files passed, twice
- O1: tests/remember_fit.mjs
- O2: tests/remember_fit.mjs
- O3: tests/remember_fit.mjs
- O4: tests/test_memory_bridge.py
- 1 red: `nix develop .#ci -c python3 -B tests/test_remember_fit.py` with the codex-diff r1 cases on ee3688a → failed: a network failure or unreadable reply did not say so, a second click sent 2 saves, a late success cleared a newer draft
- 1: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_remember_fit.py test_memory_bridge.py` after the codex-diff r1 fixes → 2/2 files passed, 3 of 3 runs

## Review triage
- codex-plan r1: 4 findings
- codex-plan r1 F1 [blocker] the count is in state_info/GET /api/state, and a zero assertion passes on old code without a seeded note => fixed (plan/2026-12-22-204-memory-nixi-mode.md)
- codex-plan r1 F2 [blocker] no standalone case exercises the changed panel paths => fixed (plan/2026-12-22-204-memory-nixi-mode.md)
- codex-plan r1 F3 the Settings entry is already hidden in Nixi mode; test the MEM_SHOW path, not the badge => fixed (plan/2026-12-22-204-memory-nixi-mode.md)
- codex-plan r1 F4 docs/GUIDE.md says memory is off in Nixi mode => fixed (plan/2026-12-22-204-memory-nixi-mode.md)
- codex-diff r1: 4 findings
- codex-diff r1 F1 [blocker] a network failure or unreadable reply could leave "Saved." showing => fixed (app/static/index.html)
- codex-diff r1 F2 [blocker] a double click sends two saves => fixed (app/static/index.html)
- codex-diff r1 F3 [blocker] a late success clears a newer draft => fixed (app/static/index.html)
- codex-diff r1 F4 the tests don't check the add request's text => fixed (tests/remember_fit.mjs)
