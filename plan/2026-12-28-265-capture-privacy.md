---
status: draft
issue: 265
spec: spec/2026-12-28-265-capture-privacy.md
tiers:
  1: "heavy — privacy check shared by two capture paths; a mistake weakens Nixi mode's look"
  2: "heavy — the gate itself: what may leave the machine as a picture"
  3: "standard — phone share wording and cleanup, local logic with regression tests"
  4: "light — one line in the page, checked by grep and the existing page test"
  5: "light — documentation, three paragraphs in one file, checked by test_docs_names.py"
reviewers:
  - codex (plan)   # team default for a plan draft
  - agy (diff)     # the owner asked for agy on the finished diff
files:
  - plan/2026-12-28-265-capture-privacy.md
  - app/server.py
  - app/static/index.html            # the note for other desktops
  - app/lang/en.json                 # one new line: phone.refused
  - app/lang/nb.json
  - app/lang/pl.json
  - tests/test_capture_privacy.py    # new
  - tests/test_consent.py            # the fake capture takes `by`; "no Hyprland" pinned; two route tests
  - tests/test_inbox.py              # "no Hyprland" pinned in one test
  - tests/test_whatsapp.py           # "no Hyprland" pinned in one test
  - tests/test_phone.py              # the original is deleted now; two new tests
  - docs/GUIDE.md
dependencies: []
---

# Plan: private windows stay out of direct-mode screenshots (#265)

No coders: the manager does all five steps in one session, in order.

Line numbers are `app/server.py` at commit 23785c5 unless another file is named. They move after step 1;
find the code by name then.

## Approved decisions

Today `capture()` (2214), behind `/api/capture` and "send a screenshot to my phone", checks only for mail and
phone messages. `capture_screen()` (2384), Nixi mode's look, also checks for private windows. This plan gives
`capture()` the same check.

1. **One shared check.** `capture_screen()`'s inner `query` and `check` (2386-2408) become one module-level
   function, `_screen_check(rect, by="claude")`. `app/privacy.py` is not changed.
2. **Rules by asker.**

   | Check | Claude asked | You asked |
   |---|---|---|
   | Screen locked, or lock state unknown | refuse | refuse |
   | Meeting, call, calendar unreadable | refuse | allowed |
   | Phone messages on Nixi's card | refuse | refuse |
   | Mail on Nixi's card | refuse | refuse |
   | A private window inside the area | refuse | refuse |
   | An unknown notification or overlay over the area | refuse | not checked |

3. **Gate inside `capture(kind, by="user")`**, for `window`, `screen` and `region`. Clipboard is untouched.
4. **Who is asking.** `/api/capture`: Claude when the tool token was used or the body says `by: "claude"`;
   otherwise you. `phone_share()`: you. The client can only make the rules stricter.
5. **Hyprland** means `HYPRLAND_INSTANCE_SIGNATURE` is set or `Desk.instance()` (5237) finds a live one.
6. **Area.** Window: the active window's rectangle. Window not found: a full-screen picture, checked as one.
   Region: `slurp` first, answer validated. Full screen: one rectangle larger than any layout, so everything
   visible on any monitor counts.
7. **Order.** Area, check, `grim`, check again, `_shrink()`, the existing phone check (2278-2280). A changed
   result is "screen contents changed". On Hyprland only `grim` is used.
8. **Cannot tell (Hyprland).** Any failure to read the desktop refuses with "screen capture unavailable" and
   `grim` is not run. A stale signature refuses until Nixi restarts.
9. **Other desktops.** Claude: refused with "private windows can't be checked on this desktop". You: the
   picture is taken as today and the answer carries a `note` with those words.
10. **Refusal delivery.** Page and `see` already show the reason (14529-14530, 15162-15163). The phone share
    says "I didn't send it: " plus the reason's first clause.
11. **Files.** A refused picture leaves nothing: `capture()` already cleans up (2222-2225).
    `phone_share()` deletes its original from the screenshot folder after the copy (owner decision).

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 In direct mode, a window, area or full-screen picture that would show a private window is refused, whether you or Claude asked for it | `tests/test_capture_privacy.py` classes `Check` and `Gate`: private window in the window, region and full screen, for both askers; second monitor; window not found; `tests/test_consent.py` route tests for `by`; `tests/test_phone.py` refusal test | pre-merge |
| O2 A private window that appears while the picture is being taken also leads to a refusal, and no picture file is left | `Gate`: a private window, a changed window set and mail appearing during `grim` are refused and the screenshot folder is empty | pre-merge |
| O3 The refusal says what kind of window is in the way, never its title or app name | `Gate` and `tests/test_phone.py`: every refusal text holds the kind and never `SECRET_TITLE` or the class | pre-merge |
| O4 When Nixi cannot tell what is on screen under Hyprland, it refuses | `Gate`: `hyprctl` missing, failing, bad JSON, stale signature and unknown lock state are refused, and `grim` is never called | pre-merge |
| O5 With nothing private on screen, direct-mode pictures work as they do today | `Gate`: same answer fields and `grim` arguments as today; `tests/test_screen_look.py`, `tests/test_consent.py`, `tests/test_mail.py`, `tests/test_inbox.py`, `tests/test_whatsapp.py` pass | pre-merge |

