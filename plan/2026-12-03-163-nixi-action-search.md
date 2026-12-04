---
status: approved
issue: 163
spec: spec/2026-12-03-163-nixi-action-search.md
coders:
  3: codex # Independent of the type-box changes once the fixed dispatch contract is set
tiers:
  1: "standard — establish repeatable desktop and latency baselines on both machines"
  2: "standard — local input and accessibility changes covered by the browser harness"
  3: "heavy — native startup and mixed-version dispatch require a cold-path regression check"
  4: "heavy — fleet menu data must match the packaged companion throughout rollout"
  5: "standard — document and verify the two existing desktop entry points"
reviewers:
  - claude (plan) # Review workflow coverage and whether each check can run
  - claude (diff) # Review the Codex implementation and fleet wiring independently
files:
  - plan/2026-12-03-163-nixi-action-search.md
  - app/static/index.html
  - app/window.py
  - app/desktop-actions-v1
  - bin/nixi-companion
  - tests/test_action_search.py
  - tests/action_search.mjs
  - tests/test_action_launcher.py
  - docs/GUIDE.md
  - "nixos_config:hosts/common/nixos/omarchy-nixi-companion.nix"
  - "nixos_config:flake.lock"
dependencies:
  - "nixos_config:flake.lock"
---

# Plan: Make existing Nixi desktop actions searchable

Search existing Settings, History and Voice Mute Toggle actions from the
companion's type box and Omarchy menu. Both paths require explicit selection
and call the same companion handlers. The target on p620 and razer is two
deliberate actions from an open search surface and at most 200 ms warm p95.

| Fixed ID | Label | Search terms | In-app shortcut | Handler |
| --- | --- | --- | --- | --- |
| settings | Nixi Settings | settings, preferences | Ctrl+, | `/settings` |
| history | Nixi History | history, past chats | Ctrl+H | `/history` |
| mute | Nixi Voice Mute Toggle | mute, unmute, silence | Ctrl+M | `/mute` |

## Steps

1. Record the current desktop workflow before editing source. On p620 and
   razer, identify the installed companion and shell revisions and enabled
   menu. Using the ai-mirror skill, agree where to run the interactive
   baseline before driving a desktop. Use the same host, shell and display
   setup for the before and after measurements. Record steps for each action
   from each open search surface, including existing shortcuts and exact slash
   commands. Record an absent row as unavailable rather than assigning it a
   latency. Use `wtype` to inject the last key and `grim -g` to sample the
   results area in the authorized desktop. A temporary Python harness timestamps
   immediately before injection and at completion of the first capture showing
   the row, using `time.monotonic_ns()`. Report this upper bound and capture
   interval. Calibrate on a visible search result per surface per host before
   recording measurements. If the capture interval obscures the threshold,
   validate a faster capture method before using the results to decide rollout.
   Include all six action/surface pairs per host and separate cold-start notes.
   Deps: none.
   Traps: Keep timings and recordings free of real prompts, clipboard contents
   and approval payloads. Use isolated fixture conversations. Avoid altering
   the owner's live settings or mute state.

2. Add slash suggestions in `app/static/index.html:1200` and
   `:4249` using the fixed table and existing controls. A bare slash shows an
   unselected list. Nonempty text selects the best available match, with exact
   matches ranked before prefix or alias matches. Keep focus in the text input
   and expose the list and active option. Arrows move selection, Enter selects,
   a row click selects that row, and Escape dismisses suggestions first. With
   no selection, keep the original submit path. Keep plain text, existing
   slash commands and their arguments, voice, and attachments working. Call
   the existing `slash` handlers for an explicit local selection. Preserve an
   attached item for the next normal send. Include the visible rows in the
   click-through input region at `:5491`. While a permission or password card
   is up, explain why a local action is unavailable and leave the card's
   existing inputs and confirmation behavior in charge.
   Add the page-side `nixiCmd` case at `:5446` for the same fixed IDs,
   encoded as `action:settings`, `action:history` and `action:mute`. Recheck
   availability there before dispatch and use the existing feedback chip on
   failure. At `:5440`, let the native action show suppress listen-on-show,
   including any already queued show timer, while normal shows retain it.
   Cover both entry paths with `tests/test_action_search.py` and
   `tests/action_search.mjs` using the existing test browser helper and an
   isolated server. Run `python3 -B tests/test_action_search.py` with Node and
   Chromium present. Run the new tests against base source `ba5a8be` in a
   temporary worktree to capture the red check, then against the candidate.
   Check plain prompts, existing slash commands with arguments, spoken input,
   exact-before-prefix ranking, no match, Escape, keyboard, mouse, IME
   composition, list and active-option ARIA, card priority, browser mode and
   attachments. Assert one handler and no agent call on selection. With
   `listen_on_show=true`, verify normal show can start recording and action
   show cannot.
   Deps: 1.
   Traps: Preserve existing Escape, IME composition, keyboard shortcuts and
   outside-click behavior. Layout and hit regions must also work in the bar
   notch. Leave permission and password handlers intact.

