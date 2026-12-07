---
status: approved
issue: 146
spec: spec/2026-12-07-146-robot-cup-sway-flake.md
tiers:
  1: "light — one test line in one file, with the existing character fit check"
reviewers:
  - codex (diff)  # a provider other than the implementer (Claude, the manager); no plan review: the only step is light with a check
files:
  - plan/2026-12-07-146-robot-cup-sway-flake.md
  - tests/character_fit.mjs
dependencies: []
---

# Plan: Make the headphone-cup sway check deterministic

The manager does the one step; there are no hand-offs.

**Approved decision:** the headphone case's head-sway check compares the parsed `rotate(...)` angle within ±0.05° of
`±7`, instead of matching the string `rotate(±7.00)` exactly.

- **Why:** the sway target is fed by the tilt, gaze and window springs, and those step inside the same `frame()`.
  Their leftover motion gives a few hundredths of a degree: 7.02 in the failing run.
- **Unchanged:** the cup-ink bounds and the left-cup `rotate(-20.00) scale(1.070)` check.
- **Not in scope:** the skull "meeting tie" check.

## Steps

1. `tests/character_fit.mjs:223`: replace
   `!head.includes('rotate('+Math.sign(sway)*7+'.00)')` with a parse of the rotate value:
   `(m=>!m||Math.abs(+m[1]-Math.sign(sway)*7)>.05)(head.match(/rotate\((-?[\d.]+)\)/))`.
   - A missing rotate still fails.
   - The pushed message still carries the whole transform.

   **Proofs** (temporary, never committed). Run the robot-only case by setting `CHARACTER_ONLY`/the id filter the
   test already offers, or the full `test_character_fit.py` if there is none:
   - **Red:** with the old check and an injected `G.gx.v=3;` before `frame(ts)` in the case, the check fails with a
     few hundredths of drift. Record the angle.
   - **Fixed:** the same injection with the new check passes.
   - **Still catches a real fault:** with the page's head factor `G.sitW.x*.25` → `*.2` at
     `app/static/index.html:3145` (both `hb` and `hf`), the new check fails. Revert.

   Verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py --deadline 1800 test_character_fit.py` → pass.
   Deps: none
   Traps:
   - Headless `--disable-gpu` browsers only (the test's own `start_browser`).
   - Never commit the injections. Check `git diff` is the one test line before committing.

## Post-merge

1. Close #146 with the PR. Nothing ships: no release or deploy.

## Tests

`nix develop .#ci -c python3 -B .github/ci/run_tests.py --deadline 1800 test_character_fit.py` → pass, then the PR's
`fit-slow` job.

## Rollback

Revert the commit; the exact match returns.

## Deviations

- Step 1: the regex sits inside a template literal that the test evaluates in the page, so its backslashes are doubled in the source (`/rotate\\((-?[\\d.]+)\\)/`). The first try with single backslashes failed the injected run.

## Evidence

- 1: 7f251ac (tests/character_fit.mjs)
- 1 red: `python3 -B -m unittest test_character_fit.CharacterFit.test_robot` with the old exact check and `G.gx.v=3` injected before the checked frame → FAIL robot: head sway … rotate(-7.01)
- 1: the same run with the new check and the same injection → OK
- 1: the same run with the new check and the page's head factor `G.sitW.x*.25` → `*.2` (reverted) → FAIL robot: head sway … rotate(-5.60)
- 1: d892a2c (NaN fix); `node -e` predicate probe → 7.00/7.02/-7.01 ok; 7..00, 7.06, -5.60 and no rotate are faults
- 1: `nix develop .#ci -c python3 -B .github/ci/run_tests.py --deadline 1800 test_character_fit.py` (at d892a2c) → 1/1 files passed

## Review triage

- codex-diff r1: 2 findings
- codex-diff r1 F1 a head angle that does not parse (rotate(7..00)) gave NaN, and NaN > .05 is false, so it passed => fixed (d892a2c)
- codex-diff r1 F2 the full test_character_fit.py run was not yet recorded => fixed (plan/2026-12-07-146-robot-cup-sway-flake.md: 1/1 files passed at d892a2c)
