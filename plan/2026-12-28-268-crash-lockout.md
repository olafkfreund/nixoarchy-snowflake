---
status: draft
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

Three points where the plan differs from the approved spec. They need the owner's yes with the plan.

1. **Where a refused click points to the notice (spec section 3).** The spec hooks `post()` on a 403. Two
   things are wrong with that. `/api/approve/answer` answers 200 with `ok: false` when the key is missing
   (14476-14480), so Nixi's own click-only cards would be missed. And other 403s (a screenshot refused for
   mail on screen, "off in nixi mode") would wrongly say that clicks are off. The plan puts the hook in
   `CLICKKEY.hdr()` (`app/static/index.html` 1399): every click-only action calls it at the moment of the
   click, and nothing else does.
2. **One existing test changes.** The spec says the click-key tests pass unchanged.
   `tests/test_agent_approvals.py` 164 asserts the old note event; it must assert the new `click_locked`
   event.
3. **O4 is proven after the merge.** Before the merge, tests prove that the right launcher is started once,
   with the right environment, and never for the tool token. That Nixi really comes back and clicks work
   again can only be seen on a real desktop, so O4 is a post-merge outcome and the PR says `Refs #268`.
   Where the server is the main process of a systemd service, the restart fails and the page shows the
   terminal command; no such unit exists in this repository.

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
3. **A refused click points to it:** see "Changes", point 1. The chip says "Clicks are off until Nixi
   restarts" and the bar flashes. Each card keeps its own message.
4. **`POST /api/restart`:**
   - full token only: it is not added to `TOOL_PATHS` (101), so the token gate (13724-13726) answers 403;
   - no click key;
   - only while locked: 409 when `CLICK["spoiled"]` is false;
   - a running turn: `409 {"busy": true}` unless the body has `"confirm": true`; with it, the server calls
     `stop_all(announce=False)` (13040) first;
   - then it starts `[_launcher(), "restart"]` (6561) in its own session, as the settings reset does
     (14041-14042), and answers `{"ok": true, "restart": true}`, or `"restart": false` when the launcher could
     not be started.
5. **Environment of the launcher (owner decision):** a copy of the server's environment, with
   `HYPRLAND_INSTANCE_SIGNATURE` set to the live instance's name when `Desk.instance()` (5237) finds one.
6. **Which build (owner decision):** the installed one, whatever `_launcher()` finds on PATH.
7. **The button:** a real click only. On `busy` it becomes **Stop the task and restart**; the second click
   sends `confirm`. Then "Restarting Nixi…". If the page is still there after 15 seconds, or `restart` was
   false: "That didn't work. Run `nixi-companion restart` in a terminal."
8. **Nothing restarts by itself.** `app/window.py` is not changed.
9. **The settings reset's own restart (14041) is not changed.**

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 After a page crash the click-only actions stay locked until Nixi restarts, and the click key is never given out a second time | `tests/test_click_lock.py`: after a second key request, further key requests and `/api/restart` return no key and `click_ok()` is false for the real key; `tests/test_agent_approvals.py` click-key tests | pre-merge |
| O2 While the key is locked, the page shows a notice that stays until Nixi restarts. A page that loads after the lock shows it too | `tests/click_lock_fit.mjs`: after a real reload the bar is there and still there 8 s later; a later load shows it from the state; the event shows it | pre-merge |
| O3 The notice says that actions which need a click are off, names them in plain groups (approvals, grants and sign-in, phone, WhatsApp, mail), and does not blame another program when the cause is unknown | `tests/click_lock_fit.mjs` reads the bar's text; `grep -c "Agent approvals are off" app/server.py` prints 0 | pre-merge |
| O4 The notice has a Restart Nixi button. One click restarts Nixi, and afterwards the click-only actions work again | On p620 after the deploy: reload the page, click Restart Nixi, then approve a Codex command with a click. Before the merge: `tests/test_click_lock.py` route tests and the button cases in `tests/click_lock_fit.mjs` | post-merge |
| O5 A click-only action that is refused because the key is locked says so and points to the restart | `tests/click_lock_fit.mjs`: with the bar up, `CLICKKEY.hdr()` shows the chip line and flashes the bar; `grep -c "CLICKKEY.hdr()" app/static/index.html` shows every click-only sender still uses it | pre-merge |

## Steps

1. `app/server.py`: the flag, the event, the route. Tests first.
   - New `tests/test_click_lock.py`, with the real request handler as `tests/test_agent_approvals.py` builds
     it (its `post` helper and `reset_click`, 44-66), `BUS.pub` recorded, and for every test
     `subprocess.Popen` on the server module replaced by a recorder and `_launcher` patched to a made-up
     path. Cases:
     - Two key requests: the second answers 403; the bus got `{"t": "click_locked"}` and no `note`;
       `state_info()["click_locked"]` is true; before the second request it is false.
     - Locked, full token, no turn: `/api/restart` answers `{"ok": True, "restart": True}`; the recorder saw
       exactly one call, `[<made-up path>, "restart"]`, with `start_new_session=True`.
     - The environment of that call: with `Desk.instance` returning a path named `live` and the server's
       environment holding `HYPRLAND_INSTANCE_SIGNATURE=stale`, the call's `env` has `live`; with
       `Desk.instance` returning `None`, it has `stale`; `os.environ` itself is unchanged.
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
     - `state_info()`: add `"click_locked": CLICK["spoiled"]` next to `"busy"` (13559).
     - New branch `if p == "/api/restart":` next to `/api/click-key`, as in decisions 4 and 5. Read the body
       as the neighbours do. Check `CLICK["spoiled"]` under `CLICK_LOCK`.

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
   - Tests use `nixi_env` and a throwaway HOME, never the real one.
   Skills: none

