---
status: approved
issue: 272
spec: spec/2026-12-30-272-screen-look-checks.md
tiers:
  1: "heavy — the gate itself: which screen may leave the machine as a picture"
  2: "heavy — the lock check shared by every screen picture"
  3: "light — one paragraph in one file, checked by test_docs_names.py"
reviewers:
  - codex (plan)   # team default for a plan draft
  - codex (diff)   # team default: a provider other than the one that writes the code
files:
  - plan/2026-12-30-272-screen-look-checks.md
  - app/server.py
  - tests/test_screen_look.py
  - tests/test_capture_privacy.py    # the test that pins the old loose reading goes
  - docs/GUIDE.md
dependencies: []
---

# Plan: Nixi mode's screen look is as strict as screenshots (#272)

No coders: the manager does all three steps in one session, in order. Line numbers are commit aa14549.

## Approved decisions

`capture()` (direct mode, 2214) got two checks in #265 that `capture_screen()` (Nixi mode, 2483) lacks.

1. **One session first.** `capture_screen()` calls the existing `_one_session()` (2235) before it reads the active
   window or opens the area picker. It confirms that `hyprctl` (the windows), `Desk` (the lock) and `grim` (the
   picture) are about one live Hyprland. A no, or a failed lookup, is refused with "screen capture unavailable".
2. **One strict lock reading.** `_screen_check()` (2453) loses its `strict` switch and always reads strictly, before
   and after the picture: an empty monitor list, or a monitor without a readable `solitaryBlockedBy`, is refused with "I
   can't tell if the screen is locked".
3. **Hyprland versions that never report the lock state** refuse every look (owner, 2026-12-30). The guide says so.
4. **Not changed:** `Desk.locked()` and its callers, `privacy_block()` running first, the consent card, the camera, the
   rectangle, the other checks, the temporary file, and what `capture()` does.

**Why one check at the start is enough.** The area picker can stay open for two minutes. `hyprctl` and `grim` use
settings that do not change while Nixi runs, so both keep pointing at the session that was confirmed. If that session
ends, `hyprctl` fails and the look is refused. With decision 2 the lock is read through `hyprctl` too. `Desk` can move to
another session in the meantime, but its answer can then only add a refusal, never remove one.

Rejected: keeping the switch and passing `strict=True`; making `Desk.locked()` strict; merging the two capture functions.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 A screen look is refused, and no picture is taken, when Nixi cannot confirm that the window list, the lock check and the picture are about the same Hyprland session | `tests/test_screen_look.py` `test_one_session` | pre-merge |
| O2 A screen look is refused when Hyprland's answer does not say whether the screen is locked | `tests/test_screen_look.py` `test_lock_unknown` and `test_lock_unknown_late`; `tests/test_capture_privacy.py` `test_lock_is_read_from_the_monitors` | pre-merge |
| O3 On an ordinary single Hyprland session with nothing private on screen, the screen look works as it does today | the existing success cases of `tests/test_screen_look.py`; then "look at this window" on p620 after the deploy | post-merge |

## Steps

1. `app/server.py:2483-2487` and `tests/test_screen_look.py`: the session check. Tests first.
   - Fixture, in `ScreenLook.setUp`: the environment gets `HYPRLAND_INSTANCE_SIGNATURE="sigA"` and
     `WAYLAND_DISPLAY="wayland-9"`; `Desk.dir` is `None` and `Desk.instance` returns `Path("/run/fake/hypr/sigA")`. The
     fake `command` answers `instances` from `self.instances`, by default
     `[{"instance": "sigA", "wl_socket": "wayland-9"}]`. It also records each command in `self.ran`: the
     program, or for `hyprctl` its subcommand. `look()` gets an optional `text`: the exact error it expects.
   - `test_one_session`, for `window` and `region`, with each of: `Desk.instance` returning `sigB`; `Desk.dir` set to
     `sigB`; an empty signature; `WAYLAND_DISPLAY="wayland-1"`; `instances` listing only `sigB`; `instances` failing with
     a non-zero exit. Each goes through `self.look(area)`, which already asserts no grab, no file and no bridge prompt. It
     also asserts that `slurp`, `grim` and `activewindow` are not in `self.ran`, and that the error text is "screen capture
     unavailable".
   - `test_session_ends_while_picking`: `hyprctl` starts to fail while `slurp` runs. The look is refused and `grim` never
     runs. This passes before the change too; it guards the reasoning in "Why one check at the start is enough".
   - Red run: `test_one_session` fails, because the look succeeds.
   - Code: as the first statement inside the outer `try` of `capture_screen()`:
     `if not _one_session(): raise ScreenRefused("screen capture unavailable")`. A failed lookup raises one of
     `CANT_LOOK`, which the function's last lines already turn into the same words.

   → verify by
   `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_screen_look.py test_capture_privacy.py test_camera.py test_consent.py`.
   Deps: none
   Traps: do not patch `XDG_RUNTIME_DIR` in this fixture: `_cams_dir()` puts the picture there. A bare
   `WAYLAND_DISPLAY` does not need it. Tests never reach the live desktop: the fake must raise on a command it does not
   know. Never import the server under the real HOME; use the CI runner.
   Skills: none