## Steps

1. `app/server.py:2384-2446`: the shared check. Tests first.
   - New `tests/test_capture_privacy.py`, class `Check`, built like `tests/test_screen_look.py` (13-63): a
     subclass of `camera._CamBase` with `_run` patched by a fake that answers `hyprctl monitors`, `clients`
     and `layers`. It calls `server._screen_check(rect, by)` directly. Cases: for `by="user"`, a meeting, a
     call and an unknown overlay pass, and the returned layer set is empty; a locked screen, an unknown lock
     state, phone, mail and a private window refuse. For `by="claude"`, each of those refuses. Each refusal is
     a `server.ScreenRefused`.
   - Red run: the file fails, because `_screen_check` does not exist.
   - Code: above `capture_screen()` add `class ScreenRefused(RuntimeError)` and
     `_screen_check(rect, by="claude")`, holding the body of `query` and `check` unchanged. Only the first two
     lines differ by asker: for `"claude"` call `privacy_block()` as today; otherwise refuse when
     `Desk.locked()` is not `False` (same two sentences as 2368 and 2370) or `phone_on_screen()`. For another
     asker, return after the address set with an empty layer set and skip the `Inbox` probe and the layer
     query. Raise `ScreenRefused` where `check` raises `RuntimeError` today. `capture_screen()` calls
     `_screen_check(rect)` in both places (2424, 2437).

   → verify by
   `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_capture_privacy.py test_screen_look.py test_privacy.py test_camera.py`.
   Deps: none
   Traps: do not edit `tests/test_screen_look.py`; it is the proof that Nixi mode's look is unchanged. Keep
   the order of the checks for Claude. `privacy.visible_layers()` raises a plain `RuntimeError`; leave it.
   Tests use `nixi_env` and fakes, never the live desktop and never the real HOME.
   Skills: none

2. `app/server.py:2214-2282` and `14520`: the gate. Tests first.
   - `tests/test_capture_privacy.py`, class `Gate`: the real `capture(kind, by=...)` with `SHOTS` patched to
     a temp folder, `HYPRLAND_INSTANCE_SIGNATURE="test"`, `shutil.which` answering for `grim`, `slurp` and
     `hyprctl`, and the fake `_run` from step 1 extended with `activewindow`, `slurp` and `grim` (which writes
     the file and runs an `after` hook). Cases: the list under O1 to O5 in "Done when"; other desktop
     (signature empty, `Desk.instance` → `None`): you get the picture with `note`, Claude is refused.
   - `tests/test_consent.py`, `CaptureGateTest`: two tests with the mocked `capture`. The tool token with
     body `by: "user"` calls it with `by="claude"`; the full token calls it with `by="user"`.
   - Fixtures: `tests/test_consent.py:698` becomes `def shot(kind, **_)`. Pin "no Hyprland" by adding
     `"HYPRLAND_INSTANCE_SIGNATURE": ""` to the environment patch and patching `Desk.instance` to return
     `None`, in `tests/test_consent.py:714`, `tests/test_inbox.py:322` and `tests/test_whatsapp.py:892`. No
     assertion changes.
   - Red run: `Gate` and the two route tests fail.
   - Code:
     - `capture(kind, by="user")` passes `by` to `_capture(kind, out, by)`.
     - In `_capture`: `hypr` is true for the three picture kinds when the signature is set or
       `Desk.instance()` answers. Not `hypr` and `by == "claude"`: raise `ScreenRefused("private windows
       can't be checked on this desktop")` before anything runs.
     - The widening at 2231 also applies when `hypr` is true, whatever tools are installed.
     - When `hypr`, replace the tool loop (2237-2276) with: require `grim` (and `slurp` for a region), else
       the existing "no screenshot tool" error. Region: run `slurp` (120 s); a non-zero exit is "cancelled"
       as today; parse the answer with the pattern at 2418. The rectangle is the parsed region, the window
       geometry, or `(-(1 << 30), -(1 << 30), 1 << 31, 1 << 31)` for the full screen. A missing or
       non-integer rectangle, or a size of zero, is `ScreenRefused("unknown screen area")`. Then
       `before = _screen_check(rect, by)`; `grim` (with `-g "x,y wxh"` except for the full screen); a failed
       `grim` keeps today's "screenshot failed: …" error; then `_screen_check(rect, by) != before` raises
       `ScreenRefused("screen contents changed")`. Wrap the two checks and `grim` in the exception list of
       2445 and raise `ScreenRefused("screen capture unavailable")`.
     - The tail (2277-2282) is shared. When not `hypr`, add `"note": "private windows can't be checked on
       this desktop"` to the answer.
     - Route (14520): `capture(kind, by="claude" if b.get("by") == "claude" else "user")`. Line 14514 has
       already forced `by` for the tool token.

   → verify by
   `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_capture_privacy.py test_consent.py test_inbox.py test_whatsapp.py test_mail.py test_capture_nixi.py test_screen_look.py`.
   Deps: 1
   Traps: the route's own mail and phone checks (14507-14510) stay; they run before the consent card. Do not
   move the check before `slurp`. The second check runs before `_shrink()`, so only the `.png` can exist when
   it refuses. `Path.unlink` cleanup stays in `capture()`. The fake `_run` must fail the test on any command
   it does not know, so a real `hyprctl` or `grim` can never be reached.
   Skills: none

