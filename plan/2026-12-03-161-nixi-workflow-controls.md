---
status: approved
issue: 161
spec: spec/2026-12-03-161-nixi-workflow-controls.md
coders:
  2: codex # Fit the cues and preview in the existing renderer.
  3: codex # Keep native input and keyboard ownership correct.
  4: codex # Share action dispatch between keyboard and launcher.
  5: codex # Correlate timings across concurrent requests.
  6: codex # Add presets through the existing settings paths.
  7: codex # Bind meeting data and drafts to their chosen source and destination.
  8: codex # Manager records verification and updates the guide.
tiers:
  1: "light — establish repeatable baseline cases with existing tools"
  2: "standard — cue placement and preview with browser regressions"
  3: "heavy — native focus and input can interfere with approval controls"
  4: "standard — typed suggestions and launcher integration with action tests"
  5: "heavy — concurrent requests and playback events must stay isolated"
  6: "standard — validated shared and local settings with precedence checks"
  7: "heavy — meeting privacy and reviewed cross-application handoffs"
  8: "standard — integration checks and release evidence"
reviewers:
  plan: agy # Check dependencies, input boundaries, and acceptance feasibility.
  diff: claude # Review cross-surface and privacy regressions with an independent provider.
files:
  - app/static/index.html
  - app/window.py
  - app/server.py
  - app/stages.py
  - app/day.py
  - app/meetingai.py
  - bin/nixi-companion
  - data/nixi-actions.desktop
  - nix/package.nix
  - flake.nix
  - docs/GUIDE.md
  - tests/*fit.mjs
  - tests/test_*fit.py
  - tests/test_window_*.py
  - tests/test_stage_actions.py
  - tests/test_day.py
  - tests/test_shared_settings.py
  - tests/test_no_herdr_writes.py
  - tests/test_request_timing.py
  - tests/test_meetingai.py
  - plan/2026-12-03-161-nixi-workflow-controls.md
dependencies: []
---

# Nixi workflow controls implementation plan

Keep floating and notch views readable and out of the passive input path. Share one action list between the existing type box and Omarchy. Show request timing, build and plugin state, and settings provenance. Add an opt-in MeetingAI handoff, reviewed drafts, and a counts-only digest. Preserve current confirmations, capture ownership, and declarative defaults.

## Steps

1. Baseline using Diagnostics (app/server.py:10802), existing browser fixtures and both desktops. Record deployed revisions, monitor scales, steps to open a waiting agent, system status and CI, and existing launch-to-interactive timings. Use 30 or more warm attempts per host for menu p95. Use fixed English, Norwegian and Polish inputs and record command accuracy and available timing stages. Mark unavailable stages explicitly. Verify browser and compositor focus separately. Use #154 and #160 as the overlay starting geometry once merged. Verify their combined tree in isolation if either is still open when overlay work starts. Test CI Watch with and without #158's plugin present.

2. Overlay and preview in app/static/index.html:2199,3179,4966. Reserve face, text, required prompts, and actionable regions before placing weather and clothing. Try free space first, then simplify or suppress a colliding decoration. Keep the compact waiting-agent affordance, position, size and existing character fit. Add a local Look preview combining character, size, weather, meeting and agent cues, without altering live activity or starting capture. Extend weather, character, settings and stage-focus fixtures as required. Assert all protected targets stay visible and clickable with the Skull combination and representative other faces, backgrounds, scales and reduced motion.

3. Native focus in app/window.py:706,715,1293 and the existing browser region messages. Passive floating and notch surfaces pass input outside active hit regions on supported compositors. Explicit interaction takes keyboard focus. Preserve the fallback, interactive approvals and selected placement. Ensure stale focus restoration cannot survive hide, remap or a monitor change. Use the existing window and approval tests. On both desktops record zero unexpected browser or compositor focus changes over 100 representative transitions, plus working pointer pass-through and reachable controls.

4. Action picker in app/static/index.html:1200,5380, bin/nixi-companion and the window control path. Add suggestions on slash in the existing type box. Share action IDs, availability reasons, shortcuts and dispatch. Include the waiting agent, system status, CI Watch when enabled, pause/resume reactions and monitor switch. Keep typed requests intact. Arrow keys select, Enter invokes, and Escape restores focus. Install data/nixi-actions.desktop via nix/package.nix as an entry in the existing Omarchy launcher, opening the same picker through the fixed command `nixi-companion actions`. Keep confirmations in their existing handlers. Test both entry points, disabled actions, keyboard navigation and click-only confirmation. Measure warm p95 at or below 200 ms.

5. Timing and build state in app/static/index.html, app/server.py:4317,7557,10802,11958 and package metadata if needed. Record input completion to transcript, first visible result, and first audio when they exist, with a monotonic clock for each interval. Correlate callbacks to the originating request and reject cancelled or superseded results. Keep timing, input type and local/plugin/agent route in memory, with explicit skipped/unavailable stages. Reuse plugin state for enabled IDs and versions and show the embedded running revision. Keep decoder defaults. Verify typed and voice paths, cancellations, concurrent callbacks, failures and no-audio cases in test_request_timing.py and the existing stage/browser fixtures. Repeat the three-language accuracy samples.

6. Settings in app/server.py:370,5264,6682 and app/static/index.html:4966,5284. Show effective values and their sources for the affected controls, using existing defaults, shared values, local overrides and Use shared reset. Add reversible Focus and Expressive presets for placement and decorations with preview and explicit apply. Preserve existing choices until a preset is applied. Validate per-app sound and decoration overrides and show the effective value. Meeting quiet and Do Not Disturb take precedence. Keep microphone, notification details and approvals individually visible and outside the presets. Verify with shared settings, settings UI and notification tests, including reversion.

7. Meeting handoff in app/meetingai.py, the calendar path in app/day.py:67 and app/server.py:1976,9538, stage validation, and the cue at app/static/index.html:3179. Opt in and use the installed MeetingAI CLI when available. Use fixed local read-only session.list, notes.get and items.list calls with timeout and output bounds. Prefer a shared event ID if available. Otherwise use a unique normalized title and start time within 15 minutes, with explicit time-zone handling. Ask the user to choose for ambiguous matches. Show missing, pending, stale and unavailable states with appropriate retry. Load only the chosen note and actions on demand and respect MeetingAI visibility. Use the direct route when available, or show the exact source note. Preserve meeting and action references through copy and editable issue/Herdr drafts. Require a review click with destination and content visible, then use the existing confirmation path for any send, or provide an explicit copy handoff. Preserve test_no_herdr_writes.py. Count held ordinary interruptions by kind in memory using existing meeting quiet; keep required prompts reachable and present one counts-only digest after each completed meeting with held events. Verify duplicate titles, intervals, ambiguity, privacy, daemon outages, reordered events, pending notes, selected destination and absence of automatic send or capture using test_meetingai.py and the existing calendar, stage and notification tests.

8. Run the affected browser tests and the existing fast and slow suites. Repeat step 1 and require the normal matched note or waiting agent within two actions. Check presets, native fallback, disclosure and confirmation boundaries. Update docs/GUIDE.md with the tested controls. Put red/green results, timings and gaps in the PR. Run graphify update where a repo graph exists. Link intent, spec and plan in the PR. Use the existing sandbox test requirements in README if wrapper PATH or sandbox code changes.

## Post-merge

The manager owns the rollout. This is heavy work because it changes running desktop hosts.

1. Update the Nixi pin in the fleet config repository under its review workflow. Register the same picker in hosts/common/nixos/omarchy-keys.nix where the managed menu is active. Keep the packaged launcher entry for the stock menu.
2. Record both prior generations. Validate with the fleet's just validate and test-host checks for p620 and razer. Roll out to p620 first and razer after smoke verification. Confirm the running revision and reproduce the Skull, action menu and note handoff checks on both. Restore the prior generation if verification fails.

## Tests

- Run node --check and git diff --check. Run the focused unit and browser tests identified in steps 2–7.
- Run the existing fit-slow CI command for test_character_fit.py, test_accessories_fit.py and test_new_character_fit.py, with zero unexpected skips.
- Repeat the same tasks on p620 and razer. Target warm menu p95 ≤200 ms, unchanged voice command accuracy, zero protected-region overlaps and unwanted focus changes, and two actions or fewer for the normal note and waiting-agent flows.

## Rollback

Revert the application commits and return affected hosts to the previous package pin or NixOS generation. The existing shared reset restores affected local preferences. Meeting storage is not migrated.

## Deviations

- Step 5 also updates `tests/test_heard_counts.py` and `tests/test_follow_hold.py` to verify timing metadata while preserving the existing wake, follow and barge assertions.
