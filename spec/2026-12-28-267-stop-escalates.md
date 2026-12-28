---
status: approved
issue: 267
intent: intent/2026-12-28-267-stop-escalates.md
---

# Spec: Stop ends a turn that does not listen

Line numbers are `app/server.py` on origin/main.

## Design

`stop_proc()` (12987) keeps doing what it does today, and adds one follow-up: three seconds later
(`STOP_ACK_TIMEOUT`, 8945), if the same turn is still running, it is ended by force. The follow-up runs on its
own thread. `stop_proc()` never waits for it.

Checked by the coordinator in `nixi-nixarchy`: the bridge has no answer to `cancel`. `bridge.js` 1820-1822 only calls
`connection.cancel(...).catch(() => {})`. So "the bridge acted on Stop" can only mean "the turn ended".

### Nixi mode

**What identifies the turn.** A new per-turn record, made by `run_bridge()` and stored on the bridge process:
`p.turn`, holding an event `done` and a flag `stopping`. It is not `ST.active_turn`: `run_bridge()` is also
reached outside `/api/ask`, and a number would need a second lookup to tell whether that turn is over.

- `run_bridge()` registers the record under `p.wlock` just before it writes the prompt (9304). If
  `p.group_killed` is already set, it registers nothing and reports "the nixi bridge was stopped, ask again".
- `run_bridge()` sets `done` in its `finally` (9383), also under `p.wlock`. Every way out of the turn passes
  there.

**What Stop does** (the `BRIDGED` branch, 12995-13000), when the bridge is alive:

1. Set `ST.stopped`, as today.
2. Read `p = BRIDGE.proc` once and `turn = p.turn`. Under `p.wlock`: if there is no turn, or it is done, or
   `turn.stopping` is already set, start no follow-up. Otherwise set `turn.stopping`.
3. Start one daemon thread and return. With `cancel=False` (the call from `stop_all()`, 13062) nothing is
   started, as today.

**What the follow-up thread does**, with one deadline of three seconds from Stop:

1. `BRIDGE.send_bounded(p, {"type": "cancel"}, STOP_ACK_TIMEOUT)` (8915). This replaces the plain
   `BRIDGE.send()` at 12999, which holds `BRIDGE.lock` and blocks for ever when the bridge has stopped reading.
   `send_bounded` ties the message to `p`, so it is never written to a newer bridge (8808-8809).
2. If the write did not return in time, go to 4.
3. Wait on `turn.done` for the rest of the three seconds. If it is set, stop here: the bridge and its
   conversation live on (O3).
4. `BRIDGE.kill_group(p, unless=turn.done)` (8924), then publish the note "Stop had to end it by force. The
   conversation starts fresh."

**Two small changes to `kill_group()`:**

- A new optional `unless` event. Inside the `with p.wlock` block that already exists (8928-8929), it returns
  without killing when `unless` is set. So "this turn is not over" and "this bridge is marked killed" are one
  step under one lock.
- Right after the kill, and before `close()` (which can wait for `BRIDGE.lock`), it puts `None` on `p.q`. `run_bridge()` leaves its loop on `None` (9321). Today that `None`
  comes only from the reader at end of output (8772), which never arrives if a program outside the bridge's
  group still holds the output pipe. `stop_all()` gains the same fix.

**The races, one by one.**

| Case | Why it is safe |
|---|---|
| The turn ends by itself in time | `done` is set; the thread stops at step 3, or `kill_group` returns at `unless` |
| The turn ends, and a new turn starts on the same live bridge | The thread holds the old turn's `done`, which is set. A new turn has a new record. The old thread can never kill for it |
| The turn ends in the instant the wait times out | `done.set()` and the kill decision both take `p.wlock`. Either `done` wins and nothing is killed, or `group_killed` wins and no new turn can register on this bridge |
| A program holds the bridge's output open | The `None` put on `p.q` ends `run_bridge()` without waiting for end of output |
| Stop pressed twice | `turn.stopping` allows one follow-up per turn. `kill_group` kills once (8929) |
| `stop_all()` at the same time | It calls `stop_proc(cancel=False)`, which starts nothing. Its own stop request ends the turn (`done` is set) or kills the group. A second `kill_group` finds `group_killed` set, sends no signal and only waits for the retired process (8822-8823) |
| Stop called on the turn's own thread (14992, and 9250) | `stop_proc()` takes no turn lock, joins nothing and returns after starting the thread. The turn's thread goes back to its loop and gets `done`, an error, or `None` |
| The cancel write hangs | It hangs on a helper thread inside `send_bounded`. The kill closes the bridge's end of the pipe, the write fails, and `BRIDGE.lock` is released before `close()` needs it (as `stop_all()` relies on today, 13066-13067) |
| The bridge is replaced before the thread acts | `kill_group(p)` and `close(only=p)` act on `p` only; a newer bridge is never touched (8822) |
| The bridge process was already collected | `kill_group` signals only when `group_killed` was not set, and its comment (8925-8927) explains why a group id is not reused while a member lives. Unchanged |

Forcing ends the bridge, and with it the conversation and the grants on that bridge. The owner accepted this.
ai-mirror control is not revoked: that stays with `stop_all()` (O6).

### Direct mode

**What identifies the turn.** The `Popen` object that `run_claude()` made (8518). Stop captures it once from
`ST.proc` (13001) and passes that object to the timer. The timer never reads `ST.proc`, so it cannot reach a
newer turn's process.

