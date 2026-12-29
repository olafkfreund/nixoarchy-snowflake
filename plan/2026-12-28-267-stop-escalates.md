---
status: approved
issue: 267
spec: spec/2026-12-28-267-stop-escalates.md
tiers:
  1: "heavy — concurrency: a delayed kill in direct mode that must never signal a collected pid"
  2: "heavy — concurrency: the bridge's forced end must also end the turn that waits on it"
  3: "heavy — concurrency: a delayed kill in Nixi mode that must never hit a finished or newer turn"
  4: "light — documentation, one paragraph in one file, checked by test_docs_names.py"
reviewers:
  - codex (plan)   # team default for a plan draft
  - agy (diff)     # read of the finished diff by a provider other than the implementer
files:
  - plan/2026-12-28-267-stop-escalates.md
  - app/server.py
  - tests/test_stop_escalates.py     # new
  - tests/fake_grant_bridge.py       # four new options for the fake bridge
  - tests/fake_stubborn_agent.py     # new: a stand-in for Claude that ignores SIGTERM (no test_ prefix)
  - tests/test_consent.py            # only if an assertion needs the cancel line the instant stop_proc() returns
  - tests/test_camera.py             # the same
  - tests/test_bridge.py             # the same (skipped without NIXI_SRC)
  - docs/GUIDE.md
dependencies: []
---

# Plan: Stop ends a turn that does not listen (#267)

No coders: the manager does the steps in one session, in order.

Line numbers are `app/server.py` on origin/main at 265ba57. Other fixes may land first and move them; find the
code by name.

## Proposed split (the owner decides)

The review showed that the Nixi-mode half is much harder than the direct-mode half. I recommend two pull
requests from this one plan:

- **Part A, direct mode:** step 1, and the direct-mode sentence of step 4. Small, and its safety rule is
  simple and complete. `Refs #267`.
- **Part B, Nixi mode:** steps 2 and 3, and the rest of step 4. Starts when A is merged. `Closes #267`.

The parts touch different functions and share only the new test file. If the owner says no to the split,
the steps run in the same order in one pull request.

## Changes to the approved intent and spec

Points where this plan differs from what was approved. They need the owner's yes with the plan.

1. **O1 has an exception the intent already names as out of scope.** In direct mode, a program that left
   Claude's process group and still holds Claude's output open keeps the turn waiting. The forced stop does
   not reach it. Proposed O1:

   > **O1.** In direct mode, a turn whose process ignores Stop is ended by force within a few seconds, and the
   > next question is accepted. The exception is a program that left the agent's process group and keeps its
   > output open.

2. **O2 is narrower.** The bridge has one write lock for everything (`Bridge.lock`, 8672): a prompt, a
   cancel, retiring the bridge (8825) and starting a new one (8707) all take it. If a write to the bridge
   hangs and a program outside the bridge's process group still holds the bridge's input pipe open, the
   write never fails, the lock is never free, the turn does not return and no new question is accepted until
   Nixi is restarted. Killing the bridge does not help, and closing our end of the pipe does not wake the
   blocked write. `stop_all()` has this limit today. Solving it means a write lock per bridge process, which
   is a rewrite of `Bridge` and not part of this fix. Proposed O2:

   > **O2.** In Nixi mode, a turn whose bridge does not act on Stop is ended within a few seconds, and the
   > next question is accepted. The exception is a program outside the bridge's process group that keeps
   > the bridge's input open while the bridge has stopped reading.

3. **O6 is split.** A Stop the agent obeys leaves grants and ai-mirror control alone, as today. A forced
   stop in Nixi mode ends the bridge, and the grants and the sign-in on that bridge end with it
   (`BRIDGE_GONE`, 8943). ai-mirror control is still not revoked. Proposed O6:

   > **O6.** Stop still ends only the turn. When Stop has to end the bridge by force, the grants on that
   > bridge end with it. ai-mirror control is left alone in both cases.

4. **A cancel is never written into another turn (new).** Today a cancel goes to whatever bridge is live.
   Now it is written only for the turn that Stop saw, or to a bridge with no turn running.
5. **A Stop just before the prompt is written now stops that turn (new).** The prompt is not sent. Today
   that Stop is lost (the code says so at 15058).
6. **Where the turn record lives.** The spec puts it on the bridge process (`p.turn`, under `p.wlock`). The
   plan puts it on the `Bridge` object with its own small lock, and checks it inside the write lock through
   the hook `send()` already has (`obj.ok()`, 8810). Reason: test stand-ins for the process are bare `Mock`
   objects, which invent any attribute, and Stop must not wait for a lock.
7. **Direct mode collects differently.** The spec's lock stays, but there is no polling loop: the turn waits
   for the process to exit without collecting it, then collects it under the lock. Stop itself never
   collects.
8. **`kill_group()` now answers** whether this caller did the kill. Existing callers ignore the answer.
9. **O5 stays at 0.2 seconds** as the spec says. The first draft of this plan said 0.5; that is withdrawn.
10. **One new small lock, `STOP_LOCK` (new).** It answers "which turn does this Stop mean". The spec had no
    such lock. Nothing slow happens under it: only flags and the record are read and set.

