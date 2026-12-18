---
status: approved
issue: 214
spec: https://github.com/olafkfreund/nixi-nixarchy/blob/feat/249-desktop-agent-setting/spec/2026-12-18-249-desktop-agent-setting.md   # approved intent and spec for both halves live in nixi-nixarchy (#249)
coders:
  1: codex   # owner asked for Codex and agy (2026-12-18); another provider named
  2: agy     # owner asked for Codex and agy; independent: the page tests stub /api, so they pass without step 1
  3: agy     # same; docs only
tiers:
  1: "heavy — concurrency: takes ST.lock and reads the bridge's stdout for an ack, as bridge_trust does; a wrong timeout or reader can hang or kill a live bridge"
  2: "standard — a Settings section and switch with a page fit test"
  3: "light — GUIDE and README text only"
reviewers:
  - codex (plan)    # agent-team default plan reviewer
  - claude (diff)   # agent-team diff reviewer: Codex and agy implement, so a third provider reviews
files:
  - plan/2026-12-18-214-desktop-agent-setting.md
  - app/server.py
  - app/static/index.html
  - tests/test_desktop_agents.py       # new
  - tests/desktop_agents_fit.mjs       # new: page checks (pattern: tests/camera_fit.mjs)
  - tests/test_desktop_agents_fit.py   # new: runs the .mjs (pattern: tests/test_camera_fit.py)
  - docs/GUIDE.md
  - README.md
dependencies: []
---

# Plan: Settings → Desktop agent (companion half of A2)

## Why

Roadmap A2: the owner chose (2026-12-16) that ai-mirror and Omarchy can both be enabled, with Claude picking per
task. The approved intent and spec live in nixi-nixarchy (#249, branch `feat/249-desktop-agent-setting`:
`intent/` and `spec/2026-12-18-249-desktop-agent-setting.md`). The bridge now stores and enforces the choice. The
companion needs the switch. Today Nixi mode has no way to turn ai-mirror off without a rebuild.

## Proposed outcome

- **O1.** In Nixi mode, Settings → Desktop agent shows one switch for each installed desktop agent the bridge
  reports. The section is hidden when there are none, and there is no Omarchy switch before A3.
- **O2.** Turning a switch sends the bridge's `desktopAgents` message. Settings then shows what the bridge's ack or
  `settings` event says, not what the page asked for, and the choice survives a companion restart.
- **O3.** A bridge too old to report `desktopAgents` leaves the section hidden and changes nothing else.

## Design

These decisions come from the approved nixi-nixarchy spec:

- **The bridge's shapes.**
  - `ready` and `settings` events carry `desktopAgents: { installed: [...], enabled: [...] }`.
  - The companion sends `{ "type": "desktopAgents", "enabled": [...] }`.
  - The bridge acks with `{ type: "ack", of: "desktopAgents", ok, desktopAgents }`.
  - Names are the closed enum `ai-mirror`, `omarchy`.
- **Where the state lives.** The bridge keeps it, in `nixi.json`. The companion stores nothing of its own:
  `config.json` gets no new key, so a restart replays the bridge's `ready` (O2).
