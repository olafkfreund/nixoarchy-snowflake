---
status: draft
issue: 163
spec: spec/2026-12-03-163-nixi-action-search.md
coders:
  3: codex # Independent of the type-box changes once the fixed dispatch contract is set
tiers:
  1: "standard — establish repeatable desktop and latency baselines on both machines"
  2: "standard — local input and accessibility changes covered by the browser harness"
  3: "standard — native launcher and startup dispatch covered by focused checks"
  4: "heavy — fleet menu data must match the packaged companion throughout rollout"
  5: "standard — document and verify the two existing desktop entry points"
reviewers:
  - claude (plan) # Review workflow coverage and whether each check can run
  - claude (diff) # Review the Codex implementation and fleet wiring independently
files:
  - plan/2026-12-03-163-nixi-action-search.md
  - app/static/index.html
  - app/window.py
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
   latency. Check that the baseline includes all six action/surface pairs per
   host and separate notes for cold starts.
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
   failure. Cover both entry paths with `tests/test_action_search.py` and
   `tests/action_search.mjs` using the existing test browser helper and an
   isolated server. Run `python3 -B tests/test_action_search.py` with Node and
   Chromium present. Assert the check ran and failed before the feature, and
   that search, no match, Escape, keyboard and mouse, card priority, browser
   mode, attachments, and single dispatch without an agent call pass after it.
   Deps: 1.
   Traps: Preserve existing Escape, IME composition, keyboard shortcuts and
   outside-click behavior. Layout and hit regions must also work in the bar
   notch. Leave permission and password handlers intact.

3. In `bin/nixi-companion:253` and `app/window.py:1024`, `:1498`,
   `:1580`, and `:1643`, support the three fixed native action commands.
   `nixi-companion action --available` checks native capability without
   starting the server or window. It exits nonzero with the browser override
   or missing native prerequisites. Reject unknown IDs before startup. Reuse
   the native launcher and socket with the contract in step 2. On cold launch,
   dispatch once when the WebKit page is ready. On hidden and cold paths,
   present the action without recording voice. Preserve the existing behavior
   of show, listen, toggle and push-to-talk. Verify the early capability and
   rejection paths with `python3 -B tests/test_action_launcher.py` and
   `bash -n bin/nixi-companion`. Verify socket dispatch, ready/slow first load,
   and hidden and stopped behavior in the native desktop check in step 5.
   Deps: 1.
   Traps: The existing first launch uses a timer, which is unsuitable as the
   sole readiness check for actions. Reuse the launcher lock and keep the
   fixed IDs out of the prompt and shell interpolation paths.

4. In the fleet's
   `hosts/common/nixos/omarchy-nixi-companion.nix:9`, add a Nixi companion
   group and the three rows via `programs.nixarchy.menu.extraEntries`. Give
   rows stable IDs, the aliases above, and descriptions that identify the
   shortcuts as in-app. Use `nixi-companion action --available` as the menu's
   `when` guard and fixed IDs for the action commands. Keep menu entries in
   declarative defaults and let the user extension file keep its current
   precedence. Confirm the old companion gives a nonzero guard result before
   pinning the new companion. The coordinated fleet PR bumps only the
   companion input in `flake.lock` and adds the shared module rows. Verify
   generated menu data and the package pin, run `just validate` and
   `just test-host p620` and `just test-host razer` from the fleet repo,
   and confirm p510 does not gain companion rows. Link #163 and this approved
   plan from the fleet PR.
   Deps: 2, 3.
   Traps: The fleet's companion input is followed by Nixarchy. Check the
   menu and the executable from the same candidate closure, and keep the
   companion rows distinct from the existing Nixi chat row.

5. Add the slash usage and a stock Omarchy user-extension example to
   `docs/GUIDE.md:16` and its Linux desktop section. Document native
   availability and the three existing shortcuts. Use the same IDs and
   guards as the fleet. Test stock Omarchy search and group navigation and
   the Nixarchy palette using the candidate companion and rows. On p620 and
   razer, repeat the six tasks and run ten warm samples per action on each
   surface. Count one query and one selection. Time from the final matching
   keystroke to the first frame showing the row, using timestamped input and
   frame capture in the same monotonic clock. Rotate actions and record
   per-host/surface nearest-rank p95 for the 30 samples. Record cold launch
   separately. Verify exact dispatch once on warm, hidden and stopped
   windows, no recording on action launch, visible click-through targets, no
   duplicates after shell reload, and menu exclusion if the guard fails.
   Run `python3 -B -m unittest discover -s tests` and record actual skips.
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
   p620 and razer. Verify each running revision, menu rows and ability to
   dispatch. Coordinate with active host jobs and preserve dirty checkouts.

## Tests

Use the checks listed with each step. The acceptance result is three local
actions from each surface, one execution per selection, preserved existing
input workflows, and compliant warm search timing on both target desktops.
Keep confirmation checks and timing results with the PR evidence.

## Rollback

Revert the fleet menu change and companion pin together, then switch to the
previous generation if a deployed menu or action regresses. The change stores
no new user settings and needs no migration. The capability guard hides
the rows if the old companion is active during rollback.

## Deviations

None yet.

## Evidence

## Review triage
