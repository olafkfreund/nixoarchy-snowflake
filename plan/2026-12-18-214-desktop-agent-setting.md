---
status: draft
issue: 214
coders:
  1: codex   # owner asked for Codex and agy (2026-12-18); another provider named
  2: agy     # owner asked for Codex and agy; independent: the page tests stub /api, so they pass without step 1
  3: agy     # same; docs only
tiers:
  1: "standard — new bridge event fields and a setting endpoint that forwards a validated list; the bridge is the gate"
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
- **Risks.**
  - Version skew: an old bridge sends no `desktopAgents`, so `None` hides the section (O3).
  - Starting the bridge only to show Settings would be wrong. The section uses the last `ready` value, and before
    any bridge has run it stays hidden.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 Settings shows one switch per installed agent, hidden when none, no Omarchy before A3 | tests/test_desktop_agents_fit.py page cases; desk check on p620 | pre-merge |
| O2 a switch sends the message and shows the bridge's answer, surviving a restart | tests/test_desktop_agents.py fake-bridge round trip | pre-merge |
| O3 an old bridge leaves the section hidden | tests/test_desktop_agents.py ready without desktopAgents | pre-merge |

## Steps

1. `app/server.py`:
   - **Capture.** Where the bridge's `ready` is read (`:7910-7913`, beside `self.images`), keep
     `self.desktop_agents`: a dict `{installed, enabled}` filtered to the enum, or `None` when absent or malformed.
     Refresh it on the bridge's `settings` events and on the `desktopAgents` ack, in the event loop beside `ack` and
     `diagnostic` (`:8325-8375`).
   - **State.** `state_info()` (`:11960`) exposes `desktop_agents` (`None` or the dict).
   - **Endpoint.** Add `bridge_desktop_agents(enabled)`, modelled on `bridge_trust` (`:11464-11480`): send, wait for
     the ack with the same 10 s timer, and return the ack's `desktopAgents`. The settings endpoint (`:12598`, beside
     `camera`) accepts `"desktop_agents"` only as a JSON list of enum strings, and otherwise returns 400. It never
     starts the bridge for this when none is running: it returns 409 "Nixi isn't running".
   - **Tests.** New `tests/test_desktop_agents.py`, using `nixi_env` and the fake-bridge pattern of
     `tests/test_bridge.py`:
     - ready with and without `desktopAgents`;
     - a malformed field gives `None`;
     - the endpoint sends the message and returns the ack's value;
     - bad bodies (a string, an unknown name, `"false"`) are rejected;
     - a `settings` event updates `state_info`.

   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py --include test_desktop_agents.py`.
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
   - On toggle (as `setSetting` at `:6429`), POST `{desktop_agents: [...]}`. Set the switch from the response's
     `desktop_agents`. On an error, revert the switch and show the message.
   - New `tests/desktop_agents_fit.mjs` and its runner `tests/test_desktop_agents_fit.py`, patterned on
     `camera_fit.mjs` and `test_camera_fit.py`, stubbing `/api` responses:
     - hidden for `null` and for `installed: []`;
     - one switch for `["ai-mirror"]`;
     - no Omarchy switch when `installed` has `omarchy`;
     - a toggle posts the list;
     - an error reverts the switch.

   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py --include test_desktop_agents_fit.py`.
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

- The two `run_tests.py --include` commands above pass.
- `nix develop .#ci -c python3 -B .github/ci/run_tests.py --include test_settings_fit.py` still passes.
- The full suite runs through the CI runner (README "Working on it"). No plugin sandbox change, so the plugin sandbox
  tests are not needed.

## Rollback

Revert the merge commit. The bridge keeps the stored choice, and the old companion never shows it.

## Deviations

None yet.

## Evidence

## Review triage