- **No Omarchy switch** until A3 (#250). The page renders only `ai-mirror` from `installed`.
- **When it applies.** The switch reads "Applies to your next conversation"; a running session keeps its tools.
- **Rejected:**
  - a `config.json` key, the `camera` pattern: a second copy that can drift, and the bridge is the gate;
  - reading `nixi.json` directly: the bridge is the only writer, and it reports the resolved value.
- **Who reads the bridge's stdout** (codex r1 F1). The companion has no idle reader. stdout belongs to the turn's
  reader (`app/server.py:8319-8366`) or, while it holds `ST.lock`, to `bridge_trust`.
  - The endpoint takes `ST.lock` nonblocking, exactly as `/mechanic` does (`:13190-13191`). While a turn runs it
    returns 409 "still working on the last one".
  - Holding the lock, it reads until the `desktopAgents` ack. The ack carries the resolved value, so it does not
    wait for the `settings` event that follows.
  - The next turn's reader handles any later `settings` event, and a file edit made while idle, by updating
    `desktop_agents`. Idle file edits become visible at the next turn or the next ready, which is accepted.
- **Bounded, and nothing sent to an old bridge** (codex r1 F2).
  - Send only when the live bridge's last `ready` carried `desktopAgents`. Otherwise return 409 "update Nixi" and
    send nothing, so an old bridge is never killed by a timeout for a message it ignores.
  - Start the 10 s timer before `send`. On timeout, EOF, `fatal` or a negative ack, release the lock and return an
    error. On timeout the bridge is closed, as `bridge_trust` does (`:11486-11487`). A capable bridge that does not
    ack in 10 s is stuck.
- **HTTP contract** (codex r1 F5).
  - `desktop_agents` must be the only key in the `/api/settings` body (route `:12509`). It is validated as a list of
    enum strings before any side effect, so `stages_off()` and the rest never run for it.
  - The response is the full `state_info()`, because `setSetting` (`index.html:6303-6315`) replaces the page state
    with the response.
- **Cache lifetime.** `desktop_agents` is set and cleared with `self.images` (`:7871`, `:7938`). A closed bridge
  gives `None`.
- **Risks.**
  - Version skew: an old bridge sends no `desktopAgents`, so `None` hides the section (O3).
  - Starting the bridge only to show Settings would be wrong. The section uses the last `ready` value, and before
    any bridge has run it stays hidden.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 Settings shows one switch per installed agent, hidden when none, no Omarchy before A3 | tests/test_desktop_agents_fit.py page cases (desk check on p620 is post-merge step 2) | pre-merge |
| O2 a switch sends the message and shows the bridge's answer, surviving a restart | tests/test_desktop_agents.py fake-bridge round trip | pre-merge |
| O3 an old bridge leaves the section hidden | tests/test_desktop_agents.py ready without desktopAgents | pre-merge |

## Steps

1. `app/server.py`:
   - **Capture.** Where the bridge's `ready` is read (`:7910-7913`, beside `self.images`; initialised and cleared
     with it at `:7871`, `:7938`), keep `self.desktop_agents`: a dict `{installed, enabled}` filtered to the enum,
     or `None` when absent or malformed. Refresh it on the `desktopAgents` ack, and on `settings` events in the
     turn's reader beside `ack` and `diagnostic` (`:8325-8375`).
   - **State.** `state_info()` (`:11960`) exposes `desktop_agents` (`None` or the dict).
   - **Endpoint.** Add `bridge_desktop_agents(enabled)`, modelled on `bridge_trust` (`:11464-11490`), with the
     Design's rules: lock taken nonblocking, capability check, timer started before `send`, and cleanup on every
     exit path.
     - In `/api/settings` (`:12509`), a body with `desktop_agents` must have no other key. The value is validated
       before any side effect: a list of strings, each in the enum, otherwise 400.
     - If no bridge is running, it returns 409 "Nixi isn't running" and never starts one.
     - On success it returns `state_info()`.
   - **Tests.** New `tests/test_desktop_agents.py`, using `nixi_env` and the fake-bridge pattern of
     `tests/test_bridge.py`:
     Use a controllable subprocess bridge, like the fixture at `tests/test_camera.py:437`; `test_bridge.py` needs a
     real bridge checkout and can skip.
     - `ready` with and without `desktopAgents`; a malformed field gives `None`.
     - The endpoint sends the message, and `state_info` follows the **ack**, even when the ack deliberately
       disagrees with the request.
     - A restart: recreate the companion against the same fixture, deliver `ready`, and the recovered state is the
       bridge's.
     - Bad bodies return 400 and send nothing: a string, an unknown name, `"false"`, nested or non-string elements,
       or an extra key.
     - With no bridge running: 409, and no bridge is started.
     - An old bridge (its `ready` has no `desktopAgents`) gets nothing written and is still alive.
     - A negative ack, a timeout and EOF each return an error, and the next request can take `ST.lock`.
     - A request while a turn holds the lock gets 409.
     - A `settings` event in a turn's reader updates `state_info`.

   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_desktop_agents.py`.
   Deps: none
   Traps:
   - Tests must not import `server` under the real HOME. Use `nixi_env` and a temp HOME; XDG_RUNTIME_DIR reaches the
     live voice lock (memory: new-test-servers-use-nixi-env).
   - Never run the whole suite with `unittest discover` (README).
   Skills: none

2. `app/static/index.html`:
   - Add a "Desktop agent" section in Settings near the camera switch (`:1160`). It renders from
     `info.desktop_agents` (init near `:6072`): one switch for `ai-mirror` when it is in `installed`, checked when it
     is in `enabled`. The section is hidden when the field is `null` or `installed` lacks `ai-mirror`. Below it:
     "Applies to your next conversation."
   - On toggle, POST `{desktop_agents: [...]}` through `setSetting` (defined at `:6303`; the camera call is at
     `:6429`). The response is the full state, so the switch follows `desktop_agents` from it. On a non-2xx response
     **and** on a rejected fetch, revert the switch and show the message.
   - New `tests/desktop_agents_fit.mjs` and its runner `tests/test_desktop_agents_fit.py`, patterned on
     `camera_fit.mjs` and `test_camera_fit.py`, stubbing `/api` responses:
     - hidden for `null` and for `installed: []`;
     - one switch for `["ai-mirror"]`;
     - no Omarchy switch when `installed` has `omarchy`;
     - a toggle posts the list;
     - the switch follows a response that disagrees with the click;
     - a non-2xx response reverts the switch, and so does a rejected fetch, tested separately.

   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_desktop_agents_fit.py`.
   Deps: none (stubbed API)
   Traps:
   - No Chrome or GPU previews; headless `--disable-gpu` only (memory: no-gpu-chrome-previews).
   - The settings fit test (`test_settings_fit.py`) must still pass. It was flaky once in CI; rerun before blaming
     the change.
   Skills: none

