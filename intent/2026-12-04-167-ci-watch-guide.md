---
status: approved
issue: 167
author: olafkfreund
---

# Document the CI Watch workflow

## Problem

The guide names CI Watch in the action picker. It gives readers no dedicated
walkthrough of enabling the plugin, reading the run, or opening it on GitHub.
The repository showcase predates the redesigned CI Watch card.

## Proposed outcome

Readers can enable CI Watch, find it in the picker, and interpret the status,
commit and run age. They can tell what View run and Copy do and what to expect
when a status or timestamp is unavailable. The repository shows the redesigned
card in context and links to the workflow instructions.

## Affected users and systems

Nixi companion users reading the GitHub documentation and its Nexus copy.

## Constraints

- Preserve the existing installation and plugin trust instructions.
- Verify the guide against the merged CI Watch behavior and use an actual
  disposable-guest capture for the new card.
- Distinguish the application revision containing the feature from a host
  deployment of that revision.

## Open questions

None.