3. In `bin/nixi-companion:253` and `app/window.py:1024`, `:1498`,
   `:1580`, and `:1643`, support the three fixed native action commands.
   `nixi-companion action --available` checks native capability before creating
   state, looking up the port, or starting the server or window. It exits
   nonzero with the browser override or missing native prerequisites. Reject
   unknown IDs before startup. Add an empty `app/desktop-actions-v1` marker,
   included by the existing package and installer app-directory copies. The
   menu checks it before invoking the CLI, since older launchers can start
   the server on unknown commands. Reuse the native launcher and socket with
   the contract in step 2. Require a bounded acknowledgement for actions and
   report an actionable failure if an old or unresponsive window ignores the
   command. Avoid retrying a potentially accepted toggle. Dispatch cold
   actions once when the page is ready, and pass the action show flag from
   step 2 on the cold and hidden paths. Preserve show, listen, toggle and
   push-to-talk. Run `python3 -B tests/test_action_launcher.py` and
   `bash -n bin/nixi-companion`, with a red check against base `ba5a8be` for
   the early guard or socket acknowledgement. Exercise mixed-version, slow
   first load, hidden and stopped cases in step 5.
   Deps: 1.
   Traps: The existing first launch uses a timer, which is unsuitable as the
   sole readiness check for actions. Reuse the launcher lock and keep the
   fixed IDs out of the prompt and shell interpolation paths.

4. In the fleet's
   `hosts/common/nixos/omarchy-nixi-companion.nix:9`, add a Nixi companion
   group and the three rows via `programs.nixarchy.menu.extraEntries`. Give
   rows stable IDs, the aliases above, and descriptions that identify the
   shortcuts as in-app. For the menu's `when` guard, resolve the launcher with
   `command -v` and `readlink -f`, check the marker in that Nix package's
   `share/nixi-companion/app`, then invoke that launcher's `action --available`.
   Use fixed IDs and recheck capability at dispatch. Keep menu entries in
   declarative defaults and let the user extension file keep its current
   precedence. In an isolated, stopped old companion profile, capture the
   raw availability command starting the old server as the red check. Then
   verify the guarded rows stay hidden without starting anything or creating
   state. Time the guarded check separately. The coordinated fleet PR bumps
   only the companion input in `flake.lock` and adds the shared module rows. Verify
   generated menu data and the package pin, run `just validate` and
   `just test-host p620` and `just test-host razer` from the fleet repo,
   and confirm through evaluation that p510 does not gain companion rows.
   Link #163 and this approved plan from the fleet PR.
   Deps: 2, 3.
   Traps: The fleet's companion input is followed by Nixarchy. Check the
   menu and the executable from the same candidate closure, and keep the
   companion rows distinct from the existing Nixi chat row.

5. Add the slash usage and a stock Omarchy user-extension example to
   `docs/GUIDE.md:16` and its Linux desktop section. Document native
   availability and the three existing shortcuts. Use the same IDs and
   marker-first guard at the documented installation's app path. Test stock
   Omarchy search and group navigation and the Nixarchy palette using the
   candidate companion and rows. On p620 and
   razer, repeat the six tasks and run ten warm samples per action on each
   surface. Count one query and one selection. Time from the final matching
   keystroke to the first frame showing the row with the calibrated method
   from step 1. Rotate actions and record per-host/surface nearest-rank p95
   for the 30 samples with the companion and shell revisions. Run the mute
   tasks in the isolated companion. Record cold launch
   separately. Verify exact dispatch once on warm, hidden and stopped
   windows, no recording on action launch with `listen_on_show=true`, visible
   click-through targets, no duplicates after shell reload, and menu
   exclusion if the guard fails.
   Run `nix develop .#ci -c python3 -B .github/ci/run_tests.py` and record
   actual skips.
   Verify with both the source candidate and the packaged candidate before
   recommending fleet activation.
   Deps: 2, 3, 4 (candidate rows and package).
   Traps: Reuse browser tests for deterministic state, then use the native
   Wayland/WebKit shell for input regions, focus, startup and timing. Treat
   an unavailable measurement as missing evidence. A missed target needs
   investigation before the rollout decision.

