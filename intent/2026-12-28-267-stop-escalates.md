---
status: approved
issue: 267
author: olafkfreund
---

# Intent: Stop ends a turn that does not listen

## Problem

Stop asks once and never checks that it worked.

- **Direct mode:** `stop_proc()` sends one polite end signal (SIGTERM) to Claude's process group
  (`app/server.py` 13001-13007). Nothing follows it. `run_claude()` then waits for the process to end
  (`proc.wait()`, 8604). If Claude, or a program it started, ignores the signal, that wait never returns.
- **Nixi mode:** `stop_proc()` sends one `cancel` message to the bridge (12995-12999) and does not wait for an
  answer. `run_bridge()` keeps reading the bridge's output until the turn ends (9321). If the bridge ignores
  the cancel, that never happens. The cancel is also written without a time limit, so a bridge that has stopped
  reading can hang Stop itself.

In both cases the turn keeps Nixi's turn lock. Every later question is answered "busy", and the only way out
is to restart Nixi.

The larger "stop everything" (`stop_all()`, 13040) already does this properly for the bridge: it waits three
seconds (`STOP_ACK_TIMEOUT`, 8945) and then ends the bridge's whole process group. The plain Stop button, the
voice "not me", a closed page connection and two other callers use `stop_proc()` and get no such follow-up.

Found by reading the code; not reproduced on a running Nixi.

## Proposed outcome

O1, O2 and O6: narrowed by the owner on 2026-12-28. The wording in the plan's "Changes" and "Done when" applies.

- **O1.** In direct mode, a turn whose process ignores Stop is ended by force within a few seconds, and the
  next question is accepted.
- **O2.** In Nixi mode, a turn whose bridge does not act on Stop is ended within a few seconds, and the next
  question is accepted.
- **O3.** A turn that stops by itself in time is not killed, and in Nixi mode the bridge and its conversation
  stay alive.
- **O4.** A late forced stop never hits a newer turn or an unrelated process.
- **O5.** Stop itself returns at once, also when the bridge has stopped reading.
- **O6.** Stop still ends only the turn: grants and ai-mirror control are left alone, as today.

## Affected users and systems

- Everyone who presses Stop, in both modes.
- `app/server.py`: `stop_proc()`, `run_claude()`, `run_bridge()`, the bridge helpers, and the six callers of
  `stop_proc()` (6506, 9250, 12983, 13062, 13949, 14992).
- Tests: `tests/test_stop_all.py`, `tests/test_grant_reader.py`, `tests/fake_grant_bridge.py`,
  `tests/test_consent.py`.
- The bridge in the `nixi-nixarchy` repository is not changed (question 4).

## Constraints

- `stop_proc()` must never take the turn lock and never wait for the turn to end. One caller runs on the turn's
  own thread while it holds that lock (14992).
- A forced stop is aimed at the process that was running when Stop was pressed. It is not sent after that
  process has been collected, because its number may belong to another program by then.
- `/api/stop` must not become `stop_all()`: a test asserts that Stop does not revoke grants.
- Tests use fake processes and never touch a live Nixi.
- This is concurrency work, so the plan needs a heavy tier and the full intent, spec and plan path.

## Decisions

The owner accepted every recommendation below on 2026-12-28.

1. **How long to wait before forcing?** Recommendation: three seconds, the existing `STOP_ACK_TIMEOUT`, in both
   modes. One number to remember.
2. **Nixi mode: is losing the conversation acceptable when the bridge ignores Stop?** Forcing means ending the
   bridge, and with it the conversation and any grants on it. Recommendation: yes. The alternative is a Nixi
   that answers "busy" until it is restarted. Say so in the page when it happens.
3. **Programs that moved themselves out of Claude's process group** escape a group kill. Recommendation: out
   of scope. Say it in the docs; do not hunt for them.
4. **What counts as "did not act on Stop" in Nixi mode?** The bridge sends no answer to `cancel`: it passes it on and
   ignores errors (`bridge/bridge.js` 1820-1822 in `nixi-nixarchy`). Only the end of the turn shows that it worked.
   Recommendation: use the turn's end, so the bridge does not have to change.
5. **Tell the user when Stop had to force?** Recommendation: yes, one short line ("Stop had to end it by
   force"), so a lost conversation is not a surprise.
