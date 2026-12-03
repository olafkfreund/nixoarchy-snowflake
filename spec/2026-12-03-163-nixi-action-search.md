---
status: approved
issue: 163
intent: intent/2026-12-03-163-nixi-action-search.md
---

# Spec: Make existing Nixi desktop actions searchable

## Design

Start with three local actions already handled in
`app/static/index.html`. Show the shortcuts as companion shortcuts on both
surfaces.

| Action | Search terms | Existing shortcut | Existing handler |
| --- | --- | --- | --- |
| Nixi Settings | settings, preferences | Ctrl+, | `/settings` |
| Nixi History | history, past chats | Ctrl+H | `/history` |
| Nixi Voice Mute Toggle | mute, unmute, silence | Ctrl+M | `/mute` |

Type `/` in the companion type box to see the three rows. Match the text after
the slash against the action labels, slash commands, and search terms. Leave
the initial list unselected and select the best available match as the user
types an action name. Prefer an exact match over a prefix or alias match.
Keep keyboard focus in the input. Arrow keys move the selection, Enter
activates a selected row, and a click activates the clicked row. Escape closes
the suggestions first. Use the existing type box styles and include visible
rows in the overlay's input region. Expose the results and selected row to
assistive technology. Show a ready action as selectable and provide a reason
when the companion cannot run it, such as an approval card taking precedence.

Opening the box, typing, and highlighting leave the actions idle. Enter without
a selected row follows the existing submission path, including exact slash
commands and other slash commands with arguments. Plain text prompts,
attachments, and voice input keep their existing workflows. Clicking a row or
selecting it with the keyboard calls the same fixed handler as its slash
command. An approval card retains its existing inputs and confirmation rules.

Add the three rows to the fleet's existing Omarchy menu data through
`programs.nixarchy.menu.extraEntries` in the shared companion module. Use
stable companion-specific row IDs, searchable aliases, and descriptions
that identify the shortcuts as in-app. The stock Omarchy menu enabled on
p620 and razer already searches nested menu rows and aliases. Use its
existing search field, and keep the rows in a Nixi companion group for
navigation. The Nixarchy palette can search the same rows. For stock installations outside the
fleet, supply the equivalent rows as a documented example for the existing
user menu extension. Keep the user's menu file under their control.

The menu selects a fixed action ID and invokes
`nixi-companion action <id>` through the existing native window launcher and
socket in `bin/nixi-companion` and `app/window.py`. Handle the ID in
`window.nixiCmd` and call the same slash handler as the type box. Validate the
three permitted IDs at dispatch. The menu guard checks capability through
`nixi-companion action --available`. It is read-only, returns before starting
the companion, and keeps rows unavailable with older packages or in the
browser fallback. The type box continues to offer the actions in a browser.
If a native action becomes unavailable before dispatch, give a clear failure
through the existing companion feedback path. Opening a hidden or stopped
companion for a menu action presents the selected action without starting
voice capture. The existing launch, show, and listen commands retain their
behavior.

## Alternatives rejected

- Showing action suggestions while typing any prompt makes common words
  compete with the normal send path. A leading slash follows the companion's
  existing convention for explicit commands.
- A standalone launcher or menu provider duplicates the installed menu's
  search and navigation. The existing menu data already accepts action rows,
  descriptions, aliases, and availability guards.
- Starting with system, capture, agent, or send actions would require more
  confirmation and runtime states in the first release. These three actions
  exercise both entry points with the current local handlers.

## Risks

On a cold start, the WebKit page may receive the native command before it
can display the action. Carry the action through the existing first-command
path and verify it fires once when the page is ready. Opening a panel can
change the overlay input region, so keyboard focus, mouse hit testing, and
click-through need a desktop check. Menu availability can change between
opening the menu and selection, so dispatch rechecks the action. Use the
capability guard to keep older deployments and the browser fallback from
offering native-only rows.

## Verification

- Before implementation, record the current paths to the same three actions
  on p620 and razer. Record steps from the open type box and open Omarchy
  menu, including actions reachable only by a known shortcut or slash
  command. Record the current result latency when a comparable result exists.
- After implementation, repeat each task from both search surfaces. Count a
  query as one action and selection as the second. On each host and surface,
  collect at least 30 warm samples across the three queries, timed from key
  input to the first frame with the matching row visible. Record p95 and the
  package and shell versions. Target at most 200 ms p95. Record cold launch
  separately from warm search.
- Exercise keyboard and mouse selection, Escape, no match, plain typing,
  existing slash commands and attachments, and an approval arriving while
  suggestions are shown. Check that highlighting executes nothing and each
  selection reaches its handler exactly once without an agent request.
- Test allowed and unknown IDs, unavailable packages, the browser type box,
  hidden and stopped native windows, and menu rows with the capability guard
  false. Verify search and group navigation in the stock Omarchy menu and
  search in the Nixarchy palette. Check for duplicate rows after reloading
  the shell.
- Run the existing companion tests, add focused dispatch and search
  regression checks, and validate the fleet menu evaluation before rollout.