## Approved decisions

`stop_proc()` (12987) asks once and never checks. In direct mode it sends one SIGTERM (13001-13007) and
`run_claude()` then waits for ever (8604). In Nixi mode it writes one `cancel` with no time limit (12999) and
`run_bridge()` reads until the turn ends (9321). The bridge sends no answer to `cancel` (checked in
`nixi-nixarchy`, `bridge.js` 1820-1822), so "acted on Stop" means "the turn ended".

1. **Follow-up after three seconds** (`STOP_ACK_TIMEOUT`, 8945), off the caller's thread. `stop_proc()` takes
   no lock that can be held during a write or a wait, joins nothing and returns at once.

### Direct mode

2. **Who collects, who signals.** Today: `run_claude()` collects (`proc.wait()`, 8539 and 8604), and so does
   Stop (`p.poll()`, 13002). Stop signals (13005), and so does the consent take-back (8536).
3. **The rule: the process is collected in one place only, and nobody signals after that.**
   - `run_claude()` gives the process a lock `proc.reap` and a flag `proc.collected = False` right after
     `Popen` (8518), before `ST.proc = proc`.
   - A helper `_collect(proc)` replaces both `proc.wait()` calls: it waits for the exit with
     `os.waitid(os.P_PID, proc.pid, os.WEXITED | os.WNOWAIT)`, which leaves the process uncollected, then
     takes `proc.reap`, calls `proc.wait()` (which returns at once), sets `collected` and cancels the timer.
     For a stand-in that is not a real child `waitid` raises and the helper goes straight to `wait()`.
   - Stop's `p.poll()` (13002) goes away. Stop takes `proc.reap` without waiting
     (`acquire(blocking=False)`): if it does not get it, the process is being collected or another Stop or
     the timer is acting, and this Stop does nothing. The timer runs on its own thread and waits for the
     lock, so a Stop that holds it at that moment cannot make the kill disappear. Both do nothing when
     `collected` is true.
   - Every holder keeps `proc.reap` briefly: `_collect()` (the process has already exited, `wait()`
     returns at once), Stop (a flag, one signal, starting a timer) and the timer (one signal).
   - Stop sets `ST.stopped` while it holds `proc.reap` and has seen `collected` false. The turn cannot
     finish and a next turn cannot reset the flag while that lock is held, so the flag always lands on the
     turn Stop meant. Direct mode has no pause between "flag" and "which process".
   - **What this guarantees:** while the leader is not collected, its pid, and so its group id, cannot be
     given to another process. Every signal is sent in that state. No gap is left in direct mode.
4. **Stop acts on the group, not on the leader.** When the leader has exited but a child in its group still
   holds the output, `run_claude()` is still reading (8545) and the process is not collected, so Stop sends
   SIGTERM and the timer SIGKILL to the group. Today Stop's `poll()` collects the leader and then does
   nothing.
5. **The timer:** one per process (`proc.stop_timer`, set under `proc.reap`), a daemon `threading.Timer` of
   `STOP_ACK_TIMEOUT`. It gets the process object from Stop and never reads `ST.proc`. If it sent SIGKILL it
   publishes "Stop had to end it by force.", after it released the lock. It starts for `stop_all()` too.

### Nixi mode

6. **Who collects, who signals.** Collectors: `Bridge.alive()` (8691-8693, called from many places, Stop
   included), `close()` (8834, 8851-8858) and `_reap()` (8863). Signallers: `kill_group()` (8932), `close()`
   after its own two-second wait (8857, the process is not collected then), and the start-up timer (8713).
7. **What holds for the new follow-up:** it kills only through `kill_group()`, and only while the turn it
   belongs to is not finished (decision 10). `run_bridge()` marks its turn finished before it retires the
   bridge. So the follow-up never signals a bridge that its own turn collected.
8. **The gap that stays.** `kill_group()` has no "collected" guard on purpose (8926-8927: a collected leader
   can leave a child). For a wrong group to be hit, all of this must happen inside the three seconds: the
   leader dies and is collected by some `alive()` call, every member of its group exits, a program outside
   the group still holds the bridge's output so the turn keeps waiting, and the system hands the same
   number to a new process group. `stop_all()` and `ask_ack()` have the same gap today. It is left as it is.
9. **The turn record:** a small class `Turn` (the bridge process, an event `done`, a lock, the flags
   `stopping` and `written`, a reason), kept in `BRIDGE.turn`. `Turn.finish()` sets `done` under the
   record's lock.
10. **`kill_group(p, turn=None)`** (8924): inside its `with p.wlock` block, and for a given `turn` also under
    the record's lock, it returns `False` without killing when the turn is finished; else it marks and kills
    as today. Right after the kill and before `close()` it puts `None` on `p.q`, so `run_bridge()` leaves its
    loop even when a program outside the group holds the output open. It returns `True` only to the caller
    that did the kill. Lock order: `p.wlock`, then the record's lock. Nothing is emitted or called back
    under either.
