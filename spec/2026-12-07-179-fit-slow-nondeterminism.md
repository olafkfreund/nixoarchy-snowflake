---
status: approved
issue: 179
intent: intent/2026-12-07-179-fit-slow-nondeterminism.md
---

# Spec: Make the character fit checks deterministic

## Findings so far

**einstein eyes** (`tests/character_fit.mjs:228-244`): the cause is **not found**.
- The check waits real time on the live page: 1.4 s per state, then ten samples 60 ms apart.
- **Refuted (codex plan review r1):** a random eye dart isn't the cause. During "gaze down", `gazeHook` replaces the
  dart before the eye springs move (`app/static/index.html:3028-3029`).
- **Still open:** spring state left from the previous state, a mood or blink, or the 60 ms samples landing on different
  frames.

**skull tie** (`:605-628`):
- The check samples the happy bounce on real animation frames for 1.4 s and takes the smallest gap.
- A gap of 0.06 means that, at some point in the bounce, the tie really did come within 0.06 of the jaw.
- Whether a frame lands near that moment depends on the runner's speed. So this may be a real art fault that the
  check catches only sometimes. That's not proven: gaze, tilt and the happy mood's lifetime also vary from run to run.

**pixels vs origin/main** (`:44-94`): the cause is **not found**.
- The clock, the dice and the animation loop are already pinned. No diffs in 28 local runs: 16 at full speed, 12 on
  2 loaded cores.
- **Two causes refuted:**
  - The server's look re-applying over the test's look: forcing it gives about 46,000 px off, while CI saw
    1,779-6,479 px off.
  - The idle timer: its result is the same on both pages at the pinned clock.
- **Still unexplained:** about a dozen page timers run on real time during the 250 ms before each screenshot
  (`agentTick`, a 400 ms sync, `stageTick`, `gaugeLoop`, `musRefresh` and others).
- **The pages are served differently:** "mine" is served with the fixture and Night Shift plugins, and origin/main
  without them.
- **No evidence:** CI keeps no screenshots of a failure.

## Design

**Evidence first, for all three checks** (owner's decision, after the codex plan review r1). This task doesn't fix any
check. It makes every failure of the three checks leave what it saw, so each fix can be written from real data in a
follow-up spec under #179.

- **Where the evidence goes:** when `$NIXI_FIT_ARTIFACTS` is set, a **failing** check writes its evidence there.
  - The trigger is the check's own pass/fail, not a pixel count. So a size mismatch or a music opacity failure is
    captured, and an allowed snowflake difference isn't.
  - Unset, nothing is written: local runs are unchanged.
- **pixels:** both screenshots as PNG, a diff mask as PNG and a JSON line with the counts, the size of each image and
  the music opacities. If the two images differ in size, both are saved and there's no mask.
- **einstein eyes:** for the failing state, a JSON file:
  - every sample's eye boxes with its `lastTs` and `performance.now()`;
  - `prevMood`, `transientUntil`, the gaze springs `G.gx` and `G.gy` (`x`, `v`), `talkGaze` use, and the blink and
    lid state;
  - one screenshot of the page at the end.
- **skull tie:** for the failing case, a JSON file with every sample's gap and visibility, its `lastTs`, `prevMood`,
  the tilt and gaze springs, and how many happy samples there were. Plus one screenshot at the end.
- **CI:** `fit-slow` sets `NIXI_FIT_ARTIFACTS` to a folder under `runner.temp`, and on failure uploads it with
  `actions/upload-artifact`, pinned by SHA (v7.0.2, `cf430e030ddbb5b0abf93d22962f4752f3646cd9`), kept 7 days.
- **Nothing else changes:** no check's thresholds, timing or pass condition move. `fit-slow` stays as flaky as it is
  today until the follow-ups land.

## Alternatives rejected

- **A fixed test clock for einstein and skull** (the first version of this spec): codex plan review r1 showed three
  problems.
  - Calling `frame(ts)` by hand reschedules `requestAnimationFrame(frame)` on every call.
  - The starting state, `talkGaze`'s randomness and `poke()`'s expiry use separate clocks.
  - For einstein, the result would be steady without knowing what varied, which could hide a real fault.

  This may still be the fix, once the evidence names the cause.
- **Retries, or re-running failed tests:** the intent rules them out, because they hide the cause.
- **Looser thresholds:** the failing diffs are sharp (pixels worst 230 of 255; a tie gap of 0.06), so a loose enough
  threshold would also pass real faults.
- **Guessed fixes, such as stubbing page timers or serving both pages the same way:** two guesses are already refuted.

## Risks

- **The flakes stay until the follow-ups.** CI keeps going red on unrelated PRs now and then. Each red run now leaves a
  download that explains it.
- **The evidence code can't change a result.** It runs only after a check has failed, and only when the variable is
  set. It must not throw: a failure to write evidence is logged and the check's own result stands.
- **Uploads add CI time:** only on failure, a few seconds.
- **Hosts:** none. The changes are to tests and CI only.

## Verification

For each of the three checks, force a failure with a temporary change, then remove it:

| Check | Forced failure |
|---|---|
| pixels | a difference on "mine" only |
| einstein | `gazeHook` pushed to ±30 for "gaze down" |
| skull | the tie moved 4 units up |

For each forced failure:
- the check fails, with the same message as before;
- the evidence files appear;
- the JSON parses, and the pixel mask marks the changed pixels.

Then, without the forced changes:
- with the variable set, the checks pass and the folder stays empty;
- without it, nothing is written.

`test_character_fit.py` passes locally once, and in the PR's `fit-slow` job (or fails only on a known flake, which
then leaves its evidence).
