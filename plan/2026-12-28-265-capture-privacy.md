---
status: approved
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
  - tests/test_phone.py              # the original goes once the phone has the picture; new tests
  - docs/GUIDE.md
dependencies: []
---

# Plan: private windows stay out of direct-mode screenshots (#265)

No coders: the manager does all five steps in one session, in order.

Line numbers are `app/server.py` at commit 23785c5 unless another file is named. They move after step 1;
find the code by name then.

## Changes to the approved intent and spec

The plan review found three points where this plan must differ from what was approved. They need the owner's
yes together with the plan; the intent and spec files are then corrected in their own commits.

1. **Intent O2 promises more than two checks can give.** Nixi looks before the shot and again right after
   it. A private window that appears and is gone again in between is in the picture and is not noticed. The
   spec already lists this as a risk. Proposed new O2, in place of the approved one:

   > **O2.** A private window that appears while the picture is being taken and is still visible right after
   > it also leads to a refusal, and no picture file is left.

2. **Spec section 4 ("Hyprland means…") is not enough.** Knowing that a Hyprland is running does not show
   that the lock check, the window list and `grim` all look at the same session. This host has three session
   folders under `/run/user/1000/hypr`, two of them dead. The plan adds a same-session check (decision 5
   below). When the three do not match, the picture is refused. The spec's "the signature is set, or
   `Desk.instance()` finds a live one" now only decides *that* this is Hyprland.
   `capture_screen()` (Nixi mode) has the same gap today and keeps its behaviour here; closing it there is a
   follow-up for the owner to open.
3. **The owner's decision "the phone share deletes its original" is narrowed.** The original is deleted only
   for a screenshot (kinds `window` and `screen`), never for a picture from the clipboard, and only when the
   phone reports the transfer done. On a refusal, a failure, a cancel or no answer within ten minutes it
   stays, as today. Otherwise a failed transfer would destroy the only copy.

Also new, inside the approved design: under Hyprland `capture()` reads the lock state itself and refuses
when Hyprland gives no monitors or no lock field (decision 8).

## Approved decisions

Today `capture()` (2214), behind `/api/capture` and "send a screenshot to my phone", checks only for mail and
phone messages. `capture_screen()` (2384), Nixi mode's look, also checks for private windows. This plan gives
`capture()` the same check.

1. **One shared check.** `capture_screen()`'s inner `check` (2391-2408) becomes one module-level function,
   `_screen_check(rect, by="claude", strict=False)`. Its inner `query` (2386-2389) becomes the module-level
   `_hypr(name)`, used by `_screen_check` and by `capture_screen()`'s own `activewindow` call (2412).
   `app/privacy.py` is not changed.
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
5. **Hyprland, and one session.** This is Hyprland when `HYPRLAND_INSTANCE_SIGNATURE` is set or
   `Desk.instance()` (5237) finds a live one. Then `capture()` must establish, before anything else, that all
   three views are one session, or refuse with "screen capture unavailable":
   - the signature in the environment is set (this is what `hyprctl` uses);
   - the instance `Desk` uses (`Desk.dir or Desk.instance()`, 5312) has that signature as its folder name
     (this is what the lock check in `privacy_block()` uses);
   - `hyprctl instances -j` lists an instance with that signature, and its `wl_socket` equals
     `WAYLAND_DISPLAY` (this is what `grim` captures). `WAYLAND_DISPLAY` may be a bare name or an absolute
     path; a path counts only when its folder is `XDG_RUNTIME_DIR`, and then its last part is compared.
6. **Area.** Window: the active window's rectangle. Window not found: a full-screen picture, checked as one.
   Region: `slurp` first, answer validated. Full screen: one rectangle larger than any layout, so everything
   visible on any monitor counts.
7. **Order.** Same-session check, area, check, `grim`, check again, `_shrink()`, the existing phone check
   (2278-2280). A changed result is "screen contents changed". On Hyprland only `grim` is used.