2. `app/server.py:2267`, `2272` and `2453-2466`, with both test files: one strict lock reading. Tests first.
   - Fixture: the monitor in `tests/test_screen_look.py` comes from `self.monitors` and carries
     `"solitaryBlockedBy": []`.
   - `test_lock_unknown`: an empty list, a monitor without the field, and one where the field is a string are refused
     with exactly "I can't tell if the screen is locked", no grab. `["LOCK"]` is refused with "the screen is locked".
     `null` succeeds (last: the prompt log is shared). The base class pins `Desk.locked` to `False`, so these prove the
     strict reader. On a real desktop `privacy_block()` runs first and may give its own words for the same refusal.
   - `test_lock_unknown_late`: the field disappears in `self.after`; refused after one grab, with no file left.
   - `tests/test_capture_privacy.py`: remove `test_nixi_mode_is_not_strict` and the `strict` parameter of `Check.check`.
   - Red run, recorded per case: the missing field and the late case fail because the picture is taken. The empty list
     fails only on the words: today it is already refused, as "screen capture unavailable".
   - Code: remove the `strict` parameter, its docstring sentence and the `if strict:` line, and dedent its body. Drop
     `strict=True` from both calls in `_hypr_shot()`.

   → verify by the command of step 1, and `grep -nE '_screen_check\(.*strict' app/server.py tests/*.py` prints nothing.
   Deps: 1
   Traps: `_shrink(..., strict=...)` and `speak_sentence(..., strict=...)` are other switches: leave them. The lock check
   stays before `privacy.visible()`, which raises `ValueError` on an empty monitor list. `privacy_block()` stays first.
   Skills: none

3. `docs/GUIDE.md:184`: after "or if he cannot determine the area", say that he also refuses when he can't tell whether the
   screen is locked, which is always so on a Hyprland too old to report it; and that after Hyprland restarts, or with two
   Hyprland sessions running, you restart Nixi from the session you are using.
   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_docs_names.py`, and by
   reading the paragraph back: `grep -c 'too old to report' docs/GUIDE.md` prints 1.
   Deps: 1, 2
   Traps: promise no more than the check does.
   Skills: none

## Post-merge

1. After the next deploy on p620, restart Nixi with the live Hypr signature. In Nixi mode say "look at this window": he
   describes it. Record the result on #272, then close it.

## Tests

- `nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py --exclude test_accessories_fit.py --exclude test_new_character_fit.py`:
  all pass. The three slow character files are not needed locally: the page does not change. CI runs them.

## Rollback

Revert the commits. No setting, stored data or file format changes.

The repository is public: push the branch only when all steps are done and green. Work in the worktree, not in the main
checkout. Run `graphify update .` after the code steps. The PR says `Refs #272`, because O3 is proven after the deploy.

## Deviations

None yet.

## Evidence

- 1 red: `run_tests.py test_screen_look.py` before the fix → FAILED (failures=12): all 6 `test_one_session` cases, for window and region
- 1: `run_tests.py test_screen_look.py test_capture_privacy.py test_camera.py test_consent.py` → 4/4 files passed
- 2 red: `run_tests.py test_screen_look.py` before the fix → FAILED (failures=6): no field, text, locked and the late case took the picture; the empty list was refused in other words ("screen capture unavailable"); "nothing blocks" failed only on prompts the earlier cases had left
- 2: `run_tests.py test_screen_look.py test_capture_privacy.py test_camera.py test_consent.py` → 4/4 files passed
- 2: `grep -nE '_screen_check\(.*strict' app/server.py tests/*.py` → no match
- 3: `run_tests.py test_docs_names.py` → 1/1 files passed
- 3: `grep -c 'too old to report' docs/GUIDE.md` → 1
- O1: `run_tests.py test_screen_look.py` (`test_one_session`) → 1/1 files passed
- O2: `run_tests.py test_screen_look.py test_capture_privacy.py` (`test_lock_unknown`, `test_lock_unknown_late`, `test_lock_is_read_from_the_monitors`) → 2/2 files passed
- 2 red: `run_tests.py test_screen_look.py` with app/server.py of aa14549 and the final tests → FAILED (failures=17): every session and lock case, each on its own; only "nothing blocks" passes, as it should
- 2: the full suite without the three slow character files, in 8 parts → 154/159 files passed; in the other 5 Chromium did not start in time, and `run_tests.py` on those 5 → 5/5 files passed

## Review triage

Codex, plan review, 2026-12-30 (model not reported): NOT READY, 5 findings.

- codex-plan r1: 5 findings
- codex-plan r1 F1 [blocker] the session is checked only before the area picker, so a change while it is open goes unnoticed => rejected: `hyprctl` and `grim` keep the confirmed session, and the strict lock is read from it, so `Desk` moving can only add a refusal; reasoning and a test added
- codex-plan r1 F2 a lock field holding a list without text, such as `[123]`, counts as unlocked => rejected: Hyprland sends only names in that list, and `capture()` reads it the same way; its behaviour stays as approved
- codex-plan r1 F3 the test for a string lock field proves only the strict reader's words => fixed (plan/2026-12-30-272-screen-look-checks.md)
- codex-plan r1 F4 the empty monitor list is already refused today, so its red run differs => fixed (plan/2026-12-30-272-screen-look-checks.md)
- codex-plan r1 F5 the docs test passes without the new text => fixed (plan/2026-12-30-272-screen-look-checks.md)

Codex, diff review, 2026-12-30 (model not reported): NOT READY for the test finding below; no finding in the code or the guide.

- codex-diff r1: 1 finding
- codex-diff r1 F1 one wrongly sent picture makes every later case in a loop fail, so a failure does not name its cause => fixed (81098f2)
