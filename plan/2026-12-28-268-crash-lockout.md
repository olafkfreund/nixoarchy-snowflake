---
status: approved
issue: 268
spec: spec/2026-12-28-268-crash-lockout.md
tiers:
  1: "heavy — a new route that restarts Nixi with the window's token: trust boundary and restart path"
  2: "standard — page logic (flag, notice, button) with a new page test"
  3: "light — documentation, one paragraph in one file, checked by test_docs_names.py"
reviewers:
  - codex (plan)   # team default for a plan draft
  - agy (diff)     # read of the finished diff by a provider other than the implementer
files:
  - plan/2026-12-28-268-crash-lockout.md
  - app/server.py
  - app/static/index.html
  - tests/test_click_lock.py         # new: the flag, the event, the restart route
  - tests/test_agent_approvals.py    # one assertion: the old note becomes the new event
  - tests/click_lock_fit.mjs         # new: the notice in a real headless page
  - tests/test_click_lock_fit.py     # new: starts the server and the browser for it
  - docs/GUIDE.md
dependencies: []
---

# Plan: after a page crash, say what is locked and offer a restart (#268)

No coders: the manager does the three steps in one session, in order.

This plan starts only when 266 (mail send needs the click key) is merged: the notice names mail, and mail's
Send must already use `CLICKKEY.hdr()`.

Line numbers are origin/main at 265ba57. 265 and 266 land first and move them; find the code by name.

## Changes to the approved spec

Points where the plan differs from the approved intent or spec. They need the owner's yes with the plan.

1. **Where a refused click points to the notice (spec section 3).** The spec hooks the page's `post()` on a
   403. That is wrong twice: `/api/approve/answer` answers 200 with `ok: false` when the key is missing
   (14476-14480), and other 403s (a screenshot refused for mail on screen, "off in nixi mode") are not about
   the click key. The first draft of this plan moved the hook into `CLICKKEY.hdr()`; the review showed that
   is wrong too: Open on a WhatsApp card posts through `waPost()` (`app/static/index.html` 4238, 4430) to
   `/api/wa/open`, which needs no key (`app/server.py` 13754-13755), so an allowed action would be called
   refused. Now **the server says it**: the routes that check the key do so through one small helper, and
   when the check fails while the key is locked the helper publishes `click_locked` with `refused: true`.
   Only a real refusal reaches it. `/api/approve/answer` is the exception: it reads the key for every
   answer, also for a No and for an approval that needs no key (1452-1460, 1894-1903, 14476-14481). It
   keeps its plain check and publishes only when the answer was a yes, had no valid key, and failed.
2. **One existing test changes.** The spec says the click-key tests pass unchanged.
   `tests/test_agent_approvals.py` 164 asserts the old note event; it must assert the new `click_locked`
   event.
