---
status: approved
issue: 146
author: olafkfreund
---

# Intent: Make the headphone-cup sway check deterministic

## Problem

`fit-slow` failed on main once (run 46188535950, after #134, a docs-only change that had passed on its PR):

```
FAIL robot: headphone cups clear face and marks  14/0/28/0/head sway translate(0 -4) rotate(7.02) scale(1.000) translate(0 4)
```

**The check:** the headphone case in `tests/character_fit.mjs` (about lines 210–235) sets the sway spring `G.sitW` to
`sway/.9784` with no velocity. It runs one 16 ms `frame()` and expects the head transform to read exactly
`rotate(±7.00)` at full sway (±28).

**Why it flakes:** that only holds if the spring's target is 0 on that frame. In `app/static/index.html` (about line
3139) the target is `clamp(-G.tilt.v*1.6 - G.gx.v*1.2 - dxp*.08, -28, 28)`. It depends on:

- the velocity of the tilt and gaze springs (`G.tilt.v`, `G.gx.v`);
- the window drift and shiver (`dxp`, line 2991).

The test never zeroes these. It waits 1400 ms after each gaze change and assumes everything has settled. When the
gaze spring (gaze 14 in the failure) or a shiver is still moving, the target is slightly off 0, and the head reads 7.02
instead of 7.00.

**How often:** this is the only failure of this check in the last 60 CI runs I scanned. It depends on timing, not on a
real drawing fault. It still fails a merge at random and makes people re-run CI.

## Proposed outcome

The headphone check gives the same result on every run:

- **The real check stays:** do the cups' ink clear the face and the marks, and is the head at the expected angle?
- **The input is fixed:** the check controls everything that feeds the sway target, instead of waiting for it to
  settle.
- **Real faults still fail it:** if the head angle or the cups really drift, the check still catches that.

## Affected users and systems

- **`tests/character_fit.mjs`:** the headphone case. It runs for every character with headphones, in the `fit-slow`
  CI job and locally through `test_character_fit.py`.
- **App code:** none expected. This is a test-only change unless the investigation finds a real fault.
- **Hosts:** none: nothing ships.

## Constraints

- **Keep the strength:** don't loosen the check into something that passes on a real fault. The exact angle and the
  cup bounds stay meaningful.
- **No hidden fixes:** no sleeps or retries that only make the flake rarer.
- **Proof:** the fix must be shown deterministic, for example by forcing a moving gaze spring or a shiver on the
  checked frame and showing the check still gets 7.00.

## Open questions

1. **How to fix it:** zero the inputs (`G.tilt.v`, `G.gx.v`, `G.dx` and the shiver) on the checked frame, which keeps
   the exact `7.00`; or compare the angle within a small tolerance (±0.1°). I lean towards zeroing the inputs: it keeps
   the check exact, and a tolerance could hide a small real drift.
