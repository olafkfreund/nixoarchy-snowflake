---
status: draft
issue: 179
spec: spec/2026-12-07-179-fit-slow-nondeterminism.md
tiers:
  1: "standard — new fixed-clock sampling logic in one test case, with a red/green check"
  2: "standard — same pattern for the skull bounce; may expose a real art fault (stop rule below)"
  3: "standard — failure-only screenshot dump plus a CI upload step; checked by a forced difference"
  4: "light — runs and records the loops, no code"
reviewers:
  - codex (plan)  # agent-team on, and the steps are not all light
  - codex (diff)  # a provider other than the implementer (Claude, the manager)
files:
  - plan/2026-12-07-179-fit-slow-nondeterminism.md
  - tests/character_fit.mjs
  - .github/workflows/ci.yml
dependencies:
  - .github/workflows/ci.yml  # adds actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 (v7.0.2)
---

# Plan: Make the character fit checks deterministic

The manager does every step; there are no hand-offs. All the code is in `tests/character_fit.mjs` and CI.

## Approved decisions

- **einstein eyes and skull tie:** a fixed clock.
  - **Park the random timers:** set `nextBlink`, `nextFidAt`, `saccadeAt` and `idleSwapAt` to `1e15`, as the pixel
    mode does at `:72-73`.
  - **Step the page by hand:** call `frame(ts)` on a 16 ms clock instead of waiting in real time.
  - **Read in the same pass:** the frames and the readings run in one synchronous loop with no `await` between them,
    so the page's own animation loop can't step in. (JavaScript runs one task at a time.)
- **Skull stop rule:** if the fixed clock shows a minimum gap under 1, the art is at fault. The check stays strict, and
  the manager stops and reports to the owner. No widening.
- **Pixels: evidence first, not a fix.**
  - When a state differs, the check writes both screenshots and a diff mask to `$NIXI_FIT_ARTIFACTS`.
  - CI uploads that folder only on failure, kept 7 days.
  - The fix comes later in #179, under a new spec.
- **Ruled out:** retries, looser thresholds and guessed pixel fixes.

## Steps