8. **Lock state, read strictly.** `Desk.locked()` (5331-5337) answers "not locked" for an empty monitor list
   and for a monitor without `solitaryBlockedBy`. For `capture()` both must refuse. So with `strict=True`,
   `_screen_check` reads the lock from the `monitors` answer it already fetches through `hyprctl`: the list
   must be non-empty, every monitor must carry the key `solitaryBlockedBy` with a list or `null`, and `LOCK`
   in any list means locked. Anything else is "I can't tell if the screen is locked". `Desk.locked()` and its
   other callers are not changed, and `capture_screen()` passes `strict=False`, so Nixi mode is as today.
   A Hyprland too old to send `solitaryBlockedBy` therefore refuses every `capture()` picture with that
   sentence; in Nixi mode it is treated as unlocked, as today (the same follow-up as in "Changes", point 2).
9. **Cannot tell (Hyprland).** Any failure to read the desktop refuses with "screen capture unavailable" and
   `grim` is not run. A stale signature refuses until Nixi restarts.
10. **Other desktops.** Claude: refused with "private windows can't be checked on this desktop". You: the
    picture is taken as today and the answer carries a `note` with those words.
11. **Refusal delivery.** Page and `see` already show the reason (14529-14530, 15162-15163). The phone share
    says "I didn't send it: " plus the reason's first clause.
12. **Files.** A refused picture leaves nothing: `capture()` already cleans up (2222-2225). The phone share's
    original: see "Changes", point 3.

## Done when

O2 is written as proposed in "Changes", point 1.

| Outcome | Proven by | When |
|---|---|---|
| O1 In direct mode, a window, area or full-screen picture that would show a private window is refused, whether you or Claude asked for it | `tests/test_capture_privacy.py` classes `Check` and `Gate`: private window in the window, region and full screen, for both askers; second monitor; window not found; the default-argument case; `tests/test_consent.py` route tests for `by`; `tests/test_phone.py` refusal test | pre-merge |
| O2 A private window that appears while the picture is being taken and is still visible right after it also leads to a refusal, and no picture file is left | `Gate`: a private window, a changed window set and mail that appear during `grim` and stay are refused, and the screenshot folder is empty | pre-merge |
| O3 The refusal says what kind of window is in the way, never its title or app name | `Gate` and `tests/test_phone.py`: every refusal text holds the kind and never `SECRET_TITLE` or the class | pre-merge |
| O4 When Nixi cannot tell what is on screen under Hyprland, it refuses | `Gate`: `hyprctl` missing, failing, bad JSON, stale signature, a second live session, a missing signature with a live Hyprland, another Wayland socket, an empty monitor list and a monitor without the lock field are refused, and `grim` is never called | pre-merge |
| O5 With nothing private on screen, direct-mode pictures work as they do today | `Gate`: same answer fields and `grim` arguments as today; `tests/test_screen_look.py`, `tests/test_consent.py`, `tests/test_mail.py`, `tests/test_inbox.py`, `tests/test_whatsapp.py` pass | pre-merge |

## Steps

