---
status: approved
issue: 146
intent: intent/2026-12-07-146-robot-cup-sway-flake.md
---

# Spec: Make the headphone-cup sway check deterministic

## Design

**The open question is decided the other way from the intent's lean: compare the angle within ±0.05°.**

**Why zeroing the inputs doesn't work:** the sway target, `-G.tilt.v*1.6 - G.gx.v*1.2 - dxp*.08` (`app/static/index.html`
line 3137), is computed from velocities that the same `frame()` call has just stepped:

- `G.tilt.to(...)` at line 2963;
- `G.gx.to(tx, dt)` at line 3022;
- `G.dx.to(0, dt)` plus the shiver at line 2991.

Each spring moves toward its own target: the mood tilt, the gaze and the window position. Setting `.v = 0` before
`frame(ts)` doesn't stop that step from giving them a velocity again, whenever `x` isn't already exactly at the
target. The test can't know those targets without copying the page's logic, which would make it brittle.

**The change** is in `tests/character_fit.mjs`, in the headphone case (about line 225):

- Replace the exact string match `head.includes('rotate('+Math.sign(sway)*7+'.00)')` by parsing the head's
  `rotate(...)` value and requiring `Math.abs(angle - Math.sign(sway)*7) <= 0.05`.
- The failure message still prints the full transform.
- The cup-ink bounds, which are what the check is for, are untouched. So is the left-cup `rotate(-20.00)` and
  `scale(1.070)` check, which nothing else feeds.

**Why 0.05° is tight enough:** the observed drift is 0.02°. One 16 ms spring step from other springs' leftover motion
can move the head only by a few hundredths of a degree. A real fault is far larger:

- no sway: 0°;
- a wrong factor: 0.25 → 0.2 gives 5.6°;
- the wrong sign: −7°.

At the drawing scale, 0.05° moves a cup edge by about 0.03 body units, well inside the clearance the bounds check
measures.

## Alternatives rejected

- **Zeroing `G.tilt.v`, `G.gx.v`, `G.dx` and the shiver:** the frame steps them again before the sway is computed
  (above). It would make the flake rarer, not gone.
- **Pinning each spring to its target:** it needs the page's target logic copied into the test (mood tilt, gaze,
  window drift), so the test would break on unrelated changes.
- **A retry or a longer wait:** the intent's constraints rule it out, because it hides the cause.
- **A wider tolerance (±0.1° or more):** not needed for the observed 0.02°, and it would admit more drift.

## Risks

- **A future change that alters the head angle by under 0.05°** wouldn't be caught. That's below anything visible.
- **The skull "meeting tie clears the jaw" check** failed once on PR #176 with a 0.06 gap. It may be the same class of
  timing flake, but it's a different check and out of scope here. If it recurs, it gets its own issue.
- **Hosts:** none. The change is test-only.

## Verification

- **Proof of determinism:** temporarily inject the failing condition on the checked frame (`G.gx.v = 3` before
  `frame(ts)`, which reproduces a few hundredths of drift).
  - The old exact check fails with that injection.
  - The new check passes.
  - Record both. Remove the injection afterwards.
- **Proof it still catches a real fault:** temporarily scale the head sway factor in the page (`G.sitW.x*.25` →
  `*.2`). The new check fails. Revert.
- **The suite:** `nix develop .#ci -c python3 -B .github/ci/run_tests.py --deadline 1800 test_character_fit.py` passes
  locally, then in the PR's `fit-slow` job.