11. **`STOP_LOCK`: which turn a Stop means.** Three things happen under it, each in one step:
    - the request handler's reset for a new turn (14995-14999, inside `WATCH_LOCK`): `ST.stopped = False`
      and `BRIDGE.turn = None`;
    - `run_bridge()` registers its record, `BRIDGE.turn = rec`, **before** it calls `BRIDGE.send()` (9304),
      so a prompt that is still waiting for the write lock already has one;
    - Stop: `ST.stopped = True`, read `BRIDGE.turn`, and when it is a `Turn` for the live process and not
      finished, claim `stopping` (a second Stop finds it claimed and starts nothing). The camera branch's
      flag (12992) is set under the same lock.
    Lock order: `WATCH_LOCK`, then `STOP_LOCK`; `STOP_LOCK`, then the record's lock. Stop takes no other.
12. **The prompt's `ok()` hook only decides.** It runs in `send()` under `BRIDGE.lock` just before the write
    (8810; consent uses it today, 9293-9294). It now always exists: the consent check as today; then no
    write when `ST.stopped` is true (a Stop came first) or `p.group_killed is True` (the bridge is being
    killed); else it marks `rec.written`. `run_bridge()` reads the reason after `send()` has returned and
    only then emits: `stopped`, or "The nixi bridge was stopped. Ask again.", or the consent refusal as
    today, and finishes the record.
13. **The turn is finished when its last event is taken, not when it has been shown.** `run_bridge()` calls
    `rec.finish()` as soon as it takes `done`, `error`, `fatal` or the end of output from the queue, before
    it emits anything for it, and again before each `BRIDGE.close(only=p)` and in its `finally`. A slow
    page cannot make a finished turn look stuck.
13a. **The follow-up thread** gets `(p, rec, deadline)`:
    - it sends `cancel` with `BRIDGE.send_bounded()` (8915), bounded by the deadline. The cancel's own
      `ok()` hook, under `BRIDGE.lock`: with a record, write only while `BRIDGE.turn is rec` and `rec` is
      written and not finished; without one, write only when no written, unfinished turn exists;
    - with a record it then waits for `rec.done` until the deadline (three seconds from Stop). Whether the
      write went out, was refused or hung does not matter: the only question is whether the turn ended;
    - not ended: `BRIDGE.kill_group(p, turn=rec)`. That also frees an earlier write that hung on a deaf
      bridge. If it answers `True`, the note "Stop had to end it by force. The conversation starts fresh."

### The orders, traced

R = the handler's reset, G = register, K = the prompt's `ok()`, S = Stop's one step, F = finish, C = the
cancel's `ok()`, X = the kill block. A and B are two turns one after the other; a turn holds `ST.lock`, so
F(A) always comes before R(B).

