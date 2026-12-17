---
status: draft
issue: 196
author: olafkfreund
---

# Intent: Steer the running task instead of "one sec"

Roadmap item C2 (tracking issue #199).

## Problem

While Nixi is working on a request, anything you type or say gets "one sec — I'm still on the last thing"
(`app/static/index.html:4981`, and `:3585` for speech). The words are dropped. To correct him ("no, the other
window", "use Firefox instead") you must wait for the turn to end, or stop it and start over.

The bridge can already pass text into a running turn. It has a `steer` message
(nixi-nixarchy `bridge/bridge.js:801-812`, `:1046-1049`) that answers with `ack` `of: "steer"`. Its `ready`
event says whether the agent supports steering (`steeringSupported`, `:672`, `:717`). The Claude ACP adapter
on this machine (0.117.0) advertises `_session/steering`. The companion never uses any of this: `Bridge.start`
reads only `images` from `ready` (`app/server.py:7609-7611`), and nothing sends `steer`.

## Proposed outcome

- **O1.** In Nixi mode, when the agent supports steering, something you type or say while he is working goes
  into the running task. The task carries on with it instead of starting over.
- **O2.** You can tell it was passed on: your words show as said, and Nixi acknowledges them briefly.
- **O3.** When the words can't be passed on, Nixi says so instead of dropping them silently. That covers no
  steering support, the turn having just ended, or the agent refusing. Nothing runs twice.
- **O4.** Esc, "stop" and the stop-everything key still cancel the task; a stop is never sent as steering.
- **O5.** Outside Nixi mode, and with an agent that can't steer, the busy reply is the same as today.

## Affected users and systems

- `app/server.py`: `Bridge` (the `ready` fields), the turn reader in `run_bridge` (the `steer` ack), and a new
  request that sends `steer`.
- `app/static/index.html`: the busy branches in `send()` and in the speech handler.
- Users in Nixi mode on p620 and razer; p510 only with the owner's OK.
- No change to the bridge (nixi-nixarchy).

## Constraints

- The running turn's reader owns the bridge's stdout (`ST.lock`). The steer request must not read stdout or
  take `ST.lock`. It writes one line to stdin under `Bridge.lock`, and its answer arrives through the turn
  reader. A turn that ends before the answer must not leave anything waiting.
- A picture, a camera frame, a stage or a plugin action is never sent as steering, only text.
- Guide and Mechanic keep their meaning: steering adds words to the turn, and every tool call in it still goes
  through the same gates.
- Tests run under a throwaway HOME (`nixi_env`), never the real one.

## Open questions

1. Steer at Guide as well as Mechanic? Recommended: yes. It is only words, and the gates are unchanged.
2. When steering fails, keep the words and send them after the turn ends? Recommended: no. Nixi says he
   couldn't pass it on and you say it again, as today. A queue can follow if it is missed.
