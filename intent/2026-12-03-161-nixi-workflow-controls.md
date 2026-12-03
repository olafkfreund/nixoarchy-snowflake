---
status: approved
issue: 161
author: olafkfreund
---

# Make Nixi faster to use, quieter, and easier to control

## Problem

Nixi's face, accessories, and activity cues can compete for space. Useful actions are hard to discover, and users have to switch surfaces to resume an agent or act on a meeting. When something feels slow or behaves differently between desktops, the existing UI gives limited visibility into the request path, the effective settings, or the running build.

## Proposed outcome

1. Keep the face and actionable cues readable while Nixi stays out of the way of the underlying window. Make common cue combinations easy to preview at different sizes. Use the reported Skull, tie, halo, and rain combination as a regression case.
2. Make existing actions searchable from the type box and reachable through the existing Omarchy menu. Show availability and shortcuts for opening a waiting agent, viewing system status or CI, pausing reactions, and switching monitor.
3. Show the last request's timing and route, the running build and enabled plugins, and where an effective setting came from. Provide Focus and Expressive presets, per-app sound and decoration controls, and an easy path back to shared settings.
4. Use the calendar cue to open the matching MeetingAI notes, copy a selected action, and prepare user-reviewed issue or Herdr drafts. Hold ordinary interruptions during meetings and provide a counts-only digest afterwards.

Measure the same tasks on p620 and razer before and after. Targets are a warm action menu at or below 200 ms at p95, zero overlaps or unwanted focus changes in the tested cases, and two actions or fewer to reach the correct note or agent. Measure voice stages separately with the same English, Norwegian, and Polish inputs and preserve command accuracy.

## Affected users and systems

Nixi desktop users on p620 and razer, the companion's overlay and settings, the existing Omarchy menu, local voice diagnostics, MeetingAI, calendar cues, and agent sessions.

## Constraints

Keep the existing approval and send confirmations. Preserve declarative fleet defaults and make local overrides visible. Reuse the current voice, notification, and meeting capture paths. Meeting follow-up must retain the source note and begin with a user-selected action. Track browser focus and compositor focus separately. Coordinate with the existing overlay, tie, and CI Watch work.

## Open questions

MeetingAI was unavailable during research. The spec must verify supported note lookup and action-item handoffs against the running service before prescribing the integration.