| Order | What happens |
|---|---|
| R G K S | The normal case. S claims the record; C writes the cancel; the turn ends or X kills at the deadline |
| R S G K | S finds no record and sets the flag. K sees the flag: the prompt is not written, the turn says stopped. C may write to the idle bridge, as today |
| R G S K | S claims the record. K sees the flag: not written. F follows at once, so X does nothing and C refuses (not written) |
| G, write lock held by an older hung write, S | S claims the record. C cannot get the lock. At the deadline X kills, the old write fails, K sees the flag, the turn says stopped |
| S(A) F(A) R(B) G(B) K(B), then late C(A) | `BRIDGE.turn` is B's record, not A's: C refuses. B is not touched |
| S(A) F(A), then late X(A) | A is finished: X returns without killing |
| S(A), X(A) marks, F(A), R(B) G(B) K(B) | K sees `group_killed`: B's prompt is not written to the dying bridge; B says "Ask again." |
| S paused before its step, F(A), R(B), then S | S is one step: it runs wholly before R(B) (the flag is reset, A's record is cleared) or wholly after (it means B, which is right: B is the running turn) |
| S, S | The second S finds `stopping` claimed: one cancel, one follow-up |
| K takes `done`, F, emit blocks 5 s | The follow-up's wait saw `done`: no kill |
| Direct: S holds `proc.reap`, timer fires | The timer waits for the lock, then kills if not collected |
| Direct: S while the process is being collected | S does not get the lock and does nothing: the turn has ended |
| Direct: timer after collection | `collected` is true: no signal |

14. **`stop_all()` (13040) is not changed.** It calls `stop_proc(cancel=False)`, which starts no follow-up
    in Nixi mode.
15. **Grants die with a forced bridge; ai-mirror control is not revoked** by Stop. `/api/stop` does not
    become `stop_all()`.

## Done when

O1, O2 and O6 are written as proposed in "Changes", points 1 to 3.

| Outcome | Proven by | When |
|---|---|---|
| O1 In direct mode, a turn whose process ignores Stop is ended by force within a few seconds, and the next question is accepted. The exception is a program that left the agent's process group and keeps its output open | `tests/test_stop_escalates.py` `Direct`: a real process that ignores SIGTERM, alone, with a child in its group, and gone itself while the child holds the output, is ended within 5 s of `stop_proc()`; `run_claude()` has returned and a second run starts; a second Stop that holds the lock when the timer fires does not prevent the kill | pre-merge |
| O2 In Nixi mode, a turn whose bridge does not act on Stop is ended within a few seconds, and the next question is accepted. The exception is a program outside the bridge's process group that keeps the bridge's input open while the bridge has stopped reading | `Bridged`: a fake bridge that ignores `cancel`, a deaf one with a full pipe, and one with a detached child holding its output are killed within 5 s; the turn has returned and given back the turn lock; a second turn takes the lock and runs on a new bridge | pre-merge |
| O3 A turn that stops by itself in time is not killed, and in Nixi mode the bridge and its conversation stay alive | `Bridged`: the turn ends 1 s after Stop, and 4 s later the bridge is the same live process, also when showing the last event blocks for 5 s; `Direct`: no SIGKILL is sent | pre-merge |
| O4 A late forced stop or a late cancel never hits a newer turn or an unrelated process | `Bridged`: a cancel held back until the next turn runs is not written and that turn finishes; a Stop before the prompt, in both lock orders, stops that turn only; a Stop held inside its step while the next turn starts does not touch that turn; Stop twice starts one follow-up. `Direct`: a timer that fires after the process was collected sends no signal | pre-merge |
| O5 Stop itself returns at once, also when the bridge has stopped reading | `Bridged`: with a deaf bridge, a full pipe and the turn lock held, `stop_proc()` returns in under 0.2 s; called from the turn's own `emit` it returns too | pre-merge |
| O6 Stop still ends only the turn. When Stop has to end the bridge by force, the grants on that bridge end with it. ai-mirror control is left alone in both cases | `tests/test_stop_all.py` `test_api_stop_is_not_stop_all` passes unchanged. `Bridged`, a Stop obeyed in time: a recorder in `BRIDGE_GONE` is not called and `mirror.log` is empty. A forced stop: the recorder is called once and `mirror.log` is empty | pre-merge |

## Steps

### Part A: direct mode

1. `app/server.py:8506-8612` (`run_claude`) and `13001-13007` (`stop_proc`, direct mode). Tests first.
   - New `tests/fake_stubborn_agent.py`: ignores SIGTERM and reads its input to the end. Options: start a
     child in its group that also ignores SIGTERM and inherits the output; exit by itself one second after
     the first SIGTERM; exit at once and leave the child. It writes a "ready" file, with the child's pid,
     only after its own handler and the child's are installed.
   - New `tests/test_stop_escalates.py`, class `Direct`: the real `run_claude()` on a thread with `BRIDGED`
     off, `claude_bin` patched to `sys.executable` and `build_cmd` patched to return the stand-in's command
     line. Nothing else in `run_claude()` or `stop_proc()` is mocked. Every case waits for the "ready" file
     before it calls `stop_proc()`.
     - **ignores Stop**, alone and with the child: within 5 s of `stop_proc()` the pids are gone,
       `run_claude()` has returned, the events hold `stopped`, the bus got the note once, and a second
       `run_claude()` starts.
     - **leader gone, child holds the output:** the same asserts. Then the same again with a second
       `stop_proc()` one second after the first: one timer, one note.
     - **stops in time:** the stand-in exits after one second. With `os.killpg` wrapped by a spy that calls
       the real one, only SIGTERM was sent, also four seconds later, and no note.
     - **second Stop at expiry:** the `os.killpg` spy makes the second Stop's SIGTERM wait on an event, so
       that Stop holds `proc.reap` when the timer fires. Release it half a second later: SIGKILL is still
       sent and the turn ends within 5 s of the first Stop.
     - **collected before the timer:** let the process end and `run_claude()` return, then call the timer's
       function by hand with the old object: the spy saw no call.
   - Red run on origin/main, each for its own reason: "ignores Stop" fails because the process is alive
     after 5 s; "leader gone" fails because the turn thread is alive after 5 s (Stop collected the leader
     and sent nothing).
   - Code: decisions 3 to 5. `_collect(proc)` at 8539 and 8604. In `stop_proc()` the direct branch becomes:
     take `p.reap` without waiting; if `p.collected`, return; set `ST.stopped`; SIGTERM to the group as
     today; start the timer if `p.stop_timer` is not set. The timer function takes the lock with a plain
     `with`, and publishes after it released it.

   → verify by
   `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_stop_escalates.py test_consent.py test_camera.py test_stop_all.py`.
   Deps: none
   Traps:
   - Never call `wait()` or `poll()` on the process outside `_collect()`. `grep -n "ST\.proc" app/server.py`
     must show only 8521, 8540, 8606 and Stop's read.
   - Stop never waits for `proc.reap` (`acquire(blocking=False)`): it must return at once. The timer does
     wait. Nobody may hold `proc.reap` across anything slow.
   - `FakeProc` (`tests/test_consent.py` 607-624) says `wait()` is 0 while `poll()` is `None`, has
     `returncode = 0` from the start and a pid that is not a child. That is why the rule uses its own flag
     `collected`, set by `run_claude()` on whatever `Popen` returned, and no polling. `reap` and `collected`
     are always set there, so they are read without a default.
   - The consent take-back (8534-8540) sends its SIGTERM on the turn's own thread before it collects, which
     is safe. It gets no timer: a process that ignores that SIGTERM still hangs there. Out of scope; say so
     in the PR.
   - A cleanup added in `setUp` kills each stand-in's group and the child by pid before anything joins a
     thread, so a red run ends.
   - The stand-in agent must not be collected as a test: no `test_` prefix.
   Skills: none

### Part B: Nixi mode

2. `app/server.py:8924-8935`, `kill_group()`. Tests first.
   - `tests/fake_grant_bridge.py`, four options, each documented in its header: `detached` (path): start a
     `sleep 300` in its own session that inherits our output but not our input, and write its pid there;
     `deaf_after` (message type): after reading one message of that type, never read input again;
     `on_delay` ({type: seconds}): wait that long before the `on` events of that type; `turn_delay`
     (seconds): wait that long before the turn's events.
   - `tests/test_stop_escalates.py`, class `Bridged`, built on `StopBase` (`tests/test_stop_all.py` 35-76,
     imported as a module as line 14 there does). Its `setUp` adds one cleanup after the inherited ones, so
     it runs first: kill every detached pid and every fake's group by pid. The inherited cleanup calls
     `close()` before it kills (`tests/test_grant_reader.py` 51-58), and `close()` can wait for a lock that
     only the kill frees.
   - A helper `turn()` runs a turn the way the request handler does: take `ST.lock`, set
     `ST.stopped = False` (14999), call `run_bridge()`, release. A second turn must get the lock within 5 s.
   - First case, `test_stop_all_ends_a_turn_whose_output_is_held`: the fake with `grants=True`, `detached`,
     `turn=[{"type":"text","text":"x"}]` (no `done`) and no `ack`, so the stop request gets no answer and
     `ask_ack` kills the group after three seconds (8905). Run `turn()` in a thread; call `stop_all()`;
     assert the turn thread ends within 6 s of the call. Do not let the fake answer the stop with a `fatal`:
     that ends the turn by itself and proves nothing.
   - Red run on origin/main: that case fails because the turn thread is still alive after 6 s (the reader
     never sees the end of output).
   - Code: decision 10 without a caller for `turn` yet (step 3 proves it): the `turn` argument, the `None`
     on `p.q` after the kill and before `self.close(only=p)`, and the answer.

   → verify by
   `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_stop_escalates.py test_stop_all.py test_grant_reader.py test_signin.py`.
   Deps: none (1 only if the split is refused: same test file)
   Traps:
   - Five callers use `kill_group` today (8882, 8905, 13067, 13076, 13081); `turn` must default to today's
     behaviour and they ignore the answer.
   - A second `None` from the reader later lands on the queue of a retired process; nothing reads it.
   - `run_bridge()` drains old queue entries at its start (9296-9303) and keeps a `None`: that is for the same
     process only and is right.
   - Tests never touch a live Nixi or bridge: only `fake_grant_bridge.py`, a PATH that holds only `sleep`, and
     a throwaway HOME. Kill leftovers by pid, never with `pkill -f`.
   Skills: none

3. `app/server.py:8666-8672` (`Bridge`), `9221-9387` (`run_bridge`) and `12995-13000` (`stop_proc`, Nixi mode).
   Tests first.
   - `Bridged`, every case through the real `stop_proc()` with `BRIDGED` on, a real fake bridge and `turn()`
     in a thread. `kill_group` and `send` are watched by spies that call the real functions.
     - **ignores Stop:** `turn=[text]`, no `done`. After `stop_proc()` the bridge process has ended within
       5 s, the turn thread has ended, its events hold `stopped`, the bus got the "by force" note once, the
       `BRIDGE_GONE` recorder ran once, `mirror.log` is empty, and a second `turn()` on a new bridge returns
       `done`.
     - **stops in time:** `on={"cancel":[{"type":"done"}]}`, `on_delay={"cancel":1}`. Four seconds after Stop
       `BRIDGE.proc` is the same object and alive, no "by force" note, the `BRIDGE_GONE` recorder did not
       run, `mirror.log` is empty.
     - **late cancel, newer turn:** turn A with `turn_delay=1` ends by itself. The `send` spy holds every
       `cancel` at a gate before the real `send`. Stop during A; A ends; start turn B, whose fake answers
       after 4 s; open the gate once B's prompt is in the fake's log. The log never gets a `cancel` line, B
       finishes with `result` on the same process, `kill_group` was not called.
     - **Stop paused, next turn:** turn A with `turn_delay=1`; turn B's fake answers `done` to a cancel.
       A barrier inside Stop: `STOP_LOCK` is replaced by a wrapper around a real lock whose `__enter__`
       waits on an event on Stop's thread only. Call `stop_proc()` on a thread during A: it waits before
       its step. A ends; start B; open the barrier once B's prompt is in the log. Stop then acts on one
       turn only: A's events hold `result` and no `stopped`; B gets one `cancel` after its prompt and says
       `stopped`; `kill_group` was not called and the bridge is the same live process.
     - **older write hung:** a deaf bridge with a full pipe and a pad write blocked on a thread, holding
       the write lock. Start a turn (its prompt waits for the lock), `stop_proc()`: within 5 s the turn
       thread has ended with `stopped`, the fake's log has no `prompt` line, and a second `turn()` runs.
     - **slow page:** `on={"cancel":[{"type":"done"}]}`, and an `emit` that blocks 5 s on the `stopped`
       event. Stop: 5 s later the bridge is the same live process and `kill_group` was not called.
     - **Stop before the prompt, prompt first:** the spy holds the prompt and the cancel at the gate; start
       the turn, call `stop_proc()`, let the prompt in, then the cancel. The fake's log has no `prompt`
       line, the events hold `stopped`, the turn returned, the bridge is the same live process 4 s later.
     - **Stop before the prompt, cancel first:** the same with the cancel let in first. The same asserts.
     - **deaf bridge:** `deaf_after="prompt"`, then a 400 000-character pad write on a thread to fill the pipe
       (as `tests/test_stop_all.py` 315 does). With the test holding nothing but the turn running, run
       `stop_proc()` on a thread and `join(0.2)`: it has returned. Within 5 s the bridge is dead, the turn
       thread has ended and a second `turn()` runs.
     - **turn's own thread:** call `stop_proc()` from inside the turn's `emit` callback: it returns, and the
       turn ends within 5 s.
     - **Stop twice:** two `stop_proc()` calls; the log holds one `cancel` line and `kill_group` ran once.
     - **with `stop_all()`:** a grants bridge with `ack` and `on={"stop":[{"type":"done"}]}`, so the turn
       really ends. `stop_proc()` then `stop_all()` at once: 4 s later the bridge is alive and `kill_group`
       was not called.
     - **stand-in bridge:** with `BRIDGE.proc` a bare `mock.Mock(q=…)` as `tests/test_steer_bridge.py` 104
       builds it, a turn runs as today, and `stop_proc()` returns and raises nothing on its thread.
   - Red run on origin/main: "ignores Stop" fails because the bridge is alive after 5 s; "deaf bridge" fails
     because `stop_proc()` has not returned after 0.2 s; "Stop before the prompt" fails because the log has a
     `prompt` line; "older write hung" fails because the turn thread is alive after 5 s. No red case depends on a new argument or name, and each red run ends because of the
     kill-first cleanup.
   - Code: decisions 9 and 11 to 13a.
     - `class Turn` next to `ForProc`; `self.turn = None` in `Bridge.__init__` (8672); `STOP_LOCK` next to
       `WATCH_LOCK`.
     - The handler's reset (14995-14999): inside it, under `STOP_LOCK`, `ST.stopped = False` and
       `BRIDGE.turn = None`.
     - `run_bridge()`: make `rec = Turn(p)` and register it under `STOP_LOCK` before `BRIDGE.send(msg)`
       (9304); `msg.ok` is always set (9293-9294) to the hook of decision 12. When `send()` answers `None` or
       `False`: `rec.finish()`, then emit by `rec`'s reason. `rec.finish()` before every emit that is
       followed by a `return` in the read loop (9321-9376: `done`, `error`, `fatal` and any other), right
       after the loop, and in the `finally` (9383).
     - `stop_proc()`: the camera flag (12992) and the `BRIDGED` branch as in decision 11. Use
       `isinstance(BRIDGE.turn, Turn)`, so a mocked `BRIDGE` gives no record.
     - The follow-up function: decision 13a.

   → verify by
   `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_stop_escalates.py test_stop_all.py test_grant_reader.py test_signin.py test_consent.py test_steer_bridge.py test_lang.py test_location.py test_plugin_stage.py test_show_agent.py test_stage_actions.py test_timing_desktop.py test_offer_mechanic.py test_camera.py`.
   Deps: 2
   Traps:
   - `stop_proc()` has six callers (6506, 9250, 12983, 13062, 13949, 14992). One runs on the turn's own
     thread while it holds the turn lock (14992), and `emit` can lead there. Never join, never take
     `ST.lock`, never take `BRIDGE.lock` or `p.wlock` in `stop_proc()` itself.
   - Read the whole loop (9321-9376) for returns; a return without `finish()` before its emit is the bug
     of review round 2.
   - The setters of `ST.stopped` are 12992, 12997, 13003 and the reset at 14999; `grep -n "ST\.stopped ="`
     must show no other.
   - Never emit, publish or call back while holding `STOP_LOCK`, `BRIDGE.lock`, `p.wlock` or the record's lock. The
     `ok()` hooks only read and set fields.
   - The only thing read from the bridge process is `getattr(p, "group_killed", False) is True`. A bare
     `Mock` invents attributes, so `is True` and `isinstance` are the honest tests; `hasattr` and a default
     are not. The fixtures the review named (`test_lang.py` 133, `test_location.py` 117,
     `test_plugin_stage.py` 638, `test_show_agent.py` 157, `test_stage_actions.py` 37, `test_steer_bridge.py`
     104, `test_timing_desktop.py` 19, `test_offer_mechanic.py` 21) should then need no change; the verify
     line runs them all. If one does need a change, add it to `files:` and to "Deviations".
   - The kill in the follow-up is reached only by a real turn still running three seconds after Stop. No
     existing fixture does that; a traceback from a thread in the full run means one does.
   - The plain `BRIDGE.send()` at 12999 goes away, so the `cancel` line is no longer there the instant
     `stop_proc()` returns. `tests/test_bridge.py` 144-167 waits for it. Read `tests/test_consent.py` 1445-1449
     and `tests/test_camera.py` 371, 388, 402 before the change; they are in `files:` for this.
   - `tests/test_stop_all.py` 289-308 counts `cancel` lines from `stop_all()`; `stop_proc(cancel=False)` must
     still write none.
   - A second bare `run_bridge()` after a Stop is refused unless `ST.stopped` is reset: use `turn()`.
   - Do not test the exception of O2 (a held input pipe): that test would hang by design.
   Skills: none

### Both parts

4. `docs/GUIDE.md`: where Stop is described (`grep -n -i "stop" docs/GUIDE.md`), add: Stop ends a stuck task
   by force after three seconds; in Nixi mode that starts a fresh conversation and ends the grants on it; a
   program that detached itself from the agent can survive and, in the two cases of "Changes" points 1 and
   2, keep the task waiting until Nixi restarts. With the split, each part adds its own sentences.
   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_docs_names.py`.
   Deps: 1 (part A's sentences); 3 (part B's)
   Traps: promise no more than "Changes" points 1 to 3 allow.
   Skills: none

## Post-merge

1. After the next deploy on p620, in Nixi mode start a long task and press Stop: it stops, and the next
   question is answered in the same conversation.
2. Correct the intent's O1, O2 and O6 as approved in "Changes", in its own commit.
3. Comment `@codex review` on each PR when it is opened.

## Tests

- `nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py --exclude test_accessories_fit.py --exclude test_new_character_fit.py`:
  all pass, and the output holds no traceback from a thread.
- `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_stop_escalates.py` twenty times in a row: all
  pass. These tests wait on real processes and clocks; a flaky one is a finding, not noise.

## Rollback

Revert the commits in reverse order. Step 1 can be reverted alone. Step 2 only after step 3. No setting or
stored data changes.

Before each commit run `git status`; never `git add -A`. Run `graphify update .` after the code steps.

## Deviations

- Step 3: a turn that finds Stop was already pressed when it registers does not try to send its prompt. The table of orders
  missed one: Stop before the registration, with an older write hanging. That Stop has no record to follow up, so the
  prompt would have waited for the write lock for ever. Test: `test_a_stop_before_the_turn_is_known_beats_a_hung_write`.
- Step 2: the reader does not put its own end marker on the queue when `kill_group()` has put one. The plan called the
  second one harmless; `test_grant_reader.py` checks that there is exactly one.
- Step 3: Stop follows the process its turn remembers (`rec.p`), not a separate read of the live bridge. agy's diff review
  showed an order where the two differ and the turn is never followed up.
- Step 3: when the bridge is already dead and a program outside its group holds its output, Stop only ends the wait. It
  signals nobody, because the group's number may belong to another program by then. Before, Stop did nothing there and the
  turn hung.
- Step 3: the kill itself runs after `p.wlock` and the record's lock are released, as before; only the look and the mark
  are under them. A turn that ends in between is already marked killed, so the next prompt is refused.

## Evidence

Part A (direct mode). Steps 2 and 3 and the Nixi mode sentences of step 4 follow in their own pull request.

- 1 red: `python3 -B .github/ci/run_tests.py test_stop_escalates.py` → failures=4, errors=2: every pid still alive five seconds after Stop, `Popen` has no `collected`
- 1: aaa5061
- 1: `python3 -B .github/ci/run_tests.py test_stop_escalates.py test_consent.py test_camera.py test_stop_all.py` → all passed
- 1: `python3 -B .github/ci/run_tests.py test_stop_escalates.py` twenty times, four at a time → 20 of 20 passed, no thread traceback
- 4: 74029f0
- 4: `python3 -B .github/ci/run_tests.py test_docs_names.py` → ok
- O1: `python3 -B .github/ci/run_tests.py test_stop_escalates.py` → ok, 5 tests
- Full run without the three slow character page tests: 155 of 156 files passed. `test_plugin_stage.py` compares the
  shared temp folder before and after, and another run was using it; with a temp folder of its own it passed.

Part B (Nixi mode).

- 2 red: `python3 -B .github/ci/run_tests.py test_stop_escalates.py` → test_stop_all_ends_a_turn_whose_output_is_held: the turn is still running
- 2: 922d2a7
- 3 red: `python3 -B .github/ci/run_tests.py test_stop_escalates.py` → 8 more cases fail: the bridge is alive after 5 s, Stop has not returned, a cancel reaches the next turn, a prompt is sent after Stop
- 3: 29e6794
- 3: `python3 -B .github/ci/run_tests.py test_stop_escalates.py` cases of `Bridged`, twenty times → 320 of 320 passed
- 4: 826fc95
- O2: `python3 -B .github/ci/run_tests.py test_stop_escalates.py` → ok
- O3: `python3 -B .github/ci/run_tests.py test_stop_escalates.py` → ok
- O4: `python3 -B .github/ci/run_tests.py test_stop_escalates.py` → ok
- O5: `python3 -B .github/ci/run_tests.py test_stop_escalates.py` → ok
- O6: `python3 -B .github/ci/run_tests.py test_stop_escalates.py test_stop_all.py` → ok
- `test_bridge.py` with the real bridge of nixi-nixarchy 0.12.0 and its fake agent → ok, 4 tests (CI skips it)
- Full run without the three slow character page tests: 156 of 156 files passed.

## Review triage

- codex-plan r1: 6 findings
- codex-plan r1 F1 [blocker] a bridge can be collected while the turn is not done and a late `killpg` can then hit a reused group; in direct mode Stop's `poll()` collects an exited leader and skips the kill while a child in the group holds the output (server.py 8693, 8834, 8865, 8928, 13002) => fixed (direct mode: decisions 2 to 5, step 1 "leader gone" case with a second Stop; Nixi mode: decisions 6 and 7; the remaining gap is named in decision 8 and left, it is in `stop_all()` today)
- codex-plan r1 F2 [blocker] the delayed cancel is tied to the process only, so it can be written into the next turn, and a Stop before the prompt is lost (server.py 8806, 8915, 9304) => fixed (decisions 11 to 13; step 3 "late cancel" and both "Stop before the prompt" cases; Changes 4 and 5)
- codex-plan r1 F3 [blocker] after the kill `run_bridge()` calls `close()`, which waits for `BRIDGE.lock`; a writer blocked on a pipe that an outside program holds open blocks the current turn too. And an `emit` under `p.wlock` can come back into `stop_proc()` (server.py 8825, 9381, 14992) => fixed (the first half is not solved small: O2 is narrowed in Changes 2; the second half: decision 11 emits after `send()` returned, and the trap in step 3)
- codex-plan r1 F4 [high] a poll loop hangs with `FakeProc`, whose `wait()` is 0 while `poll()` is `None`; bare `Mock` bridges invent `wlock` and a truthy `group_killed` (test_consent.py 607-624 and eight fixtures) => fixed (no poll loop: decision 3; `is True` and `isinstance`: step 3 trap; three test files that may need a wait are in `files:`)
- codex-plan r1 F5 [high] the red runs do not end: inherited cleanup closes before it kills; direct Stop is not synchronised with the stand-in; the `stop_all()` case has no real `done`; a second bare turn needs the stopped reset and the turn lock (test_grant_reader.py 51-58, fake_grant_bridge.py 63-77, server.py 14999) => fixed (kill-first cleanup and `turn()` in step 2; "ready" file in step 1; `on={"stop":[done]}` in step 3)
- codex-plan r1 F6 [high] O6 promises grants survive a forced stop; O5 went from 0.2 s to 0.5 s unrecorded; the force note can be lost when `done` is set during the kill's cleanup => fixed (Changes 3 and 9; O5 and O6 rows; `kill_group` answers who killed: decision 10 and 13)

- codex-plan r2: 4 findings
- codex-plan r2 F1 [blocker] a second Stop that holds `proc.reap` when the timer fires makes the timer give up, and no other kill is scheduled => fixed (decision 3: the timer waits for the lock; step 1 "second Stop at expiry")
- codex-plan r2 F2 [blocker] Stop sets the flag during turn A, pauses, and then reads and claims turn B's record (server.py 14995-14999) => fixed (decision 11 `STOP_LOCK`; direct mode checked, decision 3 last point; step 3 "Stop paused, next turn"; Changes 10)
- codex-plan r2 F3 [high] a prompt waiting for the write lock has no record, so Stop has nothing to escalate (server.py 8807-8814) => fixed (decisions 11 and 12: register before `send()`; step 3 "older write hung")
- codex-plan r2 F4 [high] the last event is emitted before the record is finished; a stalled page lets the follow-up kill a finished turn (server.py 9362-9367) => fixed (decision 13; step 3 "slow page")

All ten were checked in origin/main and hold. None is rejected. Runs:
`~/.local/state/agent-mcp/runs/2d4bdbd7-c999-43af-b4fd-abf227a80207/final.md` and
`~/.local/state/agent-mcp/runs/85f614cd-caf3-4f3d-bebf-c6e391383e0e/final.md`. No test was run for this
revision. Checked in the CI shell (Python 3.14.8): `os.waitid` with `WNOWAIT` leaves an exited leader uncollected, and
`killpg` then ends a child in its group that ignores SIGTERM. Not checked: the line numbers of the three test files that may need a wait.
- agy-diff r1: 3 findings
- agy-diff r1 F1 `ended()` can look for the note before the timer's thread has published it => fixed (tests/test_stop_escalates.py)
- agy-diff r1 F2 an unhandled exception in `run_claude()` skips `_collect()`, and a dropped `Popen` could then be collected without the mark => rejected: the pending timer holds the `Popen` itself, so it is not dropped before the timer has run; the missing `finally` is older than this change
- agy-diff r1 F3 the note can appear when the process ended by itself just before three seconds => rejected: cosmetic, and no signal reaches another process
- agy-diff r2: 3 findings
- agy-diff r2 F1 [high] Stop reads the live bridge twice, so it can mark a new turn stopped and never follow it up => fixed (29e6794)
- agy-diff r2 F2 a test starts the next turn before the old bridge is retired => fixed (29e6794)
- agy-diff r2 F3 the test helper resets the turn without STOP_LOCK => fixed (29e6794)
