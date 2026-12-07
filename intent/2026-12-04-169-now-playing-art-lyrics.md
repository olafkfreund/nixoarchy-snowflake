---
status: approved
issue: 169
author: olafkfreund
---

# Album art and optional lyrics in Nixi's music card

## Problem

The music popup shows a spoken-style track summary and a few controls.
Listeners cannot see the cover or open lyrics for the track. When more than
one player is active, the music cue and the transport commands can select
different players.

## Proposed outcome

- The existing music popup shows the track, artist, album and available
  artwork. It remains readable and usable when some metadata is missing.
- The displayed track and playback controls follow the same player.
  Changing tracks updates the card without showing stale artwork or lyrics.
- Listeners can open a lyrics view on demand. Local sources take priority,
  and an online lookup requires the listener to enable it.
- The card fits the compact native window and preserves the existing
  click-through, dismissal, and quiet behavior. After verification, the
  feature is deployed to the hosts running Nixi.

## Affected users and systems

Nixi users who open the music popup on a Linux desktop. The change affects the
companion's media handling, settings, desktop card, and host rollout.

## Constraints

- Keep artwork and lyrics lookup off the ambient polling path. Avoid sending
  track metadata to a lyrics service by default.
- Preserve existing playback and volume controls and spoken track answers.
- Use a disposable microVM for native layout, focus and click-through checks.
  Verify the approved build before rolling it out to the Nixi hosts.

## Open questions

None.
