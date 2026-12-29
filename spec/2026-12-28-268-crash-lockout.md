---
status: approved
issue: 268
intent: intent/2026-12-28-268-crash-lockout.md
---

# Spec: after a page crash, say what is locked and offer a restart

Line numbers are `app/server.py`, `app/static/index.html`, `app/window.py` and `bin/nixi-companion` on
origin/main.

## Design

The lock itself does not change. A second request for the click key still locks it for the rest of the run
(`app/server.py` 13779-13791), and `click_ok()` (96-98) still refuses everything after that. No unlock is
added. What changes is what the page is told and one new action.

### 1. The page learns that the key is locked: three signals, one flag

The page keeps one flag, `clickLocked`. It is set by any of:

- **The page's own key request.** `CLICKKEY` (`app/static/index.html` 1398) ignores a failed request today.
  A 403 there now sets the flag. This covers the reloaded page itself, with no race against other requests,
  and every page that loads later (O2).
- **An event.** The server's note at 13789 is replaced by `BUS.pub(t="click_locked")`. A page that was
  already open (a second tab in the browser fallback) sets the flag at once.
- **The page state.** `state_info()` (13482) gains `"click_locked": CLICK["spoiled"]`, next to `"busy"`
  (13559). It is one boolean read without `CLICK_LOCK`, so `state_info()` stays lock-free (#255). Any state
  refresh sets the flag if an event was missed.

The flag is never cleared in the page. Only a restart clears it.

### 2. The notice

A fixed bar in the page, shown while `clickLocked` is set. It does not time out and has no close button. Text
(the owner's wording):

> Actions that need your click are off until Nixi restarts: approvals, grants and sign-in, phone, WhatsApp and
> mail. This happens after the page reloads or when something else asks for Nixi's click key.

Next to it, one button: **Restart Nixi**. The old 3.4-second chip note is gone.

### 3. Refused clicks point to the notice

Every click-only request goes through `post()` (`app/static/index.html` 1388-1389) with the key header. One
addition there: a 403 while `clickLocked` is set shows the chip "Clicks are off until Nixi restarts" and
flashes the bar. Each card keeps its own message ("Message was not sent." and so on), which is still true.
One place, no change to the ten call sites (4193-5144). Mail's `need_click` answer from 266 is a 403 too, so
it is covered.

### 4. The restart action

New route `POST /api/restart`:

- **Full token only.** It is not added to `TOOL_PATHS` (101), so the tool token gets the usual 403.
- **No click key**, because the key is what is locked.
- **Only while locked.** If `CLICK["spoiled"]` is false it answers 409. The action gives no new power when
  nothing is wrong.
- **A running turn.** If the turn lock is taken and the body has no `"confirm": true`, it answers
  `409 {"busy": true}`. The page then changes the button to **Stop the task and restart**, and the second
  click sends `confirm`. With `confirm`, the server calls `stop_all(announce=False)` (13040) first, so the
  agent is stopped and not left running without Nixi.
- **Then** it starts the existing launcher exactly as the settings reset does (14041-14042):
  `subprocess.Popen([_launcher(), "restart"], start_new_session=True, …)`, and answers
  `{"ok": true, "restart": true}`, or `"restart": false` when the launcher could not be started.

The page shows "Restarting Nixi…". If the same page is still there after 15 seconds, or `restart` was false,
it shows: "That didn't work. Run `nixi-companion restart` in a terminal."

Nothing restarts by itself. `app/window.py` keeps reloading the page after a renderer crash (447-448); the
reloaded page shows the notice. So a renderer that keeps crashing cannot restart Nixi in a loop.

### 5. What the launcher does on restart (read in `bin/nixi-companion`)

- `restart` runs `stop; quitwin; sleep 0.6` (324). `stop` is `pkill -f` on the server's command line (300-301);
  `quitwin` does the same for the window and the browser fallback (304-305).
- It then starts a new server with `setsid -f` when none answers (332-336), treats `restart` as `show` (341),
  and starts the window (368-411).
- The new server has a new token and a new click key. The new window loads a new page, which claims the key.
  The lock is gone (O4).
- The launcher is started by the server in its own session (`start_new_session=True`), and `pkill` matches
  only the Python server and window, so the launcher is not killed by its own `stop`.

### 6. Where the restart works, and where it may not

- **Started from Hyprland's start-up line or the desktop autostart file** (what `sync_autostart()` writes,
  739-760, and what this host's `~/.config/hypr/nixi-companion-binds.lua` does): the server is not a systemd
  service. The path above applies as read. This is the same path the settings reset uses today.
- **Nix package:** the wrapper sets `NIXI_COMPANION_PYTHON` and `NIXI_COMPANION_APP` and puts `procps` and
  `util-linux` on the launcher's PATH (`nix/package.nix` 102-119), so `pkill`, `setsid` and `flock` are there.
  `_launcher()` (6561-6562) finds `nixi-companion` on the server's PATH. On this host that is
  `/etc/profiles/per-user/…/bin/nixi-companion`, the installed build.
- **A test build started with `systemd-run --user … nixi-companion restart`** (how this host's server runs
  right now: a transient unit, `Type=forking`, `KillMode=control-group`, `RemainAfterExit=no`): the launcher
  that the server starts lives in the same unit. The unit stays up while any process is in it, and the
  launcher is alive between the kill and the new start, so the restart should work. Two things follow: the
  restart switches to the **installed** build, not the test build, and the new server stays in the old unit.
- **A systemd service whose main process is the server** (`nixi-companion server`, 329): killing the server
  ends the unit, and systemd then kills the launcher too. The restart would fail unless the unit has
  `Restart=`. No such unit exists in this repository. The 15-second fallback message covers it.

Could not confirm, because nothing was run: that the restart completes under the transient unit; what the
Home Manager module in `nixi-nixarchy` starts; and the browser fallback path (437-446).

### 7. Docs

`docs/GUIDE.md`: what the notice means, that a page reload causes it, and that Restart Nixi ends a running
task.

## Decisions

The owner accepted both recommendations on 2026-12-28.

1. **Stale Hyprland signature.** The launcher gets a copy of the server's environment (14041), so a stale
   `HYPRLAND_INSTANCE_SIGNATURE` survives the restart. Recommendation: set it from `Desk.instance()` in the
   copy, one line. It also ends the "every picture refused" state from 265.
2. **Which build restarts.** `_launcher()` takes the first `nixi-companion` on PATH. Recommendation: leave it;
   the settings reset and the updater behave the same.

## Alternatives rejected

- **Restart by itself after a crash:** ends a running task without asking, and can loop.
- **Hand the key out again after a crash:** the server cannot tell a crashed page from another program.
- **Only the state flag:** the reloading page may read the state before its own key request locks the key.
- **Only the event:** a page that is not listening yet misses it. That is today's bug.
- **Change each card's refusal text:** ten call sites and three languages for the same sentence.
- **Require the click key for the restart:** it is the thing that is locked.
- **Let the window restart Nixi (`app/window.py`):** `quitwin` kills the window while it runs the launcher.

## Risks

- Anything holding the window's token can restart Nixi while the key is locked. It can already do so through
  the settings reset.
- `stop_all()` before the restart revokes grants and ai-mirror control. They would be lost with the server
  anyway.
- Without 267, a direct-mode agent that ignores SIGTERM keeps running after the restart, unattended. That is
  also true for `nixi-companion restart` today.
- The notice names mail. If 268 lands before 266, that word is early. The owner chose 266 first.

## Verification

- O1: `tests/test_agent_approvals.py` click-key tests (160-169) pass unchanged; new test: after a lock,
  `/api/click-key` and `/api/restart` never return a key, and `click_ok()` stays false.
- O2: server test: after a second key request, `state_info()["click_locked"]` is true and the bus got
  `click_locked`, not the old note. Page test (new `tests/click_lock_fit.mjs`, in the style of
  `tests/agent_approve_fit.mjs`): a 403 on the key request shows the bar; it is still there after ten seconds;
  the event and the state flag each show it too.
- O3: the page test reads the bar's text: the five groups are named, and "Agent approvals are off" is gone
  from `app/server.py`.
- O4: server test with `subprocess.Popen` mocked: the full token while locked starts `[launcher, "restart"]`
  once; the tool token gets 403; not locked gets 409; a taken turn lock gets `409 {"busy": true}` and no
  launcher; with `confirm`, `stop_all` is called before the launcher. Post-merge on p620: reload the page,
  click Restart Nixi, then approve a Codex command.
- O5: page test: with the bar up, a click-only post answered 403 shows the chip line and flashes the bar.

Each server test has a red run against origin/main.