2. `app/static/index.html`: the flag, the notice, the button, the pointer. Tests first.
   - New `tests/test_click_lock_fit.py`, a copy of `tests/test_mail_fit.py`'s start-up (its own server in a
     throwaway home, headless Chromium with the GPU off), running new `tests/click_lock_fit.mjs`, built like
     `tests/agent_approve_fit.mjs` 1-30. Before the first navigation, a script added with
     `Page.addScriptToEvaluateOnNewDocument` wraps `fetch` so that `/api/restart` never reaches the server:
     it records the body and answers from a queue. Cases:
     - **Reload:** navigate, then navigate again. The second load's own key request gets the server's real 403. The bar
       is visible, its text names approvals, grants and sign-in, phone, WhatsApp and mail, and it holds a
       button "Restart Nixi". Eight seconds later it is still visible (the chip's longest life is 6.5 s).
     - **State:** navigate once more with the wrapper also answering `/api/click-key` with a made-up key, so
       this load does not set the flag by itself. The bar appears from the server's real state.
     - **Event:** on such a load with `/api/state` also answered without the flag, hand `{t:'click_locked'}`
       to the page's event function (the one that holds the `stop_all` line, 3659). The bar appears.
     - **Pointer:** with the bar up, `CLICKKEY.hdr()` returns `{}`, the chip reads "Clicks are off until Nixi
       restarts", and the bar has its flash class.
     - **Button:** queue `409 {"busy":true}` then `{"ok":true,"restart":true}`. A real mouse click posts
       `{}` once and the button reads "Stop the task and restart". A second real click posts
       `{"confirm":true}` and the bar reads "Restarting Nixi…". A scripted `click()` posts nothing.
     - **Failed restart:** queue `{"ok":true,"restart":false}`: the bar shows the terminal command.
   - Red run on origin/main: the reload case fails because no bar exists.
   - Code:
     - `let clickLocked=false`, `function lockShow()` (sets the flag, builds the bar once, after `#chip`,
       1077) and `function lockNudge()` (chip line with `tick(…, true)`, flash class on the bar).
     - `CLICKKEY` (1397-1399): when the key request is not `ok`, call `lockShow()`. `hdr` becomes
       `()=>{ if(clickLocked) lockNudge(); return k?{'X-Nixi-Click':k}:{}; }`.
     - The event function: `if(ev.t==='click_locked'){ lockShow(); return; }` next to the `stop_all` line
       (3659).
     - `showInfo()` (6949): `if(info.click_locked) lockShow();`. Both state paths call it (6659, 6953).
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
   - `hdr()` must stay free of side effects when not locked.
   - Check each of the click-only senders (4193, 4208, 4216, 4238, 4389, 4819, 5064, 5072, 5133, 5144, and
     mail's from 266) calls `hdr()` at click time and not once at load; 5064 builds an options object, so
     read its function.
   - Headless Chromium with the GPU off only; never a GPU Chrome preview on the owner's desktop.
   - The bar's text is English in the page, like the mail card's messages.
   Skills: none

3. `docs/GUIDE.md`: after the "Click only" bullet (534-535), add what the notice means, that a page reload or
   a second page causes it, that Restart Nixi ends a running task after asking, and that it starts the
   installed build.
   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_docs_names.py`.
   Deps: 1, 2
   Traps: none
   Skills: none

## Post-merge

1. O4, on p620 after the deploy, with Nixi restarted on the live Hypr signature: reload Nixi's page (or end
   its renderer). The bar appears. Click Restart Nixi. Nixi comes back without the bar; approve a Codex
   command with a click. Tick O4 on the issue with what was seen.
2. The same once while a task runs: the button asks first, and the task is stopped.
3. Note on the issue how the server was started for the check (Hyprland start-up line, or a `systemd-run`
   test unit). Under a test unit the restart switches to the installed build.
4. Comment `@codex review` on the PR when it is opened.

## Tests

`nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py --exclude test_accessories_fit.py --exclude test_new_character_fit.py`:
all pass.

## Rollback

Revert the commits in reverse order. The lock itself was not changed, so a revert only brings back the short
note and removes the button. No setting or stored data changes.

Before each commit run `git status`; never `git add -A`. Run `graphify update .` after the code steps.

## Deviations

None yet.

## Evidence

None yet.

## Review triage

None yet.