3. `app/server.py:11825-11848` and `app/lang/*.json`: the phone share. Tests first.
   - `tests/test_phone.py`, class `Send`: a mocked `capture` raising `ScreenRefused("a password manager is
     visible in that area, so nothing was captured. …")` gives the line "I didn't send it: a password manager
     is visible in that area." and no `share.files` call; the same with `BRIDGED` patched on. A `note` in the
     answer is added to the spoken line. Line 598 becomes `assertFalse(shot.exists())`: the original goes
     too (owner decision).
   - Red run: the new tests and the changed line fail.
   - Code: `capture(..., by="user")` at 11829. Wrap `phone_send_file(dev, cap["path"])` (11831) in
     `try/finally` that unlinks `cap["path"]`. Add `cap.get("note")` to `line` when present. Before the
     `RuntimeError` branch (11843) catch `ScreenRefused` and return
     `lang.t("phone.refused", why=str(e).partition(", so ")[0])` with mood `sad`.
   - Lang: after `phone.failed` (en 109, nb 109, pl 170) add `phone.refused`: "I didn't send it: {why}.",
     "Jeg sendte det ikke: {why}.", "Nie wysłałem tego: {why}." The reason itself stays English, like every
     capture error today.

   → verify by
   `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_phone.py test_phone_flux_more.py test_lang.py`.
   Deps: 2
   Traps: `phone_send_file()` copies the file before it returns or raises (11793-11806), so deleting the
   original afterwards is safe. The clipboard branch has no file. Keep the three lang files' keys in step.
   Skills: none

4. `app/static/index.html:4931`: show the note. In the success message, use `j.note` when present:
   `got it — ${j.note}` in place of "got it — I can see your screen".
   → verify by `grep -c "j.note" app/static/index.html` (prints 1) and
   `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_consent_fit.py`.
   Deps: 2
   Traps: refusals need no page change; they already reach the chip (4929, 4934). Do not preview the page in
   a GPU Chrome.
   Skills: none

5. `docs/GUIDE.md`: say what is true now.
   - 178 (the Nixi mode look): add that a screenshot in a build without nixi's bridge, and `nixi-companion
     see`, get the same check; that you are still allowed during a meeting or with a notification showing
     and the agent is not; and that the check matches window class and title, so it misses things.
   - 208-209 (`nixi-companion see`): add that it is refused when a private window, mail or phone content is
     in the picture, when the screen is locked, in a meeting or call, and on desktops other than Hyprland.
   - 225-226 (your own phone): add that the screenshot gets the same private-window check, and that Nixi
     deletes his copy once it is handed to the phone.
   - One sentence: after Hyprland restarts, restart Nixi, or every picture is refused.

   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_docs_names.py`.
   Deps: 2, 3
   Traps: promise no more than the check does.
   Skills: none

## Post-merge

1. After the next deploy on p620, restart Nixi with the live Hypr signature. Open a private browser window
   and ask for a picture in a direct-mode build: it is refused and names "a private browsing window". Close
   it and ask again: the picture is taken.
2. Comment `@codex review` on the PR when it is opened.

## Tests

- `nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py --exclude test_accessories_fit.py --exclude test_new_character_fit.py`:
  all pass.
- By hand from a Hyprland terminal: `python3 -B -m unittest tests.test_inbox tests.test_whatsapp` in a
  throwaway HOME passes, which shows the "no Hyprland" pin works.

## Rollback

Revert the commits in reverse order. No setting, stored data or file format changes. Pictures already in the
screenshot folder are not touched.

The branch is pushed only when all five steps are done and green: the repository is public, and a pushed
branch with the tests but without the fix would describe the hole.

Before each commit run `git status`: an untracked `core.3141303` lies in the working tree. Never `git add -A`.
Run `graphify update .` after the code steps.

## Deviations

None yet.

## Evidence

None yet.

## Review triage

None yet.
