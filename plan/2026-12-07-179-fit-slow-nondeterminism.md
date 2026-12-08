---
status: draft
issue: 179
spec: spec/2026-12-07-179-fit-slow-nondeterminism.md
tiers:
  1: "light — a returned value and one helper in one test file, with the existing suite as check"
  2: "standard — failure-only evidence for three checks, new page-side sampling data; forced-failure checks"
  3: "light — one env line and one upload step in one workflow file; checked by the PR's run"
  4: "light — runs and records, no code"
reviewers:
  - codex (plan)  # agent-team on, and step 2 is standard
  - codex (diff)  # a provider other than the implementer (Claude, the manager)
files:
  - plan/2026-12-07-179-fit-slow-nondeterminism.md
  - tests/character_fit.mjs
  - .github/workflows/ci.yml
dependencies:
  - .github/workflows/ci.yml  # adds actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 (v7.0.2)
---

# Plan: Make every flaky character fit failure leave its evidence

The manager does every step; there are no hand-offs.

## Approved decisions

- **No fixes.** This task changes no check's threshold, timing or pass condition.
- **A failing check leaves evidence:** the pixel comparison, the einstein eyes and the skull tie write what they saw
  to `$NIXI_FIT_ARTIFACTS`.
  - **The trigger** is the check's own pass/fail result.
  - **Unset variable:** nothing is written.
  - **Errors:** writing the evidence never throws. An error is logged as `evidence not written: …`, and the check's
    result stands.
- **What each check saves:**
  - **pixels:** both PNGs, a diff mask PNG and a JSON line with the counts, both image sizes and the music opacities.
    If the sizes differ, both PNGs and no mask.
  - **einstein:** a JSON file with every sample's eye boxes, `lastTs`, `performance.now()`, `prevMood`,
    `transientUntil`, the `G.gx` and `G.gy` springs (`x`, `v`), the lid and blink state, and the gaze hook's value.
    Plus one screenshot.
  - **skull:** a JSON file with every sample's gap and visibility, `lastTs`, `prevMood`, the `G.tilt`, `G.gx` and
    `G.gy` springs, and the count of happy samples. Plus one screenshot.
- **CI:** `fit-slow` sets the variable to `${{ runner.temp }}/fit-artifacts`, and uploads that folder on failure with
  `actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9` (v7.0.2), kept 7 days.

## Steps

1. **The helper:** `tests/character_fit.mjs:40`.
   - **`check` returns `ok`.** Today it returns nothing, and no caller uses its return value.
   - **Add `evidence(name, files)`.** `files` maps a file name to a `Buffer` or a string.
     - It does nothing when `process.env.NIXI_FIT_ARTIFACTS` is unset.
     - Otherwise it runs `mkdirSync(dir, {recursive: true})` and writes each file as
       `<name, made file-safe>-<file>`.
     - It's wrapped in `try/catch`, and logs `evidence not written: <message>` on error.
   - **Add `shot(tab)`:** returns a `Buffer` of `Page.captureScreenshot` PNG data, or `null` on error.

   Verify by `nix develop .#ci -c python3 -B -m unittest test_character_fit.CharacterFit.test_robot` (from `tests/`)
   → OK. Nothing else changes, so a passing case proves the helper is inert.
   Deps: none
   Traps: none.