**How a collected pid is never signalled.** A new lock on the process object, `proc.reap`, made right after
`Popen` (8518-8521). Two rules:

- Collecting the process (`poll()` or `wait()`) happens only under `proc.reap`. `run_claude()`'s two waits
  (8539, 8604) become a short loop: take the lock, `poll()`, release, sleep 50 ms, until it has ended. It must
  not block in `wait()` while holding the lock, or the timer could not kill a hung process.
- Signalling happens only under `proc.reap`, and only when `proc.returncode is None`. While that holds, the
  process has not been collected, so the kernel still keeps its pid and group id for it.

`stop_proc()` follows the same rule for its first signal: today's `p.poll()` at 13002 collects outside any
lock.

**What Stop does:** under `p.reap`, if `p.returncode is None`: set `ST.stopped`, send SIGTERM to the group as
today, and, if `p.stop_timer` is not set, start a daemon `threading.Timer(STOP_ACK_TIMEOUT, force, [p])` and
store it.

**What the timer does:** under `p.reap`, if `p.returncode is None`, send SIGKILL to the group
(`ProcessLookupError` ignored) and publish the note "Stop had to end it by force."

**Who cancels the timer.** `run_claude()`, right after it has collected the process. This is tidying only:
a timer that has already fired sees `returncode` set under the lock and does nothing.

| Case | Why it is safe |
|---|---|
| Claude ends by itself in time | `run_claude()` collects it and cancels the timer; a late timer sees `returncode` set |
| A new turn has started | The timer holds the old object; `ST.proc` is not read |
| Stop pressed twice, or `stop_all()` too | One timer per process (`stop_timer`); a second SIGTERM is harmless |
| Stop on the turn's own thread | Only a timer is started; nothing waits |
| A program in Claude's group ignores SIGTERM and holds the output open | SIGKILL reaches the whole group, the pipe closes, the read loop (8545) ends |
| A program that left Claude's group holds the output open | Not solved in direct mode: the read loop waits for it. The owner put this out of scope; the docs say so |

### Docs

`docs/GUIDE.md`: Stop ends a stuck task by force after three seconds; in Nixi mode that starts a fresh
conversation; a program that detached itself from the agent can survive.

## Alternatives rejected

- **Make `/api/stop` call `stop_all()`:** it revokes grants and ai-mirror control on every Stop;
  `test_api_stop_is_not_stop_all` (`tests/test_stop_all.py` 412-416) forbids it.
- **Identify the turn by `ST.active_turn`:** it is `None` for turns outside `/api/ask`, and "is that number
  still running on this bridge" needs the event anyway.
- **Timer that reads `ST.proc` or `BRIDGE.proc` when it fires:** that is how a newer turn gets killed.
- **Wait for the turn inside `stop_proc()`:** one caller holds the turn lock on the turn's own thread.
- **A cancel acknowledgement in the bridge:** needs a change and a release in `nixi-nixarchy`; turn end is
  enough.
- **Read Claude's output through a queue, as the bridge does, to free a held pipe in direct mode:** a larger
  rewrite of `run_claude()` for a case the owner put out of scope.
- **`os.waitid` with `WNOWAIT` in place of the 50 ms loop:** exact too, but the test fakes have no real pid.

## Risks

- A slow but healthy cancel (more than three seconds) loses the Nixi-mode conversation. The note says so.
- The 50 ms loop adds up to 50 ms to the end of every direct-mode turn.
- If a program outside the bridge's group holds the bridge's input pipe open, a hung cancel write may not
  fail after the kill, and `BRIDGE.lock` stays taken. `stop_all()` has the same limit today. Not solved here.
- Test fakes without `wlock`, `reap` or `turn` (`FakeProc`, `tests/test_consent.py` 607-621) must keep
  working: new attributes are read with a default, as `close()` already does (8849).

## Verification

Fake processes only: `tests/fake_grant_bridge.py` for Nixi mode, and a small real script for direct mode.

- O1: a direct-mode process that ignores SIGTERM is gone within five seconds of `stop_proc()`, the turn lock is
  free, and the next ask is accepted. The same with a child in its group that ignores SIGTERM.
- O2: a fake bridge that ignores `cancel` (`read_stdin` on, no `done`) is killed within five seconds,
  `run_bridge()` returns, the lock is free. The same with a grandchild outside the group holding the output.
- O3: a turn that ends one second after Stop: the bridge process is the same object afterwards and alive; in
  direct mode no SIGKILL is sent (spy on `os.killpg`).
- O4: Stop, the turn ends, a second turn starts on the same bridge, four seconds pass: the bridge is alive and
  the second turn finishes. Direct mode: the timer fires after the process was collected and `os.killpg` is
  not called. Stop twice starts one follow-up.
- O5: with a fake bridge that never reads its input and a full pipe, `stop_proc()` returns in under 0.2
  seconds, also when called while the turn lock is held.
- O6: `test_api_stop_is_not_stop_all` passes unchanged; a forced stop does not call ai-mirror's revoke.
- Unchanged and green: `tests/test_stop_all.py`, `tests/test_grant_reader.py`, `tests/test_signin.py`,
  `tests/test_consent.py`, `tests/test_steer_bridge.py`.

Each new test has a red run against origin/main, where it hangs until its own timeout.

Not checked: `Wake.check`'s call (6506) beyond its line, and whether `bridge.js` exits when its input closes.