3. Docs:
   - `docs/GUIDE.md`: a short "Desktop agent" entry under Settings, covering the switch, the next-conversation rule
     and that the section appears only when ai-mirror is installed.
   - `README.md`: one line in the settings list.

   → verify by reading the rendered Markdown; there is no test.
   Deps: 1, 2
   Traps: none
   Skills: none

## Post-merge

1. Ship together with nixi-nixarchy #249 in one nixos_config bump. Deploying to p620 needs the owner's OK.
2. Desk check on p620: see the nixi-nixarchy plan's post-merge step 2.

## Tests

- The two `run_tests.py` commands above pass.
- `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_settings_fit.py` still passes.
- The full suite runs through the CI runner (README "Working on it"). No plugin sandbox change, so the plugin sandbox
  tests are not needed.

## Rollback

Revert the merge commit. The bridge keeps the stored choice, and the old companion never shows it.

## Deviations

None yet.

## Evidence

- 1: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_desktop_agents.py` → ok, run=11, skips=0; regression `run_tests.py test_bridge.py test_steer_bridge.py test_camera.py test_memory_bridge.py` → 4/4 files passed
- 1 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_desktop_agents.py` with HEAD's app/server.py → FAIL run=11 (bad bodies returned 200, state_info had no desktop_agents)
- 2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_desktop_agents_fit.py test_settings_fit.py test_desktop_agents.py` on the merged branch → 3/3 files passed
- O1: tests/test_desktop_agents_fit.py → ok (hidden for null and installed [], one ai-mirror switch, no Omarchy switch)
- O2: tests/test_desktop_agents.py → ok run=11 (the ack is authoritative and ready recovers it after a restart); end to end against the real #249 bridge: `NIXI_SRC=../nixi-nixarchy-249 run_tests.py test_bridge.py test_desktop_agents.py` → 2/2 passed
- O3: tests/test_desktop_agents.py → ok (an old bridge's ready without desktopAgents: state None, nothing sent, the bridge stays alive)
- 3: docs/GUIDE.md (Desktop agent section under Settings reference); README.md (one line after the trust walkthrough) — read back by the manager

## Review triage

- codex-plan r1: 6 findings
- codex-plan r1 F1 [blocker] no idle reader owns the bridge stdout; the ack and the settings event can be lost or stolen => fixed (Design: who reads the bridge's stdout; step 1 tests)
- codex-plan r1 F2 [blocker] the timer starts after send and an old bridge can be killed => fixed (Design: bounded, and nothing sent to an old bridge; step 1 tests)
- codex-plan r1 F3 [blocker] run_tests.py has no --include flag => fixed (positional patterns in every command)
- codex-plan r1 F4 O2 is not proven: no restart and the stub echoes the request => fixed (step 1 restart and disagreeing-ack tests; step 2 disagreeing response)
- codex-plan r1 F5 the HTTP contract is undecided (multi-key, side effects, envelope, fetch rejection) => fixed (Design: HTTP contract; steps 1 and 2)
- codex-plan r1 F6 the O1 desk check is placed pre-merge => fixed (Done when row 1)
- claude-diff r1: 4 findings
- claude-diff r1 F1 the switch is hidden until a bridge runs (the first message), and the docs did not say so => fixed (docs/GUIDE.md and README.md now say it appears after your first message)
- claude-diff r1 F2 an ok ack with a malformed desktopAgents hides the section => rejected: the bridge always sends {installed, enabled}, pinned by bridge/desktop-agents.test.js in #249; None is the safe reading
- claude-diff r1 F3 the error path closes whichever bridge is live, not p => rejected: the same pattern as bridge_trust; every bridge starter runs under ST.lock, which this function holds
- claude-diff r1 F4 reads p.desktop_agents_supported directly => rejected: only Bridge.start publishes a proc, and it sets the attribute first
