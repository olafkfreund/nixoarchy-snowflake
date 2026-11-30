---
status: approved
issue: 139
author: olafkfreund
---

# Intent: animated README captures

## Problem

The README gallery (v1.7.0, #133) has stills only. Nixi's life is in motion: he floats and blinks, and the handset
shakes and blinks while a call rings. A still shows none of that.

## Proposed outcome

The **See him** section shows one or two short loops (an idle snowflake with a blink, the ringing handset), made by the
same capture script as the stills, so they can be made again.

## Affected users and systems

README readers. `docs/media/capture.py` and `docs/media/capture.mjs`. No app code.

## Constraints

- Only the headless `--disable-gpu` Chromium and the throwaway home and runtime folder the stills use (memories: no
  GPU Chrome; test servers use nixi_env). Made-up data only.
- GIF (GitHub renders it with `<img>`; a repo `.webm` does not play inline). Each loop well under 500 KB.
- The stills keep their look.

## Open questions

None.