3. **O4 is narrower, and proven after the merge.** The button restarts Nixi when the running server is an
   installed build (its path matches the launcher's own pattern, `bin/nixi-companion` 300) that was started
   by the desktop's start-up line or from a terminal. Not supported:
   - a server the launcher cannot stop: its `pkill -f` pattern (launcher 300-301) is matched against the
     command line, so the route reads its own `/proc/self/cmdline` and tests it with the same pattern. No
     match (a checkout started as `python app/server.py`, whatever its folder is called): nothing is
     started and the page shows the terminal text. A checkout whose command line does match (started with
     its full path, in a folder named `nixi-companion`) is stopped by the launcher like any build, and the
     installed build starts in its place: that is the owner's "installed build" decision;
   - a server that is the main process of a systemd unit (a `systemd-run` test build): when it dies the unit
     takes the launcher with it and Nixi goes away. The route cannot see this cheaply. The guide says so.
   Before the merge, tests prove the right launcher is started once, with the right environment, never for
   the tool token. That Nixi really comes back is checked on the desktop, so the PR says `Refs #268`.
4. **The page learns whether the restart worked from the server, not from a timer alone (new).** The
   launcher closes the window early (`quitwin`, launcher 324), so a 15-second timer in the page usually dies
   with the page. The server now remembers that it started a restart. If the same server is still running
   and is asked for its state later, it answers `restart_failed: true`, and any page, also the new window,
   shows the terminal command. A server that was really replaced has no lock and no such mark.
5. **One restart at a time (new).** While a request is being handled, and for 20 seconds after a restart
   was started, another request starts nothing and is told "already being tried", not "started". The same
   20 seconds decide when the server calls the restart failed and when the button works again.
6. **Hyprland signature (changes the owner's round-4 decision).** The signature is replaced only when exactly
   one live Hyprland session exists. With two or more, `Desk.instance()` (5237-5248) would pick the newest,
   which need not be the one that owns the window; then the environment is left as it is and the server log
   says so.
7. **The notice is hidden in the three small modes** (notch, hover, calm), as the guide offer is
   (`app/static/index.html` 221: "no dead buttons"). It is back when the mode ends. O2's "stays" means: it
   never times out and cannot be closed.

## Approved decisions

A second request for the click key locks it for the rest of the server's run (`app/server.py` 13779-13791).
A renderer crash causes that: the window reloads the page (`app/window.py` 447-448). The lock stays. What
changes is what the page is told, and one new action.

1. **One flag in the page, `clickLocked`, set by three signals and never cleared:**
   - the page's own key request answering 403 (`app/static/index.html` 1398);
   - an event `click_locked`, which replaces the note at `app/server.py` 13789;
   - `state_info()` (13482) carrying `"click_locked": CLICK["spoiled"]`, read without `CLICK_LOCK` so the
     function stays lock-free (#255).
2. **The notice:** a fixed bar, no timeout, no close button, with the text

   > Actions that need your click are off until Nixi restarts: approvals, grants and sign-in, phone, WhatsApp
   > and mail. This happens after the page reloads or when something else asks for Nixi's click key.

   and one button, **Restart Nixi**.
3. **A refused click points to it:** see "Changes", point 1. On `click_locked` with `refused` the chip says
   "Clicks are off until Nixi restarts" and the bar flashes. Each card keeps its own message. An action that
   is allowed shows nothing.
3a. **The bar takes clicks in the native window.** The window only passes clicks inside the rectangles the
   page reports (`sendRegion()`, 7043-7079). The bar is added there with `add(…, 4)` like the chip, and
   `lockShow()` calls `sendRegion(true)`.
4. **`POST /api/restart`:**
   - full token only: it is not added to `TOOL_PATHS` (101), so the token gate (13724-13726) answers 403;
   - no click key;
   - only while locked: 409 when `CLICK["spoiled"]` is false;
   - a running turn: `409 {"busy": true}` unless the body has `"confirm": true`; with it, the server calls
     `stop_all(announce=False)` (13040) first;
   - one at a time: a lock `RESTART_LOCK` is taken without waiting and held from the start of the request
     to its answer. A request that does not get it, or that comes within `RESTART_WAIT = 20` seconds of a
     started restart, starts nothing and answers `409 {"pending": true}`;
   - a server the launcher cannot stop (its `/proc/self/cmdline`, with spaces for the zero bytes, does not
     match the launcher's `python[^ ]* [^ ]*nixi-companion/app/server\.py`): nothing is started, the answer
     is `{"ok": true, "restart": false}`;
   - then it starts `[_launcher(), "restart"]` (6561) in its own session, as the settings reset does
     (14041-14042), and answers `{"ok": true, "restart": true}`, or `"restart": false` when the launcher could
     not be started. Only after `Popen` succeeded it sets the mark `CLICK["restart"] = time.monotonic()`.
     `busy`, a refusal and a failed start set no mark, so nothing has to be taken back;
   - `state_info()` carries `"restart_failed": true` when a mark exists that is older than `RESTART_WAIT`:
     the server is still here, so it was not replaced.
5. **Environment of the launcher (owner decision):** a copy of the server's environment, with
   `HYPRLAND_INSTANCE_SIGNATURE` set to the live instance's name when exactly one folder under
   `$XDG_RUNTIME_DIR/hypr` has a socket that answers (`Desk._alive`, as `Desk.instance()` 5237-5248 tests
   it). With none or several the variable is not touched and one line goes to the log.
6. **Which build (owner decision):** the installed one, whatever `_launcher()` finds on PATH.
7. **The button:** a real click only. On `busy` it becomes **Stop the task and restart**; the second click
   sends `confirm`. Then "Restarting Nixi…" and the button is disabled. The bar shows "That didn't work. Run
   `nixi-companion restart` in a terminal." when `restart` was false, when the page is still there after 15
   seconds, or when the state says `restart_failed` (also in a new window). The button works again then.
   On `pending` the bar keeps "Restarting Nixi…".
8. **Nothing restarts by itself.** `app/window.py` is not changed.
9. **The settings reset's own restart (14041) is not changed.**

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 After a page crash the click-only actions stay locked until Nixi restarts, and the click key is never given out a second time | `tests/test_click_lock.py`: after a second key request, further key requests and `/api/restart` return no key and `click_ok()` is false for the real key; `tests/test_agent_approvals.py` click-key tests | pre-merge |
| O2 While the key is locked, the page shows a notice that never times out and cannot be closed. A page that loads after the lock shows it too | `tests/click_lock_fit.mjs`: after a real `Page.reload` the bar is there and still there 8 s later; a later load shows it from the state; the event shows it | pre-merge |
| O3 The notice says that actions which need a click are off, names them in plain groups (approvals, grants and sign-in, phone, WhatsApp, mail), and does not blame another program when the cause is unknown | `tests/click_lock_fit.mjs` reads the bar's text; `grep -c "Agent approvals are off" app/server.py` prints 0 | pre-merge |
| O4 The notice has a Restart Nixi button that takes a click in the real window. For an installed Nixi started by the desktop or from a terminal, one click restarts it and the click-only actions work again. When the restart did not replace the server, the page says so and gives the terminal command | On p620 after the deploy: reload the page, click Restart Nixi, then approve a Codex command with a click. Before the merge: `tests/test_click_lock.py` route tests (one launcher call, one at a time, the command-line check, `restart_failed`), and in `tests/click_lock_fit.mjs` the button cases and the button's bounds inside the reported click region | post-merge |
| O5 A click-only action that is refused because the key is locked says so and points to the restart; an allowed action does not | `tests/test_click_lock.py`: a refused click route publishes `click_locked` with `refused`; `/api/wa/open`, a No on an approval and a yes on an approval that needs no key publish nothing. `tests/click_lock_fit.mjs`: a refused mail send from the page shows the chip line and flashes the bar, a WhatsApp Open post shows nothing | pre-merge |

## Steps

1. `app/server.py`: the flag, the event, the route. Tests first.
   - New `tests/test_click_lock.py`, with the real request handler as `tests/test_agent_approvals.py` builds
     it (its `post` helper and `reset_click`, 44-66), `BUS.pub` recorded, and for every test
     `subprocess.Popen` on the server module replaced by a recorder and `_launcher` patched to a made-up
     path. Cases:
     - Two key requests: the second answers 403. Assert in this order, so the red run fails on the intended
       line: the bus got no `note` event; the bus got `{"t": "click_locked"}`;
       `state_info().get("click_locked")` is true; before the second request it is false.
     - Locked, full token, no turn: `/api/restart` answers `{"ok": True, "restart": True}`; the recorder saw
       exactly one call, `[<made-up path>, "restart"]`, with `start_new_session=True`.
     - The environment of that call, with `XDG_RUNTIME_DIR` pointing at a test folder, the server's
       environment holding `HYPRLAND_INSTANCE_SIGNATURE=stale` and `Desk._alive` answering by folder name:
       one live folder `live` beside a dead one: `env` has `live`. Two live folders: `env` has `stale`. No
       live folder: `stale`. `os.environ` itself is unchanged in all three.
     - One at a time: with the recorder's `Popen` waiting on a barrier, a second request from another
       thread answers `409 {"pending": True}`; one call was made. After the first answered, a request at
       once answers `pending` again (the mark), and with `time.monotonic` moved on by 21 s a second call is
       made.
     - No mark without a start: after a `busy` answer, after the launcher raised `OSError`, and after the
       command-line refusal, `CLICK.get("restart")` is unset, `state_info().get("restart_failed")` stays
       false 21 s later, and the next request tries at once.
     - Not replaced: after a started restart `restart_failed` is false; 21 s later it is true.
     - The command-line check, a plain function given the text: `python3.13 /nix/store/x-nixi-companion-1.13.0/share/nixi-companion/app/server.py`
       matches; `python app/server.py` does not, also when the folder is `nixi-companion`;
       `python /home/u/nixi-companion/app/server.py` matches (see "Changes" 3);
       `python /home/u/nixoarchy-snowflake/app/server.py` does not. The route cases patch that function,
       once to true and once to false (`{"ok": True, "restart": False}`, nothing started).
     - Refusal says so: locked, `POST /api/phone/send` with the real key answers its refusal and the bus got
       `{"t": "click_locked", "refused": True}`. `POST /api/wa/open` (with `wa_open` replaced by a recorder)
       publishes nothing. Not locked and a wrong key: refused, and nothing is published.
     - Approvals while locked, through `/api/approve/answer` with no key: a `no` on a pending agent
       approval answers `{"ok": True}` and publishes nothing; a `yes` on an `APPROVALS` item without
       `click` answers `{"ok": True}` and publishes nothing; a `yes` on an agent approval answers
       `{"ok": False}` and publishes `click_locked` with `refused`.
     - Tool token: 403 `{"error": "forbidden"}`, no call.
     - Not locked: 409, no call.
     - Turn lock taken (acquire `ST.lock` in the test): `409 {"busy": True}`, no call, `stop_all` not called.
       With `{"confirm": true}`: `stop_all` is called once with `announce=False`, before the launcher call
       (record the order).
     - The launcher raises `OSError`: the answer is `{"ok": True, "restart": False}`.
     - After all of that, another key request still answers 403 and `click_ok(CLICK_KEY)` is false.
   - `tests/test_agent_approvals.py` 164: `"note"` becomes `"click_locked"`.
   - Red run on origin/main, for the right reason: the two-request case fails because the bus got the old
     note and no `click_locked`; the restart case fails because no launcher was started (the route does not
     exist).
   - Code:
     - 13789: `BUS.pub(t="click_locked")` in place of the note.
     - `state_info()`: add `"click_locked": CLICK["spoiled"]` and `"restart_failed"` (decision 4) next to
       `"busy"` (13559). Plain reads, no lock.
     - A handler method `_click()`: `click_ok()` on the request's `X-Nixi-Click` header; when that is false
       and `CLICK["spoiled"]` is true it publishes `BUS.pub(t="click_locked", refused=True)`; it returns the
       result. The ten route checks that always need the key (13734, 13739, 13772, 14359, 14370, 14374, 14383,
       14445, 14457, 14465) and mail's from 266 call it. `/api/approve/answer` (14476) keeps `click_ok()`
       and publishes after the answer, only when `raw_ans == "yes"`, the key was not valid, the answer came
       back false and `CLICK["spoiled"]` is true. `click_ok()` itself (96-98) and its two other
       callers (1820, 1845) are not changed.
     - New branch `if p == "/api/restart":` next to `/api/click-key`, as in decisions 4 and 5. Read the body
       as the neighbours do. The publish and `stop_all` run outside `CLICK_LOCK`.

   → verify by
   `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_click_lock.py test_agent_approvals.py test_approvals.py test_grant_route.py test_shared_settings.py test_stop_all.py`.
   Deps: 266 merged; no step of this plan
   Traps:
   - **A test must never start the real launcher:** it would restart the owner's running Nixi. `Popen` is
     replaced in `setUp`, not per test, and each test asserts on the recorder. `stop_all` is replaced by a
     recorder too: the real one runs `ai-mirror control off` from PATH. It has its own tests.
   - Do not add `/api/restart` to `TOOL_PATHS`.
   - Do not answer the locked or busy cases with `"error": "forbidden"`: the page reloads on that value.
   - `state_info()` must not take a lock (#255).
   - Leave the restart at 14041 as it is.
   - `_click()` replaces the header read one for one. 14465 checks the key only for "allow": keep that
     condition. 14476 is not replaced.
   - A yes with no key on an approval id that no longer exists also publishes the refusal. That is true
     (clicks are off) and stays.
   - The pattern is the launcher's, copied; a comment on each names the other. The package's real command
     line is checked once after the deploy (post-merge 1), not guessed.
   - `RESTART_LOCK` is released in a `finally`; `stop_all` runs while it is held, and that is meant.
   - `CLICK` is patched per test by the existing tests (`mock.patch.dict(s.CLICK, …)`): read the mark with
     `CLICK.get("restart")` so they need no change.
   - Never call `BUS.pub` or `stop_all` while holding `CLICK_LOCK`.
   - Tests use `nixi_env` and a throwaway HOME, never the real one.
   Skills: none

2. `app/static/index.html`: the flag, the notice, the button, the pointer. Tests first.
   - New `tests/test_click_lock_fit.py`, a copy of `tests/test_mail_fit.py`'s start-up (its own server in a
     throwaway home, headless Chromium with the GPU off), running new `tests/click_lock_fit.mjs`, built like
     `tests/agent_approve_fit.mjs` 1-30. Before the first navigation, a script added with
     `Page.addScriptToEvaluateOnNewDocument` wraps `fetch` so that `/api/restart` never reaches the server:
     it records the body and answers from a queue. Cases:
     - **Reload:** navigate, and wait until the first `/api/click-key` answer was seen (the wrapper records
       it) and was 200. Then `Page.reload`, not a second `Page.navigate`: the page strips `#t=…` from the
       address (1378), so navigating to the same address with the fragment may not load the page again.
       Wait for the second key answer and check it is the server's real 403. The bar is visible, its text
       names approvals, grants and sign-in, phone, WhatsApp and mail, and it holds a button "Restart Nixi".
       Eight seconds later it is still visible (the chip's longest life is 6.5 s).
     - **State:** `Page.reload` once more with the wrapper also answering `/api/click-key` with a made-up
       key, so this load does not set the flag by itself. The bar appears from the server's real state.
     - **Event:** on such a load with `/api/state` also answered without the flag, hand `{t:'click_locked'}`
       to the page's event function (the one that holds the `stop_all` line, 3659). The bar appears, and the
       chip does not show the "Clicks are off" line.
     - **Refused and allowed:** with the bar up (the made-up key is wrong for the real server), post from
       the page what Send does after 266: `/api/mail/send` with `CLICKKEY.hdr()`. The real server refuses
       and publishes; the chip reads "Clicks are off until Nixi restarts" and the bar has its flash class.
       After the chip is gone, `waPost('/api/wa/open',{})` (answered by the wrapper): no chip line, no flash.
     - **Click region:** load with `?native=1` and the `__native` recorder of `tests/agent_approve_fit.mjs`
       (its `region()` helper, 42). With the bar up, the last reported region is either `null` (the whole
       window takes clicks) or holds a rectangle that contains the button's `getBoundingClientRect()`. Open
       the menu so that rectangles are reported and check the second form at least once. With
       `body.hover` set, the bar is not shown and no rectangle covers its place.
     - **Button:** queue `409 {"busy":true}` then `{"ok":true,"restart":true}`. A real mouse click posts
       `{}` once and the button reads "Stop the task and restart". A second real click posts
       `{"confirm":true}`, the bar reads "Restarting Nixi…" and the button is disabled; a third real click
       posts nothing. A scripted `click()` posts nothing.
     - **Pending:** queue `409 {"pending":true}`: the bar reads "Restarting Nixi…", no failure text.
     - **Failed restart:** queue `{"ok":true,"restart":false}`: the bar shows the terminal command and the
       button works again. A load whose state has `restart_failed: true` shows the same text at once.
   - Red run on origin/main: the reload case fails because no bar exists.
   - Code:
     - `let clickLocked=false`, `function lockShow()` (sets the flag, builds the bar once, after `#chip`,
       1077, then `sendRegion(true)`) and `function lockNudge()` (chip line with `tick(…, true)`, flash
       class on the bar).
     - `CLICKKEY` (1397-1399): when the key request is not `ok`, call `lockShow()`. `hdr()` is not changed.
     - The event function: `if(ev.t==='click_locked'){ lockShow(); if(ev.refused) lockNudge(); return; }`
       next to the `stop_all` line (3659).
     - `showInfo()` (6949): `if(info.click_locked) lockShow();` and the failed text when
       `info.restart_failed`. Both state paths call it (6659, 6953).
     - `sendRegion()` (7043-7079): one line in the list, `add(<the bar>,4)`, next to the chip's (7064).
     - CSS: the bar is `display:none` under `body.bar`, `body.hover` and `body.calm`, as line 221 does for
       the guide offer.
     - The button's handler as in decision 7, with `e.isTrusted` and the pointer-type test that the mail Send
       uses (4468). It uses `post('/api/restart', …)` without the click header.

   → verify by
   `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_click_lock_fit.py test_agent_approve_fit.py test_mail_fit.py test_consent_fit.py`,
   and check in the output that `test_click_lock_fit` ran (it skips without node and chromium).
   Deps: 1
   Traps:
   - **The page test must never let `/api/restart` reach its server**, and the server it starts must not find
     a real launcher: start it with a PATH that has no `nixi-companion`. The wrapper is installed before the
     first load, not after.
   - `CLICKKEY` runs early in the page. `lockShow()` is called from its promise, after the page has loaded;
     write it as a function declaration and let it build the bar itself, so it needs nothing defined later.
   - `sendRegion()` returns early in hover mode (7049) before the list: the bar is hidden there, so it must
     not be added in that branch.
   - A Chromium mouse click does not prove the native window passes the click: the region case does that
     part, and the post-merge check does the rest.
   - Never use a second `Page.navigate` to the same address for a reload.
   - The wrapper must let the real `/api/click-key`, `/api/state`, `/api/mail/send` and the event stream
     through in the cases that need the real server, and nothing to `/api/restart` ever.
   - Headless Chromium with the GPU off only; never a GPU Chrome preview on the owner's desktop.
   - The bar's text is English in the page, like the mail card's messages.
   Skills: none

3. `docs/GUIDE.md`: after the "Click only" bullet (534-535), add what the notice means, that a page reload or
   a second page causes it, that Restart Nixi ends a running task after asking, that it starts the
   installed build, and its limits: a Nixi run from a checkout or as a `systemd-run` test unit is restarted
   from a terminal, and the notice is hidden in the notch, hover and calm modes.
   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_docs_names.py`.
   Deps: 1, 2
   Traps: none
   Skills: none

## Post-merge

1. First `tr '\0' ' ' < /proc/$(pgrep -f 'nixi-companion/app/server\.py' | head -1)/cmdline` on p620: the
   installed server's command line matches the pattern. Then O4, on p620 after the deploy, with the installed Nixi started by the desktop's start-up line (not a
   `systemd-run` test unit): reload Nixi's page (or end its renderer). The bar appears and takes a real
   click in the native window. Click Restart Nixi. Nixi comes back without the bar; approve a Codex command
   with a click. Tick O4 on the issue with what was seen.
2. The same once while a task runs: the button asks first, and the task is stopped.
3. Note on the issue how the server was started for the check. A `systemd-run` test unit is not a
   supported mode ("Changes", point 3): do not use it for this check.
4. Comment `@codex review` on the PR when it is opened.

## Tests

`nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py --exclude test_accessories_fit.py --exclude test_new_character_fit.py`:
all pass.

## Rollback

Revert the commits in reverse order. The lock itself was not changed, so a revert only brings back the short
note and removes the button. No setting or stored data changes.

Before each commit run `git status`; never `git add -A`. Run `graphify update .` after the code steps.

## Deviations

- Step 1: the check that the launcher can stop this server comes before the question about a running task, so a task is
  never stopped for a restart that can't happen.
- Step 2: the page waits 21 seconds, not 15, before it says the restart failed. With 15 the button worked again while the
  server still answered "already being tried" (`RESTART_WAIT` is 20).
- Step 2: the notice is also hidden while Nixi peeks from the screen edge, as the guide offer is, and it lies under the
  approval cards and menus, so it never covers their buttons.

- Step 2: `tests/character_fit.mjs` (not in `files:`) hides the notice in its pixel comparison with main. That test loads the
  page more than once, which locks the key, so the notice was in the picture. GitHub's `fit-slow` job found it.

## Evidence

- 1 red: `python3 -B .github/ci/run_tests.py test_click_lock.py` → 404 for /api/restart, no click_locked event, no refusal event
- 1: `python3 -B .github/ci/run_tests.py test_click_lock.py test_agent_approvals.py test_approvals.py test_grant_route.py test_shared_settings.py test_stop_all.py` → all passed
- 2 red: `python3 -B .github/ci/run_tests.py test_click_lock_fit.py` → FAIL the notice is there after a reload
- 2: `python3 -B .github/ci/run_tests.py test_click_lock_fit.py test_agent_approve_fit.py test_mail_fit.py test_consent_fit.py` → all passed
- 3: `python3 -B .github/ci/run_tests.py test_docs_names.py` → ok
- O1: `python3 -B .github/ci/run_tests.py test_click_lock.py test_agent_approvals.py` → ok
- O2: `python3 -B .github/ci/run_tests.py test_click_lock_fit.py` → ok
- O3: `grep -c "Agent approvals are off" app/server.py` → 0
- O5: `python3 -B .github/ci/run_tests.py test_click_lock.py test_click_lock_fit.py` → ok
- Full run without the three slow character page tests: 157 of 157 files passed. An earlier run failed `test_weather_fit.py`:
  the notice covered the calendar note above his head, so it was moved over his lower body.

## Review triage

- codex-plan r1: 6 findings
- codex-plan r1 F1 [blocker] the Restart button is not in the native click region, so the window can pass its click to the desktop (index.html 7043-7079) => fixed (decision 3a; step 2 code and the click-region case; O4)
- codex-plan r1 F2 [high] O4 promises more than the launcher does: a checkout server is not matched and is reused, a unit takes the launcher with it, and the 15 s fallback dies with the window (launcher 300-301, 324, 332) => fixed (Changes 3 and 4; decision 4: path check and `restart_failed`; O4 reworded)
- codex-plan r1 F3 [high] `Desk.instance()` picks the newest live Hyprland session, which need not own the window (server.py 5237-5248) => fixed (Changes 6; decision 5; three environment cases in step 1)
- codex-plan r1 F4 [high] the `hdr()` nudge contradicts its own test and calls allowed actions refused (WhatsApp Open: index.html 4238, 4430; server.py 13754-13755) => fixed (Changes 1; `_click()` in step 1; "Refused and allowed" case in step 2; O5)
- codex-plan r1 F5 [major] a second navigate to the same address with `#t=` may not reload (index.html 1378); the server red must fail on the old note first => fixed (step 2 Reload case uses `Page.reload` and waits for both key answers; step 1 assertion order)
- codex-plan r1 F6 [major] repeated requests while locked can start several restarts (from "Claims checked") => fixed (Changes 5; decision 4 "one at a time"; step 1 cases)

- codex-plan r2: 3 findings
- codex-plan r2 F1 [high] `_click()` on `/api/approve/answer` would flash the bar for a No and for an approval that needs no key (server.py 1452-1460, 1894-1903, 14476-14481) => fixed (Changes 1; step 1 code and the "Approvals while locked" case; O5)
- codex-plan r2 F2 [high] a reserved restart is reported as started, the mark is not cleared on every path, and 21 s and 30 s disagree => fixed (Changes 5; decision 4: `RESTART_LOCK`, mark only after `Popen`, one `RESTART_WAIT`; step 1 cases)
- codex-plan r2 F3 [high] the `__file__` suffix passes a checkout named `nixi-companion` that `pkill -f` does not match (launcher 300-301) => fixed (Changes 3; decision 4: own command line against the launcher's pattern; step 1 command-line case; post-merge 1)

All nine were checked in origin/main and hold. Runs:
`~/.local/state/agent-mcp/runs/2d4bdbd7-c999-43af-b4fd-abf227a80207/final.md` and
`~/.local/state/agent-mcp/runs/68084581-69d1-40a3-99e8-de01ca24b597/final.md`. No test was run for this
revision. Not settled by reading: whether a real native click reaches the button (post-merge 1), and the
systemd-unit case (not supported, by decision).

- agy-diff r1: 4 findings
- agy-diff r1 F1 the diff takes back lines of the #266 plan => fixed (the branch was rebased on the newer #266)
- agy-diff r1 F2 an older failed restart wipes the "Stop the task and restart" question => fixed (tests/click_lock_fit.mjs)
- agy-diff r1 F3 an old token's 403 also shows the notice => fixed (tests/click_lock_fit.mjs)
- agy-diff r1 F4 the hover case does not look at the click region => fixed (tests/click_lock_fit.mjs)
