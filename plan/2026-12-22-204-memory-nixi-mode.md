---
status: draft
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

- `app/server.py` `/api/info` (~12264): `memory_count` is 0 when `BRIDGED` (the local
  file is not Nixi mode's memory), so the count badge (`#memCount`, page ~6176) hides.
- `app/static/index.html` `MEM_SHOW` (~5286): when `info.bridge`, reply "In Nixi mode
  what I remember lives in Nixi's learned facts. Say “remember that …” to add one." and
  open the panel.
- Panel `memory` (~5446): when `info.bridge`, skip the `list` request and the count
  update; show that line and the add box only.
- Add box (~5496): read the JSON reply; on `error` show it in the panel (a status line
  under the box) and `poke('sad')`; on `added` show "Saved." and `poke('wink')`. Bridged
  only; the local path keeps reopening the panel.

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
   Design; extend `tests/remember_fit.mjs` with bridged cases for O1-O3 (count the
   `/api/memory` requests by op; a 400 and a 409 reply each show their error) and a
   `tests/test_memory_bridge.py` case that `/api/info` reports `memory_count` 0 when
   bridged. → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py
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

None yet.

## Evidence

## Review triage
