---
status: approved
issue: 179
intent: intent/2026-12-07-179-fit-slow-nondeterminism.md
---

# Spec: Make the character fit checks deterministic

## Findings so far

**einstein eyes** (`tests/character_fit.mjs:228-244`):
- The check waits real time on the live page: 1.4 s per state, then ten samples 60 ms apart.
- Random blinks, eye darts (`saccadeAt`), fidgets (`nextFidAt`) and idle swaps keep running on their own timers.
- A dart on top of "gaze down" can push an eye into the cheek mark, depending on when it fires.

**skull tie** (`:605-628`):
- The check samples the happy bounce on real animation frames for 1.4 s and takes the smallest gap.
- A gap of 0.06 means that, at some point in the bounce, the tie really did come within 0.06 of the jaw.
- Whether a frame lands near that moment depends on the runner's speed. So this may be a real art fault that the
  check catches only sometimes.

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

**The scope changes from the intent.** The intent asked for all four checks. Two get a deterministic fix now. The
pixel comparison gets the evidence a fix needs:

1. **einstein eyes: a fixed clock.** The check parks the random timers and steps the page itself, the way the pixel
   mode already does:
   - set `nextBlink`, `nextFidAt`, `saccadeAt` and `idleSwapAt` to `1e15` before each state;
   - replace each real wait with `frame(ts)` calls on a 16 ms clock: 88 frames for the 1.4 s settle, then four
     frames between each of the ten samples.

   The check then measures the gaze it names (left, right, up, down, a mood or talking), never a random dart on top.
2. **skull tie: a fixed clock.** The bounce is sampled on a fixed 16 ms clock by calling `frame(ts)` directly, over
   the same 1.4 s, so every run sees the same frames.
   - **If that run shows a minimum gap under 1:** the art really is at fault. The check stays strict and red. I stop
     and report it to you; I don't widen the check.
3. **Pixels: evidence first.**
   - **Save the screenshots:** when a state differs, the check writes both screenshots and a diff mask to
     `$NIXI_FIT_ARTIFACTS`.
   - **Keep them in CI:** `fit-slow` sets that variable, and on failure uploads the folder with
     `actions/upload-artifact`, pinned by SHA like the other actions.
   - **Then the fix:** the first failure that is captured shows what differs, and the fix follows in this same issue
     under a new spec. #179 stays open until that's done.

## Alternatives rejected

- **Retries, or re-running failed tests:** the intent rules them out, because they hide the cause.
- **Making the pixel check looser** (a pixel count, or a colour threshold for devil and music): the failing diffs are
  sharp (worst 230 of 255), so a loose enough threshold would also pass real art changes.
- **Guessing the pixel cause, for example stubbing every page timer during the capture:** it would add an untested
  change to a 6,000-line page without knowing it helps. Two guesses are already refuted.
- **Serving both pages the same way** (no plugins on "mine"): it may be part of the cause, but nothing shows that.
  The screenshots from the first captured failure will settle it.

## Risks

- **Eye darts aren't covered.** A dart on top of an extreme gaze isn't checked any more. A real collision there would
  pass. Today that case is only checked by chance, never reliably.
- **The skull check may turn red every time.** The fixed clock may show a real fault. It would then block CI until
  the art is fixed, which is what the check is for.
- **Uploads add CI time:** the upload runs only on failure, adds a few seconds and keeps the screenshots 7 days.
- **Hosts:** none. The changes are to tests and CI only.

## Verification

- **einstein:**
  - **The old check is flaky:** with an eye dart forced during "gaze down" (`saccadeAt=0` before the samples), the
    old check fails.
  - **The new check is deterministic:** with the same forcing, it passes, because it parks the dart.
  - **It still catches a real fault:** with the gaze range pushed past the face box (`gazeHook` ±30), it fails.
- **skull:**
  - The fixed-clock run gives the same minimum gap on 10 runs in a row.
  - Real fault: moving the tie 4 units up fails it.
- **pixels:** with a forced one-page difference (the temporary probe from the findings), the screenshots appear in
  the folder.
- **The whole suite:** `test_character_fit.py` passes 10 runs in a row locally, and then once in the PR's `fit-slow`
  job.