1. `app/server.py:2384-2446`: the shared check. Tests first.
   - New `tests/test_capture_privacy.py`, class `Check`, built like `tests/test_screen_look.py` (13-63): a
     subclass of `camera._CamBase` with `_run` patched by a fake that answers `hyprctl monitors`, `clients`
     and `layers`. It calls `server._screen_check(rect, by, strict=True)` directly. The fake `monitors` answer
     carries `"solitaryBlockedBy": []`.
     - `by="user"`: a meeting, a call and an unknown overlay pass, and the returned layer set is empty. Phone,
       mail and a private window refuse.
     - `by="claude"`: each of those refuses.
     - Lock, through the real parsing and for both askers: `["LOCK"]` on one of two monitors → "the screen is
       locked"; an empty monitor list, a monitor without the key, and a value that is neither a list nor
       `null` → "I can't tell if the screen is locked"; `null` passes. `Desk.locked` stays mocked to `False`
       by the base class, so these prove the new parsing and not the mock.
     - With `strict=False` and the monitors of `tests/test_screen_look.py` (no lock field), nothing is
       refused: Nixi mode is unchanged.
     - Error type: every refusal is a `server.ScreenRefused`, except the overlay, which stays the plain
       `RuntimeError("a notification or overlay")` from `privacy.visible_layers()` (`app/privacy.py`
       210-212).
   - Red run: the file fails, because `_screen_check` does not exist.
   - Code:
     - Above `capture_screen()` add `class ScreenRefused(RuntimeError)`.
     - Move `query` out unchanged as `_hypr(name)`. `capture_screen()` calls `_hypr("activewindow")` at 2412.
     - Add `_screen_check(rect, by="claude", strict=False)` with the body of `check`, calling `_hypr`.
       For `"claude"` it starts with `privacy_block()` as today. For another asker it starts with
       `phone_on_screen()` only. Then `mail_on_screen()`, then `monitors = _hypr("monitors")`.
     - When `strict`, right after `monitors` and before `privacy.visible()`: apply decision 8.
     - For another asker, return after the address set with an empty layer set, and skip the `Inbox` probe
       and the layer query.
     - Raise `ScreenRefused` where `check` raises `RuntimeError` today. Do not catch or re-raise the
       overlay's `RuntimeError`.
     - `capture_screen()` calls `_screen_check(rect)` in both places (2424, 2437).

   → verify by
   `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_capture_privacy.py test_screen_look.py test_privacy.py test_camera.py test_desk.py`.
   Deps: none
   Traps: do not edit `tests/test_screen_look.py`; it is the proof that Nixi mode's look is unchanged. Keep
   the order of the checks for Claude. Do not change `Desk.locked()`. `privacy.visible()` raises `ValueError`
   on an empty monitor list (`app/privacy.py` 150-151); the strict lock check comes before it, so the user
   hears the lock sentence. Tests use `nixi_env` and fakes, never the live desktop and never the real HOME.
   Skills: none

