---
status: approved
issue: 189
author: olafkfreund
---

# Intent: Camera: say when it's off, and accept a camera phrase at the start of a longer request

## Problem

Found on the first try of #187 at the desk (2026-12-15):

- **Camera off is silent.** With Settings → Camera off, "look at me" goes to the agent as plain text. The agent
  then answers that it has no camera, which sounds like the feature is broken. The owner had to ask a session to
  find out the setting was off.
- **The phrase must be the whole request.** A camera phrase counts only when it is all that was said, so "look
  at me and tell me what you think of my shirt" goes out as text and the agent again says it cannot see. The
  original ask was exactly this kind of sentence: comment on how I look, what I'm wearing, the room.

## Proposed outcome

- **O1.** With Camera off, a camera phrase ("look at me", "how do I look?", "what am I wearing?", "what am I
  holding?", "read this", "watch me") gets a short local reply that the camera is off and is turned on in
  Settings → Camera. Nothing goes to the agent, and no picture is taken. "look at this" with Camera off still
  means the screen, as today.
- **O2.** With Camera on, "look at me", "how do I look" and "what am I wearing / holding" also take a picture
  when they start a longer request, such as "look at me and tell me what you think of my shirt" or "how do I
  look today, honestly?". The whole request goes to the agent with the picture.
- **O3.** Requests that only look like camera phrases stay text: "how do I look up a file?", "how do I look for
  large files?", "look at me later", "read this file", "look at this stack trace".
- **O4.** On p620, with Camera on, "look at me and tell me what you think of my shirt" gets a reply about the
  shirt; with Camera off, "look at me" gets the camera-off reply.

## Affected users and systems

- The companion page, `app/static/index.html`: the camera phrase regexes (`CAM_SAY`, `LOOK_CAM`) and `send()`.
- Its page tests; GUIDE's Camera section.
- p620, after a deploy. Nothing in nixi or the server changes.

## Constraints

- The camera still opens only on the owner's request: no new trigger beyond the phrases above and the button.
- The server-side checks from #187 (setting, lock, meeting, call, phone on screen, the bridge's images flag)
  stay as they are.
- Stay with the page's no-dependency style.

## Open questions

- **Which phrases may start a longer request?** The proposal is only those that can only mean the camera: "look
  at me", "how do I look" and "what am I wearing / holding". "read this" and "look at this / that" stay
  whole-request, because "read this file" and "look at this error" are about the screen or files. Is that the
  right split?
