---
status: approved
issue: 161
intent: intent/2026-12-03-161-nixi-workflow-controls.md
---

# Nixi workflow controls design

## Design

### Overlay and focus

Use the existing floating and notch surfaces and extend the cue selection in `app/static/index.html`. Reserve the face, text and actionable hit regions first. When they compete for space, move decorative weather and clothing within the available area, then simplify or hide a decoration that still does not fit. Keep approvals and active prompts visible and preserve the compact status affordance for waiting agent events. Use the current input-region and keyboard-mode paths in `app/window.py`: passive surfaces pass through input outside active hit regions on supported compositors, and explicit interaction takes keyboard focus. Preserve the selected position and size. Add a local Look preview that lets the user combine character, size, weather, meeting and agent cues without sending an event or starting capture. Use the Skull tie and halo/rain fixes from #160 and #154 as the starting geometry.

### Action discovery

Add keyboard-searchable suggestions to the existing type box on `/`. Give each action an availability reason and the shortcut when one exists. Share the same action IDs, availability checks and dispatch with an entry in the existing Omarchy menu. Start with opening a waiting agent, system status, CI Watch when enabled, pausing reactions, and switching monitor. Arrow keys move the selection, Enter invokes it, and Escape returns focus to the previous surface. A sensitive action may open its existing confirmation UI. Invocation never substitutes for confirmation.

### Diagnostics and settings

Extend existing Diagnostics with the last request's input type and route (local, plugin or agent), and elapsed time from input completion to transcription, first visible result, and first audio when those stages occur. Use monotonic time and mark unavailable or skipped stages explicitly. Keep timings in memory without audio, transcript text, or notification bodies. Show the running build revision when embedded, plus enabled plugin IDs and versions.

Show effective values alongside their source in Settings for the controls in this work. Reuse the declarative shared defaults, local overrides and **Use shared** reset. Offer reversible Focus and Expressive presets covering placement and decorative cues, with per-app sound and decoration overrides. A preset preview shows its changes before application. Keep microphone, notification details and approval settings individually visible and outside preset changes. Meeting quiet and Do Not Disturb take precedence over per-app sound preferences. Preserve existing preferences for users who have not applied a preset.

### Meeting handoff

Use the existing calendar cue and MeetingAI's opt-in local read-only interface. Verified against the running service: `session.list` returns meeting IDs, titles and start times, `notes.get` returns notes and processing status by meeting ID, and `items.list` returns action IDs and source information by meeting ID. Keep the meeting ID attached from lookup through note, action and draft. Prefer a shared calendar event identifier if available. With the verified fields, require a unique normalized title and start-time match within a small bounded window. Ambiguous matches open a chooser, missing matches are made explicit, and processing or unavailable notes expose a retry. Where a direct navigation route is unavailable, show the exact source note on demand using the read-only result.

Allow copying one selected action and preparing an editable draft with its source reference for an issue or an explicitly selected Herdr session. Provide a review step with the destination and content visible before any send or creation. Never infer approval from a keypress in the action picker. During a meeting, hold ordinary interruptions using existing meeting state, keep required prompts reachable, and offer one counts-only digest afterwards. Keep these counts in memory and use the existing capture owner and privacy controls.

## Alternatives rejected

- Separate launchers for voice, typed actions and Omarchy would duplicate capability and permission checks.
- Per-character overlay exceptions alone would leave the next collision unaddressed. Use the existing renderer with explicit priorities and keep character-specific fit where art needs it.
- Replacing the speech backend or changing its decode defaults before collecting timings would make regressions harder to attribute.
- Importing all meeting notes for search, or automatically sending follow-ups, would expose more meeting content than the selected workflow requires.

## Risks

- Browser focus and native compositor focus can fail independently. Test them separately, including remaps, monitor changes and rapid open/close.
- Fullscreen applications and compositor input support vary. Exercise the supported path on both desktops, and preserve the current fallback where the capability is absent.
- Shared defaults and local overrides can conflict. Show the winning source and verify reset and preset reversion.
- Recurring meetings can have identical titles. Require a verified match or explicit selection before loading notes or actions. Honor MeetingAI's agent visibility rules and test the unavailable and interrupted states.

## Verification

- Record before-and-after samples on p620 and razer with the same hardware, task, and run conditions. Report warm menu p95 against 200 ms. Benchmark fixed English, Norwegian and Polish voice inputs per stage and confirm command accuracy does not drop.
- Exercise the Skull combination, approval cards, other faces, light and dark backgrounds, companion scale, and reduced motion. Require zero observed overlaps or hidden interactive controls in the test matrix. Check keyboard restoration, click-through, and zero unwanted focus changes over 100 representative surface transitions. Verify ordinary navigation and confirmation paths are still reachable.
- Complete common local workflows by keyboard and from the menu. Reach the correct note or waiting agent in two actions or fewer in the normal matched case. Check stage and plugin availability, presets, per-app overrides, reset, and the running revision and plugin inventory.
- Verify meeting selection, repeat meetings, privacy, missing and stale sources, pending notes, draft review, and exactly one counts-only digest for each completed meeting with held notifications. Validate each desktop before and after rollout and compare the running process revision with the intended build.