2. `app/server.py:2214-2282` and `14520`: the gate. Tests first.
   - `tests/test_capture_privacy.py`, class `Gate`: the real `capture()` with `SHOTS` patched to a temp
     folder. The "one session" fixture: `HYPRLAND_INSTANCE_SIGNATURE="sigA"`, `WAYLAND_DISPLAY="wayland-9"`,
     `Desk.dir` cleared and `Desk.instance` returning a path named `sigA`, `shutil.which` answering for
     `grim`, `slurp` and `hyprctl`, and the fake `_run` from step 1 extended with `instances` (answering
     `[{"instance": "sigA", "wl_socket": "wayland-9"}]`), `activewindow`, `slurp` and `grim` (which writes the
     file and runs an `after` hook).
     - The list under O1 to O5 in "Done when".
     - **Default argument:** `capture("screen")`, with no `by`, and a private window on screen is refused and
       the fake `grim` is never called. On origin/main this call reaches the fake `grim` and returns a
       picture, so the red run fails for the right reason.
     - **Same session:** each of these is refused with "screen capture unavailable" and no `grim` call:
       `Desk.instance` returns a path named `sigB` (a second live session); the signature is unset while
       `Desk.instance` returns `sigA`; `instances` lists `sigA` with `wl_socket` `wayland-1`; `instances` does
       not list `sigA`; `WAYLAND_DISPLAY` is an absolute path outside `XDG_RUNTIME_DIR`. An absolute path
       inside `XDG_RUNTIME_DIR` ending in `wayland-9` passes.
     - **Other desktop:** signature empty, `Desk.instance` → `None`, `WAYLAND_DISPLAY="wayland-test"` and
       `grim` found (the CI runner clears the display variables, `.github/ci/run_tests.py` 80-81). You get the
       picture with `note`; Claude is refused.
   - `tests/test_consent.py`, `CaptureGateTest`: two tests with the mocked `capture`. The tool token with
     body `by: "user"` calls it with `by="claude"`; the full token calls it with `by="user"`.
   - Fixtures: `tests/test_consent.py:698` becomes `def shot(kind, **_)`. Pin "no Hyprland" by adding
     `"HYPRLAND_INSTANCE_SIGNATURE": ""` to the environment patch and patching `Desk.instance` to return
     `None`, in `tests/test_consent.py:714`, `tests/test_inbox.py:322` and `tests/test_whatsapp.py:892`. No
     assertion changes.
   - Red run: `Gate` and the two route tests fail; the default-argument case fails because a picture was
     taken.
   - Code:
     - `capture(kind, by="user")` passes `by` to `_capture(kind, out, by)`.
     - In `_capture`: `hypr` is true for the three picture kinds when the signature is set or
       `Desk.instance()` answers. Not `hypr` and `by == "claude"`: raise `ScreenRefused("private windows
       can't be checked on this desktop")` before anything runs.
     - When `hypr`, first the same-session check of decision 5, as one small function. It reads
       `_hypr("instances")`. Any mismatch, and any error from the exception list of 2445, raises
       `ScreenRefused("screen capture unavailable")`.
     - The widening at 2231 also applies when `hypr` is true, whatever tools are installed.
     - When `hypr`, replace the tool loop (2237-2276) with: require `grim` (and `slurp` for a region), else
       the existing "no screenshot tool" error. Region: run `slurp` (120 s); a non-zero exit is "cancelled"
       as today; parse the answer with the pattern at 2418. The rectangle is the parsed region, the window
       geometry, or `(-(1 << 30), -(1 << 30), 1 << 31, 1 << 31)` for the full screen. A missing or
       non-integer rectangle, or a size of zero, is `ScreenRefused("unknown screen area")`. Then
       `before = _screen_check(rect, by, strict=True)`; `grim` (with `-g "x,y wxh"` except for the full
       screen); a failed `grim` keeps today's "screenshot failed: …" error; then a second
       `_screen_check(rect, by, strict=True)` that differs from `before` raises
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
   it does not know, so a real `hyprctl` or `grim` can never be reached. Do not add the same-session check to
   `capture_screen()`. The overlay's plain `RuntimeError` must pass through `_capture` unchanged; it reaches
   Claude as a 400 with its text.
   Skills: none

3. `app/server.py:11762-11848` and `app/lang/*.json`: the phone share. Tests first.
   - `tests/test_phone.py`, class `Send`:
     - A mocked `capture` raising `ScreenRefused("a password manager is visible in that area, so nothing was
       captured. …")` gives the line "I didn't send it: a password manager is visible in that area." and no
       `share.files` call; the same with `BRIDGED` patched on. A `note` in the answer is added to the spoken
       line.
     - Line 598 becomes: the original is gone once the transfer is done (wait for it, as line 597 does).
     - 600-613 (waiting, then done): the original is still there while waiting and gone after done.
     - 615-625 (failed, then refused by the phone): add that the original still exists after each. The test
       sends the same file twice, so it also proves a failure does not delete it.
     - 630-639 (kind `screen`): the original is gone after done.
     - New: a `clipimg` picture is still there after a done transfer.
     - 641-650 (failed copy): add that the original still exists.
   - Red run: the new tests and the changed lines fail.
   - Code:
     - `phone_follow(dev, dst, tids, first, src=None)`: in the "all done" branch (11769-11771), unlink `src`
       when it is given, before `first.emit`. No other branch touches it.
     - `phone_send_file(dev, src, drop=False)` passes `src if drop else None` to the thread at 11818.
     - `phone_share()`: `capture(..., by="user")` at 11829;
       `phone_send_file(dev, cap["path"], drop=cap["kind"] in ("window", "screen"))` at 11831. Add
       `cap.get("note")` to `line` when present. Before the `RuntimeError` branch (11843) catch
       `ScreenRefused` and return `lang.t("phone.refused", why=str(e).partition(", so ")[0])` with mood `sad`.
   - Lang: after `phone.failed` (en 109, nb 109, pl 170) add `phone.refused`: "I didn't send it: {why}.",
     "Jeg sendte det ikke: {why}.", "Nie wysłałem tego: {why}." The reason itself stays English, like every
     capture error today.

   → verify by
   `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_phone.py test_phone_flux_more.py test_lang.py`.
   Deps: 2
   Traps: no `finally` around the send: a failed copy (11804-11806), a refused `share.files` (11813-11816) and
   a failed or cancelled transfer (11772-11774) all remove the copy, so the original must survive them. A
   transfer that is still waiting after ten minutes also keeps the original. The clipboard text branch has no
   file. Keep the three lang files' keys in step.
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
     and the agent is not; that the check matches window class and title, so it misses things; and that a
     private window which opens and closes again while the picture is taken is not noticed.
   - 208-209 (`nixi-companion see`): add that it is refused when a private window, mail or phone content is
     in the picture, when the screen is locked, in a meeting or call, and on desktops other than Hyprland.
   - 225-226 (your own phone): add that the screenshot gets the same private-window check, and that Nixi
     deletes his copy once the phone has the picture.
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
3. Ask the owner whether to open the follow-up for Nixi mode's look: the same-session check and the strict
   lock reading.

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