## Post-merge

1. Merge the reviewed companion PR first, then verify that the companion
   revision in the reviewed fleet PR is its merge revision and re-run affected
   checks on the exact fleet candidate. Merge the fleet PR after its checks.
2. Once deployment is authorized, use the fleet's normal locked rollout on
   p620 and razer. Verify each running system and native window revision,
   menu rows and ability to dispatch. Coordinate with active host jobs and
   preserve dirty checkouts.

## Tests

Use the checks listed with each step. The acceptance result is three local
actions from each surface, one execution per selection, preserved existing
input workflows, and compliant warm search timing on both target desktops.
Keep confirmation checks and timing results with the PR evidence.

## Rollback

Revert the fleet menu change and companion pin together, then switch to the
previous generation if a deployed menu or action regresses. The change stores
no new user settings and needs no migration. The capability guard hides
the rows if the old package is selected during rollback.

## Deviations

- The CI follow-up keeps the preexisting picker actions in their original
  order and restores the launcher's initial selection. The bare slash still
  opens without a selection. The existing approval fixture now navigates
  from that unselected state and scrolls an off-screen row before clicking.
  The Settings fixture explicitly supplies daylight for its clear-sky
  assertion. These fixture adjustments are in `tests/agent_approve_fit.mjs`
  and `tests/settings_fit.mjs`.

- Step 4 resolves the launcher from the companion user's declarative profile
  before checking the version marker. In the stock guest menu, Quickshell's
  subprocess PATH did not include the companion launcher even when a terminal's
  login shell could resolve it. The profile path comes from Home Manager.
- Step 4 puts the in-app shortcut in the displayed row label as well as the
  searchable description. Stock Omarchy displays the menu path as secondary
  text and leaves the description out of the visible row.
- Step 3 checks the graphical environment directly for the Nix package's
  read-only probe. The packaged closure provides GTK/WebKit, so the fuller
  GTK probe runs on selection. Source and standalone installs still probe
  their local GTK/WebKit dependencies.
- Step 5 runs the two CI jobs' test selections and deadlines. The first
  all-files run used the runner's 300 s default and timed out on the slow
  accessory fixture before the configured 1,800 s job limit.
- Nixoarchy Snowflake #162 merged during implementation. Step 2 now extends
  its shared slash picker, including its attachment, focus and password-card
  paths. Step 3 uses the same native quiet-show argument and WebKit loading
  path. The three direct Omarchy actions retain their fixed IDs and take no
  additional selection inside Nixi. The generic Nixi Actions launcher and
  existing five choices remain available.

## Evidence