1. **einstein eyes:** `tests/character_fit.mjs:228-244` (the `states` loop in the eyes case).
   - **The settle:** in place of `await new Promise(r=>setTimeout(r,1400))` (`:233`), add
     `let ts=lastTs; const step=n=>{ for(let k=0;k<n;k++){ ts+=16; nextBlink=nextFidAt=saccadeAt=idleSwapAt=1e15; frame(ts); } }; step(88);`.
   - **The samples:** in place of the 60 ms wait between them (`await new Promise(r=>setTimeout(r,60))`), use
     `step(4)`.
   - **Nothing else changes:** the state setup, the hit test and the pushed message stay as they are.

   **Proofs** (temporary, never committed; run `CharacterFit.test_einstein`, or the method the test file names for
   einstein):
   - **Red:** in the old code, add `saccadeAt=0;` before the sample loop for "gaze down". Run it 3 times: the check
     fails at least once, or the forced dart shows in the eye box. Record which.
   - **Fixed:** the new code with the same line passes 3 out of 3.
   - **Real fault:** the new code with `gazeHook=()=>[0,30]` for "gaze down" fails.

   Verify by `nix develop .#ci -c python3 -B -m unittest test_character_fit.CharacterFit.test_einstein` (from
   `tests/`) → OK.
   Deps: none
   Traps:
   - The code runs inside a template literal evaluated in the page, so a regex or backslash needs doubling (#146).
   - Headless `--disable-gpu` only.

2. **skull tie:** `tests/character_fit.mjs:612-624` (the bounce sampling).
   - **The bounce loop:** replace the `while(performance.now()-start<1400){ await …requestAnimationFrame… }` loop with
     a synchronous one:
     `let ts=lastTs; for(let k=0;k<88;k++){ ts+=16; nextBlink=nextFidAt=saccadeAt=idleSwapAt=1e15; frame(ts); if(prevMood==='happy') bounce.push(tieFit()); }`.
   - **The rest frame:** run `rest=tieFit()` after one settle of 30 such frames, so it doesn't depend on timing either.

   **Proofs:**
   - **Deterministic:** 10 runs of `CharacterFit.test_skull` print the same minimum gap in
     each of the three cases. Record the three gaps.
   - **Real fault:** moving the tie 4 units up in the case's setup fails it.
   - **Stop rule:** if the deterministic gap is under 1 in any case, commit nothing for this step. Report the gaps to
     the owner, and wait.

   Verify by `nix develop .#ci -c python3 -B -m unittest test_character_fit.CharacterFit.test_skull` → OK.
   Deps: none
   Traps: same as step 1.

3. **Pixel evidence:** `tests/character_fit.mjs:88-94` and `.github/workflows/ci.yml:53`.
   - **The dump:** in the comparison loop, when `r[0] > 0` and `process.env.NIXI_FIT_ARTIFACTS` is set, write three
     files to that folder, created with `recursive: true`:
     - `<pixelId>-<state>-mine.png`;
     - `<pixelId>-<state>-base.png`;
     - `<pixelId>-<state>-diff.png`, a mask of the pixels over the threshold, made in the `cmp` tab with an
       `OffscreenCanvas` → `convertToBlob` → base64.
   - **The CI job:** in `fit-slow`, set `env: NIXI_FIT_ARTIFACTS: ${{ runner.temp }}/fit-artifacts` on the test step.
     Then add:

     ```yaml
     - if: failure()
       uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
       with: { name: fit-artifacts, path: "${{ runner.temp }}/fit-artifacts", retention-days: 7, if-no-files-found: ignore }
     ```

   **Proof:** run the pixel mode once with a temporary forced difference on "mine" only (`SIT.music=true;` in the
   idle state). All three files appear for `snowflake-idle`, and the diff mask isn't empty. Revert.

   Verify by the proof, plus `test_character_fit.CharacterFit.test_snowflake_pixels_match_origin_main` → OK.
   Deps: none
   Traps:
   - `$NIXI_FIT_ARTIFACTS` is read by the Node process. The Python test passes `os.environ` through (`node()` uses
     the inherited environment), so check that it arrives.
   - The #176 rule: no server under the real HOME. The test already uses `nixi_env`.

4. **The whole suite:** run `test_character_fit.py` 10 times in a row locally, then the PR's `fit-slow` job once.
   - Loop: `for i in $(seq 10); do nix develop .#ci -c python3 -B .github/ci/run_tests.py --deadline 1800 test_character_fit.py || break; done`.
   - Record the count passed.
   - **If the pixel comparison fails during the loop:** record the files it wrote. That's the evidence the next spec
     needs, not a failure of this plan.

   Deps: 1, 2, 3
   Traps: the runs take about 20 minutes each, so run the loop in the background.

## Post-merge

1. Keep #179 open. When `fit-slow` next fails on the pixel comparison, download `fit-artifacts`, and write the pixel
   fix's spec from the screenshots.

## Tests

- **Per check:** `CharacterFit.test_einstein`, `CharacterFit.test_skull` and
  `CharacterFit.test_snowflake_pixels_match_origin_main` → OK.
- **The suite:** `test_character_fit.py`, 10 passes in a row.
- **CI:** `fit-slow` passes in the PR.

## Rollback

Revert the commits. The real-time sampling returns, and nothing is uploaded on failure.

## Deviations

None yet.

## Evidence

None yet.

## Review triage

- codex-plan r1: 5 findings
- codex-plan r1 F1 [blocker] the gaze hook overwrites the random dart before the eye springs (index.html:3028-3029), so a dart can't cause the einstein gaze-down failure; the spec's cause is wrong => deferred: back to the spec, owner decision
- codex-plan r1 F2 [blocker] each manual frame(ts) schedules another requestAnimationFrame(frame), so the loop leaves hundreds of live callbacks and a clock ahead of the native one => deferred: back to the spec, owner decision
- codex-plan r1 F3 [blocker] the starting state and clock still vary: lastTs inherits the live phase, talkGaze draws random values, poke() expiry uses performance.now() against the synthetic clock, and one happy sample passes => deferred: back to the spec, owner decision
- codex-plan r1 F4 the pixel dump should follow the comparison's pass/fail (size mismatch, music opacity, allowed snowflake differences) => deferred: back to the spec, owner decision
- codex-plan r1 F5 the proofs lose their evidence: passing runs don't print the gaps, the local loop lacks NIXI_FIT_ARTIFACTS, and || break hides a failed run => deferred: back to the spec, owner decision