- Step 2: the tail of `_capture()` and the checked Hyprland path became two small functions, `_shot()` and
  `_hypr_shot()`, in place of one longer branch. The behaviour is as planned.
- Step 3: the note for another desktop is spoken as "Note: …" in English, like the reason itself.

## Evidence

- 1: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_capture_privacy.py test_screen_look.py test_privacy.py test_camera.py test_desk.py` → 5/5 files passed
- 1 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_capture_privacy.py` → AttributeError: module 'server' has no attribute '_screen_check'
- 2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_capture_privacy.py test_consent.py test_inbox.py test_whatsapp.py test_mail.py test_capture_nixi.py test_screen_look.py` → 7/7 files passed
- 2 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_capture_privacy.py` → AssertionError: RuntimeError not raised (a picture was taken with a private window on screen); FAILED (failures=1, errors=26)
- 3: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_phone.py test_phone_flux_more.py test_lang.py` → 108, 54 and 34 tests passed; one existing timing test failed once under load and then passed 4 of 4
- 4: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_consent_fit.py` → 1/1 files passed
- 5: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_docs_names.py` → 1/1 files passed
- O1: tests/test_capture_privacy.py
- O2: tests/test_capture_privacy.py
- O3: tests/test_capture_privacy.py
- O3: tests/test_phone.py
- O4: tests/test_capture_privacy.py
- O5: tests/test_screen_look.py
- O5: `run_tests.py` on every test file but the three named under Tests → 156/156 files passed

## Review triage

- codex-plan r1: 5 findings
- codex-plan r1 F1 [blocker] O2 promises a refusal that two checks cannot prove: a private window can be gone before the second check => fixed (plan/2026-12-28-265-capture-privacy.md)
- codex-plan r1 F2 [blocker] nothing binds the lock check and the window queries to the display grim captures => fixed (plan/2026-12-28-265-capture-privacy.md)
- codex-plan r1 F3 unlinking the phone original in finally can delete the only copy, and clipimg reaches that branch too => fixed (plan/2026-12-28-265-capture-privacy.md)
- codex-plan r1 F4 moving query into the check breaks capture_screen's activewindow call, and the overlay error type contradicts itself => fixed (plan/2026-12-28-265-capture-privacy.md)
- codex-plan r1 F5 the unknown-lock test bypasses the parser: Desk.locked() answers False for an empty list or a missing field => fixed (plan/2026-12-28-265-capture-privacy.md)
- agy-diff r1: 1 findings
- agy-diff r1 F1 a slurp timeout leaves _hypr_shot as TimeoutExpired, not ScreenRefused => rejected: it is today's behaviour, both callers handle it, and no picture exists yet