- 1: `nixi-actions-163 guest baseline on p620 and razer` → both used the installed companion store closure (1.9.0) with stock guest Omarchy 885482a at 1280×800/75 Hz. In the open type box, Settings, History and Voice Mute Toggle each had a working exact slash command and no suggestion list. In the open menu, all three Nixi action searches returned “No matches”. There is no pre-change action-row latency to compare.
- 1: `wtype + grim timed controls` → captured Terminal in the menu and Settings from the companion shortcut on both hosts. First legible capture upper bounds were 338/517 ms on p620 and 426/601 ms on razer. Individual captures took 61–170 ms. These controls show the harness can see both outcomes, but its capture interval is too wide to use a value over 200 ms as proof of a regression. Use faster sampling in step 5 before classifying a result near the target. The baseline menu had no action launch to time cold; launch of the old native companion was exercised separately.
- 2: `python3 -B tests/test_action_search.py` → failed on base ba5a8be because a bare slash showed no suggestions, then passed on the candidate with Chromium.
- 3 red: `python3 -B tests/test_action_launcher.py Launcher.test_early_guard` against ba5a8be → old launcher created the companion state directory before rejecting the probe.
- 3: `python3 -B tests/test_action_launcher.py` → four tests passed, including old or unresponsive socket handling and once-only dispatch after slow page load.
- 3: `bash -n bin/nixi-companion` → passed.
- 4 red: `nixi-companion action --available` in the stopped old p620 guest → exited 2 but started the server. The test observed connection refused before and HTTP success afterward.
- 4: `nix eval --json .#nixosConfigurations --apply …` → the Nixi companion group and three action rows appeared on p620 and razer. p510 evaluated to an empty selection.
- 4: `nix flake check --no-write-lock-file --override-input nixi-companion path:…` → all five fleet checks passed with the local companion candidate.
- 4: `just validate`, `just test-host p620` and `just test-host razer` → passed with fleet candidate e396609c9, which pins the integrated companion code. The visible-shortcut label follow-up is in fleet commit 88ea46ed5.
- 4: `nixi-companion action --available` through the declarative menu guard → the old marker guard left the server stopped. The packaged candidate guard returned in 97 ms on p620 and 93 ms on razer in the guest test and left the server stopped.
- 5: `python3 -B tests/test_action_search.py`, `python3 -B tests/test_action_launcher.py`, `python3 -B tests/test_window_token.py` and `python3 -B tests/test_stage_actions.py` on the integrated source → 76 tests passed. The separate `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_stages_fit.py` repeat passed after an earlier parallel suite had one failure in that file. The parallel suite reported expected skips for the unconfigured bridge fixture and the host Python's WebKit bindings. Exact PR CI remains pending.
- 5: `packaged native desktop smoke, p620 and razer guests` → opened Settings cold and History from a hidden window, and observed voice feedback on a warm toggle. With wake word disabled and listen-on-show enabled, the scoped recorder process check found no recording during the cold launch. The combined picker showed the three new actions and their shortcuts while preserving the existing choices. A keyboard History selection and a stock menu click on razer opened their corresponding panels.
- 5: `wtype + wf-recorder, stock Omarchy 885482a, 30 samples per guest` → p95 upper bounds of 218.90 ms on p620 and 244.78 ms on razer from the final key to the first legible result. These exceed the 200 ms target. The bounds include guest input and capture overhead.
- 5: `wtype + wf-recorder, companion shared picker, 30 attempted queries per guest` → p620 displayed all 30 labels within the acquisition window, with 606.75 ms p95 from the start of complete query replacement to the legible result. On razer, 28 of 30 labels were captured. The two missing trials still showed partially applied virtual input when acquisition ended. This measurement includes text injection and does not establish final-key latency.
- 5: `Nixarchy palette visual smoke in the p620 guest` → the optional palette enabled, but rendered black with undefined theme-color properties in its QML log. Stock Omarchy search and the group rendered correctly. Alternate-palette desktop verification remains open.

## Review triage

- claude-plan r1: 9 findings
- claude-plan r1 F1 [blocker] The latency check named no Wayland input and capture tools => fixed (steps 1 and 5 name tools, their timing bound, and calibration)
- claude-plan r1 F2 [blocker] Browser checks omitted spec acceptance cases => fixed (step 2 lists the input and accessibility assertions)
- claude-plan r1 F3 [blocker] The microphone check never enabled listen-on-show => fixed (steps 2, 3 and 5 specify a show flag and an enabled-state test)
- claude-plan r1 F4 Probing an old launcher can start the server => fixed (steps 3 to 5 require the package marker before CLI probing)
- claude-plan r1 F5 Capability checks could look up the port and delay search => fixed (steps 3 and 4 require early exit and guard timing)
- claude-plan r1 F6 An old live window can ignore native actions => fixed (step 3 adds acknowledgement and post-merge verifies running window revision)
- claude-plan r1 F7 Mute tests can change live settings => fixed (steps 1 and 5 use an isolated companion)
- claude-plan r1 F8 After-change timing lacked build and shell versions => fixed (step 5 records them)
- claude-plan r1 F9 The red check lacked a concrete source revision => fixed (step 2 names the base)
- claude-diff r1: 5 findings
- claude-diff r1 F1 [blocker] The draft lacked fleet and desktop evidence => fixed (added builds, host scope, guarded and live guest checks, timing results, and the remaining verification gaps)
- claude-diff r1 F2 GTK availability probes add noticeable overhead => fixed (d61b32e checks the packaged display environment before GTK is needed)
- claude-diff r1 F3 A stale socket blocks a cold launch => fixed (d61b32e requires a live window before taking the warm launch path)
- claude-diff r1 F4 An acknowledgement timeout can precede late dispatch => fixed (d61b32e tells the user to check the window before retrying)
- claude-diff r1 F5 Settings and History icons appeared empty in the review copy => rejected: both glyphs rendered in the guest group and search screenshots
