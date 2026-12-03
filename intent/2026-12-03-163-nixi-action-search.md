---
status: approved
issue: 163
author: olafkfreund
---

# Intent: Make existing Nixi desktop actions searchable

## Problem

The companion roadmap (#161) calls out a gap in starting desktop tasks.
People need to remember which Nixi actions exist, where to find them, and
which shortcuts are available. This makes common local tasks slower to start
and leaves people guessing whether an action works on their current desktop.

## Proposed outcome

- Find a small set of frequently used local actions from either Nixi's
  existing type box or the Omarchy menu.
- See availability before choosing an action and see its shortcut where one
  already exists.
- Start an available action in at most two deliberate steps once the search
  surface is open, counting a search query as one step and selection as the
  second. Keep any required confirmation as part of the action.
- Record the current workflow on p620 and razer, then compare the same tasks
  after the change. Aim for warm search results at or below 200 ms p95.

## Affected users and systems

Nixi companion users on Nixarchy and Omarchy, the companion type box, and
the existing Omarchy menu integration. Use p620 and razer for the workflow
and latency comparisons.

## Constraints

- Scope this slice to existing local actions. Keep ordinary text prompts
  usable and preserve each action's permission and confirmation behavior.
- Search and highlight only discover actions. Execution requires an explicit
  selection.
- Use the existing desktop entry points and preserve keyboard navigation.

## Open questions

None for intent approval. Choose the initial actions and the measurement
method in the spec, using the existing action inventory and workflow baseline.
