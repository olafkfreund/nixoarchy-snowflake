---
status: approved
issue: 179
spec: spec/2026-12-07-179-fit-slow-nondeterminism.md
tiers:
  1: "light — a returned value and one helper in one test file, with the existing suite as check"
  2: "standard — failure-only evidence for three checks, new page-side sampling data; forced-failure checks"
  3: "light — one env line and one upload step in one workflow file; checked by a forced PR run"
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
   - **Add `EV = process.env.NIXI_FIT_ARTIFACTS || ""`.**
   - **Add `async evidence(name, build)`.** `build` is a function, called only here.
     - **Unset variable:** return at once, before `build` runs, so nothing is prepared at all.
     - **Errors:** `await build()` runs inside `try/catch`. It returns a map of a file name to a `Buffer`, a string or
       `null`. `null` entries are skipped.
     - **Writing:** `mkdirSync(EV, {recursive: true})`, then each file is written in its own `try/catch`. One failed
       capture keeps the rest.
     - **Logging:** every error prints `evidence not written: <name>/<file>: <message>`. Nothing is rethrown.
   - **Add `shot(tab)`:** returns a `Buffer` of `Page.captureScreenshot` PNG data, and lets errors throw. It's only
     ever called inside a `build`.

   Verify by `nix develop .#ci -c python3 -B -m unittest test_character_fit.CharacterFit.test_robot` (from `tests/`)
   → OK. The error proofs come in step 2.
   Deps: none
   Traps: none.