2. **The evidence:** `tests/character_fit.mjs`, at three checks.
   - **pixels** (`:88-94`): keep the comparison eval as it is. When `check(...)` returns false, run one more eval in
     the `cmp` tab.
     - **Same size:** it rebuilds both bitmaps and paints a mask, red where the channel difference passes the state's
       threshold and transparent elsewhere. It returns `convertToBlob()` as base64.
     - **Different sizes:** it returns null.
     - Then call `evidence(`${pixelId}-${name}`, {...})` with `mine.png`, `base.png`, `diff.png` (if any) and
       `counts.json`, which holds `{off, total, worst, mineSize, baseSize, opacity}`.
   - **einstein** (`:231-244`): inside the page eval, push a sample record per sample (`i` of 10) with the fields
     above into `out`'s row as a sixth element.
     - At `:244`, when the check fails, call `evidence(`${ID}-eyes-${n}`, {"samples.json": …, "page.png": await shot(tab)})`.
     - The extra element is only read on failure, so the destructuring keeps its five names plus `samples`.
   - **skull** (`:615-628`): inside the eval, make `rest` and each `bounce` sample a record with the fields above
     (`tieFit()`'s `[visible, gap]` plus the state). Compute `gap` and `visible` from those records, exactly as now.
     - Return `samples` and `happy` (the count) in `result`.
     - When either check at `:627-628` fails, call `evidence(`skull-${label}`, {"samples.json": …, "page.png": await shot(tab)})`.
     - The printed `JSON.stringify(result)` at `:627` would grow with the samples, so print it without them.

   **Proofs** (temporary changes, never committed). Run each with
   `NIXI_FIT_ARTIFACTS=$S/ev179/<case>` set, where `$S` is the session scratchpad:

   | Case | Forced failure |
   |---|---|
   | pixels | `SIT.music=true;` added to the idle state for "mine" only |
   | einstein | `[0,30]` for "gaze down" |
   | skull | the tie moved 4 units up in the case's setup |

   For each case:
   - the named check fails with its usual message;
   - the files appear, `samples.json` parses, and the PNGs decode;
   - for pixels, the mask has at least one red pixel, and the snowflake idle state is captured.

   Then, with the forced changes removed and the variable set, `test_einstein`, `test_skull` and
   `test_snowflake_pixels_match_origin_main` pass, and the folders stay empty.

   Verify by those three unittest methods → OK, plus the proofs recorded under `## Evidence`.
   Deps: 1
   Traps:
   - The page code sits in a template literal, so a backslash inside it needs doubling (#146).
   - Headless `--disable-gpu` only.
   - The evidence runs only after `check` has already recorded the failure, so it can't change a result.

3. **CI:** `.github/workflows/ci.yml:53`.
   - **The variable:** on the `fit-slow` test step, add `env: { NIXI_FIT_ARTIFACTS: "${{ runner.temp }}/fit-artifacts" }`.
   - **The upload:** after that step, add:

     ```yaml
     - if: failure()
       uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
       with: { name: fit-artifacts, path: "${{ runner.temp }}/fit-artifacts", retention-days: 7, if-no-files-found: ignore }
     ```

   Verify by the PR's `fit-slow` run. On a pass, no upload step runs. On a fail, the run's page lists `fit-artifacts`.
   Deps: none
   Traps:
   - The other actions in the file are pinned by SHA with a version comment; follow that.
   - The Python runner passes `os.environ` to Node.

4. **The whole suite:** run `nix develop .#ci -c python3 -B .github/ci/run_tests.py --deadline 1800 test_character_fit.py`
   once locally, with `NIXI_FIT_ARTIFACTS` set to a new scratch folder.
   - **Pass:** the folder stays empty.
   - **Known flake:** if a flaky check fails, its evidence is there. Record it; that's the purpose of the change.

   Then the PR's `fit-slow` job.
   Deps: 1, 2, 3
   Traps: about 20 minutes, so run it in the background.

## Post-merge

1. Keep #179 open. When `fit-slow` next fails on one of the three checks, download `fit-artifacts` from the run, and
   write that check's fix as a follow-up spec under #179.

## Tests

- **Helper:** `CharacterFit.test_robot` → OK.
- **Per check:** `test_einstein`, `test_skull` and `test_snowflake_pixels_match_origin_main` → OK, with the variable
  set and the folder empty.
- **Proofs:** the three forced-failure proofs above.
- **Suite:** `test_character_fit.py` passes once locally, then the PR's `fit-slow` (or fails on a known flake and
  leaves its evidence).

## Rollback

Revert the commits. The checks are unchanged, so nothing else needs undoing.

## Deviations

None yet.

## Evidence

None yet.

## Review triage

- codex-plan r1: 5 findings
- codex-plan r1 F1 [blocker] the gaze hook overwrites the random dart before the eye springs (index.html:3028-3029), so a dart can't cause the einstein gaze-down failure; the spec's cause was wrong => fixed (spec f82e7e4: evidence first, the dart cause recorded as refuted)
- codex-plan r1 F2 [blocker] each manual frame(ts) schedules another requestAnimationFrame(frame), so the loop leaves hundreds of live callbacks and a clock ahead of the native one => fixed (spec f82e7e4: no hand-stepped frames in this task)
- codex-plan r1 F3 [blocker] the starting state and clock still vary: lastTs inherits the live phase, talkGaze draws random values, poke() expiry uses performance.now() against the synthetic clock, and one happy sample passes => fixed (spec f82e7e4: no fixed clock in this task; the skull evidence records the happy-sample count and the springs)
- codex-plan r1 F4 the pixel dump should follow the comparison's pass/fail (size mismatch, music opacity, allowed snowflake differences) => fixed (plan step 2: triggered by check()'s result; sizes and opacities in counts.json)
- codex-plan r1 F5 the proofs lose their evidence: passing runs don't print the gaps, the local loop lacks NIXI_FIT_ARTIFACTS, and || break hides a failed run => fixed (plan steps 2 and 4: the variable is set in every proof and run; no loop)
