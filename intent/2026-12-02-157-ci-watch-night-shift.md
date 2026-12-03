---
status: approved
issue: 157
author: olafkfreund
---

# CI Watch and Night Shift

## Problem

Checking whether Nixi's main branch passed CI means opening GitHub and finding the run for the right commit. The new faces could also use a small accessory that stays legible at desktop size.

## Proposed outcome

- Ask “Nixi, check CI” to see the latest GitHub Actions result for the public Nixi repository's main branch, the tested commit, and a link to the run. The card distinguishes an unfinished run, a completed result, and an unavailable result.
- Pick Night Shift in Look to give Nixi a small amber lantern. At normal companion size, the eyes and status cues remain easy to read on all six new faces and on Skull with rain and calendar cues.

## Affected users and systems

Nixi desktop users who enable either plugin, the companion's existing status card and Look settings, and GitHub's public workflow runs API.

## Constraints

Both plugins are opt-in. CI Watch makes an on-demand, read-only request using public data. Night Shift fits the existing accessory system and keeps the face and status cues visible.

## Open questions

None.