2. **The evidence:** `tests/character_fit.mjs`, at three checks. The inputs to every check stay exactly as they are:
   the eye boxes, the happy-frame filter, the gap and visibility values, and the pixel predicate.
   - **pixels** (`:88-94`):
     - **Sizes:** the comparison eval also returns both decoded sizes, `[off,total,worst,[aw,ah],[bw,bh]]`. A size
       mismatch returns `[-1,0,0,[aw,ah],[bw,bh]]`. The predicate still reads only `r[0..2]`.
     - **On failure:** `if(!check(...)) await evidence(`${pixelId}-${name}`, async () => …)`.
     - **What the build returns:** `mine.png`, `base.png`, `counts.json` (`{off,total,worst,mineSize,baseSize,opacity}`)
       and, only when the sizes match, `diff.png`.
     - **The mask:** made by a second eval in the `cmp` tab, red where the channel difference passes the state's
       threshold and transparent elsewhere. Its red-pixel count goes into `counts.json` as `maskOff`.
   - **einstein eyes** (`:231-244`): the page eval gets `const __ev=${JSON.stringify(!!EV)}`.
     - **Only when `__ev` is true,** after each sample's existing reads, push a record. Each field is read through
       `safe(f)`, which returns the value or the error text and never throws.
     - **The record:** the sample index, `L` and `R` eye boxes (`bodyBox(E.pL)`, `bodyBox(E.pR)`), `lastTs`,
       `performance.now()`, `prevMood`, `transientUntil`, `G.gx` and `G.gy` (`x`, `v`), `gazeHook?.(0,0,'idle',0)`, a
       read-only copy of `talk` (`JSON.parse(JSON.stringify(talk))`, which never calls `talkGaze()`), and the lid and
       blink variables the renderer reads (`openAt`, `nextBlink`, and the `S.L`/`S.R` lid springs' `x`).
     - **Separate from the verdict:** records go in a separate `ev` map keyed by state, returned as `r[2]`. `r[0]` and
       `r[1]` keep their shape.
     - **At `:244`:** a failing state writes `samples.json` from `r[2][n]`.
     - **The screenshot:** one per character, after the loop, as `page-end.png`, and only if any state failed. It's
       named for the end of the run, because by then every state has run.
   - **skull tie** (`:615-628`):
     - **Only when `__ev` is true,** the eval also returns `samples`: one `safe()` record per `rest`/`bounce` reading,
       with the same fields as einstein plus `G.tilt` and the reading's `[visible, gap]` (copied, not recomputed).
       It also returns `happy`, the count of happy readings.
     - **Unchanged:** `gap` and `visible` are computed exactly as now.
     - **Both checks run:** `const a=check(...), b=check(...); if(!(a&&b)) await evidence(`skull-${label}`, …)`, so a
       first failure can't skip the second.
     - **On failure:** `samples.json` and `page.png`, taken at that case's end, when the case's state is still live.
     - **The printed result** at `:627` leaves out `samples`.

   **Proofs** (temporary changes, never committed). `$S` is the session scratchpad, and each run uses its own
   `NIXI_FIT_ARTIFACTS=$S/ev179/<case>`:

   | Case | Forced on "mine" or in the case | Expected |
   |---|---|---|
   | pixel difference | idle: `SIT.music=true; sitOn.music=true;` | fails; 4 files; `maskOff === off` |
   | allowed snowflake difference | idle: one 2×2 rect, under the 0.05% limit | passes; no files |
   | pixel size mismatch | "mine" viewport 341 wide | fails; `mine.png`, `base.png`, `counts.json` with both sizes; no mask |
   | music opacity only | music: `SIT_P.hf.setAttribute('opacity','0.5')` after settling | fails; `counts.json` opacity `0.5/1` |
   | einstein | "gaze down" hook `[0,30]` | fails; `samples.json` has 10 records, each with both eye boxes and every field |
   | skull gap | tie moved 4 units up | gap check fails; `happy` equals the happy records in `samples` |
   | skull visibility | one tie part hidden | visibility check fails; the gap check still prints |
   | evidence error | the mask eval throws | the original FAIL prints, `evidence not written` prints, later checks still print, and the summary lists the failure |
   | variable unset | the einstein forcing, no variable | the same FAIL message; nothing written |

   Then, with the forced changes removed and the variable set, `test_einstein`, `test_skull` and
   `test_snowflake_pixels_match_origin_main` pass, and the folders stay empty.

   Verify by those three unittest methods → OK, plus the proof table recorded under `## Evidence`.
   Deps: 1
   Traps:
   - The page code sits in a template literal, so a backslash inside it needs doubling (#146).
   - Headless `--disable-gpu` only.
   - Every diagnostic read goes through `safe()`, and the evidence writing through `evidence()`. Neither can throw
     into a check.

3. **CI:** `.github/workflows/ci.yml:53`.
   - **The variable:** on the `fit-slow` test step, add `env: { NIXI_FIT_ARTIFACTS: "${{ runner.temp }}/fit-artifacts" }`.
   - **The upload:** after that step, add:

     ```yaml
     - if: failure()
       uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
       with: { name: fit-artifacts, path: "${{ runner.temp }}/fit-artifacts", retention-days: 7, if-no-files-found: ignore }
     ```

   Verify on the PR:
   - **A targeted failure:** push a temporary commit that forces the skull gap failure. The run fails, and lists
     `fit-artifacts` with `skull-*` files. Revert it with a second commit.
   - **The final run:** the upload step is skipped on success.
   - **An unrelated failure** with an empty folder: `if-no-files-found: ignore` makes the upload a warning, not an
     error, by the action's documentation. It isn't exercised separately, and that's recorded as not run.

   Deps: 1, 2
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

- Step 3: the forced-failure run's fast `test` job also failed, in test_action_search.py's cleanup (`OSError: [Errno 39] Directory not empty` on its Chromium profile). That file is untouched by this PR; it's another occasional flake, noted on #179.
- Step 2 proofs: the skull gap forcing moved the tie's first part 8 units up, not 4, to be sure to cross the limit; the gaps came out at -3.05 to -3.28.
- Step 2 proofs: `SIT.music=true; sitOn.music=true;` alone didn't draw the headphones in the idle state, so the pixel-difference proof also sets `info.look_music=true; info.look_beat=false;` like the music state does. Its first run passed and the evidence-error proof didn't reach the build, so both were run again with the stronger forcing.
- Step 2 proofs: the opacity-only proof set 0.5 on both pages, not 0.5/1, so the pixels stay identical and only the opacity condition fails; it can't show which page gave which value.
- Step 2: the skull's printed result now carries `happy` (the happy-reading count) as well; `samples` stays out of it.

## Evidence

- 1: 5896c48 (tests/character_fit.mjs)
- 1: `python3 -B -m unittest test_character_fit.CharacterFit.test_robot` → OK
- 2: 7b85964 (tests/character_fit.mjs)
- 2: `NIXI_FIT_ARTIFACTS=<new dir> python3 -B -m unittest CharacterFit.test_einstein CharacterFit.test_skull CharacterFit.test_snowflake_pixels_match_origin_main` → Ran 3 tests, OK; the folder was never created
- 2: proof pixel difference (idle music on "mine") → FAIL idle 5946 of 156400 px; mine.png, base.png, diff.png, counts.json; maskOff 5946 = off 5946
- 2: proof allowed difference (2×2 rect on "mine") → OK, no files
- 2: proof size mismatch (viewport 341) → FAIL every state "-1 of 0"; mine.png, base.png, counts.json with mineSize [341,460] and baseSize [340,460]; no diff.png
- 2: proof opacity only (0.5 on both) → FAIL music "0 of 156400 px, opacity 0.5/0.5"; counts.json opacity [0.5,0.5]
- 2: proof evidence error (build throws, with the pixel difference) → FAIL idle printed, then `evidence not written: snowflake-idle: forced build error`, then happy, surprised, bar, music and tile print ok; summary "1 failed: snowflake pixels match origin/main: idle"; no files
- 2: proof einstein (gaze down [0,30]) → FAIL gaze down; samples.json with 10 records, every field, no read errors; page-end.png
- 2: proof skull gap (tie part 8 up) → FAIL the gap at all three labels (-3.05 to -3.28); samples.json happy 85 = 85 happy records (0 = 0 with reduced motion); page.png
- 2: proof skull visibility (one tie part hidden) → FAIL in-frame at all three labels, and the gap check still prints ok at all three (1.8, 2.19, 1.69)
- 2: proof variable unset (einstein forcing) → the same FAIL message; nothing written
- 2: every evidence PNG decodes (22 files)
- 2: e0e0b54 (tests/character_fit.mjs: per-file captures, einstein-only eye sampling)
- 2: proof mask error (pixel difference, mask throws) → FAIL idle 5946 px; `evidence not written: snowflake-idle/diff.png: forced mask error`; mine.png, base.png and counts.json kept, counts.json maskError "forced mask error"
- 2: proof screenshot error (skull gap, shot throws) → FAIL the gap at all three labels; `evidence not written: skull-<label>/page.png: forced shot error` three times; all three samples.json kept
- 3: 62dccf4 (.github/workflows/ci.yml)
- 3: `actionlint .github/workflows/ci.yml` → no findings
- 3: d44a0fe (temporary forced skull gap failure, reverted by e19071d) → run 48029208947 fit-slow failed as forced; artifact fit-artifacts (267933 bytes) with skull-<label>-samples.json and skull-<label>-page.png for all three labels
- 4: `NIXI_FIT_ARTIFACTS=<new dir> nix develop .#ci -c python3 -B .github/ci/run_tests.py --deadline 1800 test_character_fit.py` (at 985f804) → 1/1 files passed; the folder was never created

## Review triage

- codex-plan r1: 5 findings
- codex-plan r1 F1 [blocker] the gaze hook overwrites the random dart before the eye springs (index.html:3028-3029), so a dart can't cause the einstein gaze-down failure; the spec's cause was wrong => fixed (spec f82e7e4: evidence first, the dart cause recorded as refuted)
- codex-plan r1 F2 [blocker] each manual frame(ts) schedules another requestAnimationFrame(frame), so the loop leaves hundreds of live callbacks and a clock ahead of the native one => fixed (spec f82e7e4: no hand-stepped frames in this task)
- codex-plan r1 F3 [blocker] the starting state and clock still vary: lastTs inherits the live phase, talkGaze draws random values, poke() expiry uses performance.now() against the synthetic clock, and one happy sample passes => fixed (spec f82e7e4: no fixed clock in this task; the skull evidence records the happy-sample count and the springs)
- codex-plan r1 F4 the pixel dump should follow the comparison's pass/fail (size mismatch, music opacity, allowed snowflake differences) => fixed (plan step 2: triggered by check()'s result; sizes and opacities in counts.json)
- codex-plan r1 F5 the proofs lose their evidence: passing runs don't print the gaps, the local loop lacks NIXI_FIT_ARTIFACTS, and || break hides a failed run => fixed (plan steps 2 and 4: the variable is set in every proof and run; no loop)
- codex-plan r2: 6 findings
- codex-plan r2 F1 [blocker] an evidence error could still abort the test: arguments are built before the helper's try, and shot() returns null outside its contract => fixed (plan step 1: evidence() takes a build function, returns before it when unset, catches build and each write; step 2 proof "evidence error")
- codex-plan r2 F2 [blocker] sampling sat in the same eval as the verdicts and could suppress them; the skull's two checks could short-circuit => fixed (plan step 2: sampling only when the variable is set, every read through safe(), records in a separate map; both skull checks run before combining)
- codex-plan r2 F3 [blocker] the pixel path lost both image sizes => fixed (plan step 2: the comparison returns both sizes on both paths; proof "pixel size mismatch")
- codex-plan r2 F4 einstein evidence lacked talkGaze use, and the screenshot showed the end of the run under a state's name => fixed (plan step 2: a read-only copy of talk, never calling talkGaze(); the screenshot named page-end.png)
- codex-plan r2 F5 the proofs didn't tell several outcomes apart, and SIT.music alone doesn't force music => fixed (plan step 2: nine-row proof table with controlled inputs; music forced with sitOn.music too)
- codex-plan r2 F6 the CI check only exercised the success path => fixed (plan step 3: a temporary forced-failure commit on the PR proves the upload; the empty-folder path is recorded as not run, per the action's ignore setting)
- codex-diff r1: 3 findings
- codex-diff r1 F1 [blocker] one failed capture (a screenshot or the mask) discarded the evidence already built, because the whole build threw => fixed (e0e0b54: each lazy file fails on its own; proofs "mask error" and "screenshot error")
- codex-diff r1 F2 the CI upload and the full-suite run weren't verified yet => fixed (plan steps 3 and 4: run after the review, recorded under Evidence)
- codex-diff r1 F3 the eye sampling ran for every character, while the plan names einstein => fixed (e0e0b54: sampling only when the variable is set and the character is einstein)
