---
status: draft
issue: 267
spec: spec/2026-12-28-267-stop-escalates.md
tiers:
  1: "heavy — concurrency: the bridge's forced end must also end the turn that waits on it"
  2: "heavy — concurrency: a delayed kill in Nixi mode that must never hit a finished or newer turn"
  3: "heavy — concurrency: a delayed kill in direct mode that must never signal a collected pid"
  4: "light — documentation, one paragraph in one file, checked by test_docs_names.py"
reviewers:
  - codex (plan)   # team default for a plan draft
  - agy (diff)     # read of the finished diff by a provider other than the implementer
files:
  - plan/2026-12-28-267-stop-escalates.md
  - app/server.py
  - tests/test_stop_escalates.py     # new
  - tests/fake_grant_bridge.py       # three new options for the fake bridge
  - tests/fake_stubborn_agent.py     # new: a stand-in for Claude that ignores SIGTERM (no test_ prefix)
  - docs/GUIDE.md
dependencies: []
---

# Plan: Stop ends a turn that does not listen (#267)

No coders: the manager does the four steps in one session, in order.

Line numbers are `app/server.py` on origin/main at 265ba57. Other fixes may land first and move them; find the
code by name.

## Changes to the approved intent and spec

Three points where this plan is narrower or more exact than what was approved. They need the owner's yes
with the plan.

1. **O1 has an exception the intent already names as out of scope.** In direct mode, a program that left
   Claude's process group and still holds Claude's output open keeps the turn waiting. The forced stop does
   not reach it. Proposed O1:

   > **O1.** In direct mode, a turn whose process ignores Stop is ended by force within a few seconds, and the
   > next question is accepted. The exception is a program that left the agent's process group and keeps its
   > output open.

2. **O2 has one known limit.** If the cancel write hangs and a program outside the bridge's group keeps the
   bridge's input pipe open, the turn still ends, but the write never fails and the next question waits for
   the bridge's write lock. `stop_all()` has this limit today. It is not solved here; the docs do not promise
   it.
3. **The cancel is always sent.** The spec says Stop starts no follow-up when there is no turn record. Some
   bridge processes have none (test stand-ins, and a bridge between two turns). Today a cancel goes to every
   live bridge. The plan keeps that: with `cancel=True` the cancel is always written, bounded and off the
   caller's thread. Only the waiting and the kill need a turn record.

## Approved decisions

`stop_proc()` (12987) asks once and never checks. In direct mode it sends one SIGTERM (13001-13007) and
`run_claude()` then waits for ever (8604). In Nixi mode it writes one `cancel` with no time limit (12999) and
`run_bridge()` reads until the turn ends (9321). The bridge sends no answer to `cancel` (checked in
`nixi-nixarchy`, `bridge.js` 1820-1822), so "acted on Stop" means "the turn ended".

1. **Follow-up after three seconds** (`STOP_ACK_TIMEOUT`, 8945), on its own thread. `stop_proc()` takes no
   turn lock, joins nothing and returns at once.
2. **Nixi mode, what identifies the turn:** a record on the bridge process, `p.turn`, with an event `done`
   and a flag `stopping`. `run_bridge()` registers it under `p.wlock` just before it writes the prompt (9304)
   and sets `done` in its `finally` (9383), also under `p.wlock`. If `p.group_killed` is already set, it
   registers nothing and reports "the nixi bridge was stopped, ask again".
3. **Nixi mode, the follow-up:** `BRIDGE.send_bounded(p, {"type": "cancel"}, STOP_ACK_TIMEOUT)` (8915); if the
   write did not return, or the turn's `done` is not set within the three seconds counted from Stop,
   `BRIDGE.kill_group(p, unless=turn.done)` and the note "Stop had to end it by force. The conversation
   starts fresh."
4. **`kill_group()` (8924) changes twice.** A new optional `unless` event: inside the existing `with p.wlock`
   block (8928-8929) it returns without killing when the event is set. And right after the kill, before
   `close()` (which can wait for `BRIDGE.lock`), it puts `None` on `p.q`, so `run_bridge()` leaves its loop
   even when a program outside the group holds the output open. All six callers get this (8882, 8905, 13067,
   13076, 13081 and the new one).
5. **One follow-up per turn:** `turn.stopping`, set under `p.wlock`. `kill_group` kills once (8929).
6. **`stop_all()` (13040) is not changed.** It calls `stop_proc(cancel=False)`, which starts nothing.
7. **Direct mode, what identifies the turn:** the `Popen` object from `run_claude()` (8518). Stop reads
   `ST.proc` once (13001) and hands that object to a timer. The timer never reads `ST.proc`.
8. **Direct mode, no signal to a collected pid:** a lock on the process object, `proc.reap`. Collecting
   (`poll()`, `wait()`) happens only under it. Signalling happens only under it and only while
   `proc.returncode is None`. `run_claude()`'s waits (8539, 8604) become a loop: lock, `poll()`, unlock, sleep
   50 ms. `stop_proc()`'s `p.poll()` (13002) moves under the lock.
9. **Direct mode, the timer:** one per process (`p.stop_timer`), a daemon `threading.Timer`. It sends SIGKILL
   to the group and publishes "Stop had to end it by force." `run_claude()` cancels it after collecting the
   process; that is tidying only, the lock rule is what makes it safe.
10. **Grants die with a forced bridge; ai-mirror control is not revoked** by Stop. `/api/stop` does not
    become `stop_all()`.

## Done when

O1 is written as proposed in "Changes", point 1.

| Outcome | Proven by | When |
|---|---|---|
| O1 In direct mode, a turn whose process ignores Stop is ended by force within a few seconds, and the next question is accepted. The exception is a program that left the agent's process group and keeps its output open | `tests/test_stop_escalates.py` `Direct`: a real process that ignores SIGTERM, alone and with a child in its group, is gone within 5 s of `stop_proc()`, `run_claude()` has returned and a second run starts | pre-merge |
| O2 In Nixi mode, a turn whose bridge does not act on Stop is ended within a few seconds, and the next question is accepted | `Bridged`: a fake bridge that ignores `cancel`, and one with a detached child holding its output, are killed within 5 s; `run_bridge()` returns; a new bridge runs a second turn | pre-merge |
| O3 A turn that stops by itself in time is not killed, and in Nixi mode the bridge and its conversation stay alive | `Bridged`: the turn ends 1 s after Stop, and 4 s later the bridge is the same live process; `Direct`: no SIGKILL is sent | pre-merge |
| O4 A late forced stop never hits a newer turn or an unrelated process | `Bridged`: Stop, the turn ends, a second turn on the same bridge runs past the deadline and finishes; `Direct`: a timer that fires after the process was collected sends no signal; Stop twice starts one follow-up | pre-merge |
| O5 Stop itself returns at once, also when the bridge has stopped reading | `Bridged`: with a deaf bridge, a full pipe and the turn lock held, `stop_proc()` returns in under 0.5 s | pre-merge |
| O6 Stop still ends only the turn: grants and ai-mirror control are left alone, as today | `tests/test_stop_all.py` `test_api_stop_is_not_stop_all` passes unchanged; `Bridged`: a forced stop runs no `ai-mirror` command | pre-merge |

## Steps

1. `app/server.py:8924-8935`, `kill_group()`. Tests first.
   - `tests/fake_grant_bridge.py`, three options, each documented in its header: `detached` (path): start a
     `sleep 300` in its own session that inherits our output, and write its pid there; `deaf_after` (message
     type): after reading one message of that type, never read input again; `on_delay` ({type: seconds}):
     wait that long before the `on` events of that type.
   - New `tests/test_stop_escalates.py`, class `Bridged`, built on `StopBase` (`tests/test_stop_all.py`
     35-76, imported as a module as line 14 there does). First case, `test_stop_all_ends_a_turn_whose_output_is_held`:
     start the fake with `grants=True`, `detached`, `turn=[{"type":"text","text":"x"}]` (no `done`) and no
     `ack`, so the stop request gets no answer and `ask_ack` kills the group after three seconds (8905). Run
     `run_bridge()` in a thread; call `stop_all()`; assert the turn thread ends within 6 s of the call. Do
     not let the fake answer the stop with a `fatal`: that ends the turn by itself and proves nothing. Clean
     up the detached pid by number in `addCleanup`.
   - Red run on origin/main: that case fails because the turn thread is still alive after 6 s (the reader
     never sees the end of output).
   - Code: add `unless=None`; inside the `with p.wlock` block return when `unless` is set. After the
     `os.killpg` try and before `self.close(only=p)`, put `None` on `p.q` when the process has one
     (`getattr`). The `unless` path has no caller yet; it is proven in step 2.

   → verify by
   `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_stop_escalates.py test_stop_all.py test_grant_reader.py test_signin.py`.
   Deps: none
   Traps:
   - Six callers use `kill_group`; `unless` must default to today's behaviour.
   - A second `None` from the reader later lands on the queue of a retired process; nothing reads it.
   - `run_bridge()` drains old queue entries at its start (9296-9303) and keeps a `None`: that is for the same
     process only and is right.
   - Tests never touch a live Nixi or bridge: only `fake_grant_bridge.py`, a PATH that holds only `sleep`, and
     a throwaway HOME. Kill leftovers by pid, never with `pkill -f`.
   Skills: none

2. `app/server.py:9221-9387` (`run_bridge`) and `12995-13000` (`stop_proc`, Nixi mode). Tests first.
   - `Bridged`, every case through the real `stop_proc()` with `BRIDGED` on, a real fake bridge and a real
     `run_bridge()` in a thread:
     - **ignores Stop:** `turn=[text]`, no `done`. After `stop_proc()` the bridge process has ended within
       5 s, the turn thread has ended, its events hold `stopped`, the bus got the "by force" note, and a second
       `run_bridge()` on a new bridge returns `done`.
     - **stops in time:** `on={"cancel":[{"type":"done"}]}`, `on_delay={"cancel":1}`. Four seconds after Stop
       `BRIDGE.proc` is the same object and alive, and no "by force" note was published.
     - **newer turn:** as above without the delay; then start a second turn whose fake answers after 4 s; it
       finishes with `result`, on the same process.
     - **deaf bridge:** `deaf_after="prompt"`, then a 400 000-character pad write on a thread to fill the pipe
       (as `tests/test_stop_all.py` 315 does). Run `stop_proc()` on a thread and `join(0.5)`: it has
       returned. Within 5 s the bridge is dead and the turn thread has ended.
     - **turn's own thread:** call `stop_proc()` from inside the turn's `emit` callback: it returns, and the
       turn ends within 5 s.
     - **Stop twice:** two `stop_proc()` calls; the log holds at most two `cancel` lines and exactly one
       follow-up waited (count threads named for it, or spy on `kill_group`, wrapping the real one).
     - **with `stop_all()`:** `stop_proc()` then `stop_all()` at once on a grants bridge that acks: the bridge
       stays alive and `kill_group` is not called.
     - **no ai-mirror:** with a fake `ai-mirror` on PATH (`StopBase.mirror`), a forced stop leaves
       `mirror.log` empty.
     - **stand-in without a record:** a `FakeProc`-like object with no `wlock`: `stop_proc()` still writes one
       `cancel` and kills nothing.
   - Red run on origin/main: "ignores Stop" fails because the bridge is still alive after 5 s; "deaf bridge"
     fails because `stop_proc()` has not returned after 0.5 s. No red case depends on a new argument or name.
   - Code:
     - `run_bridge()`: before `sent = BRIDGE.send(msg)` (9304), under `p.wlock` when the process has one:
       if `p.group_killed`, emit the error of decision 2 and return; else set `p.turn` to a new record. In the
       `finally` at 9383, under `p.wlock`, set the record's `done`. Wrap from 9304 so that every return after
       registration passes the `finally`.
     - `stop_proc()`: in the `BRIDGED` branch read `p = BRIDGE.proc` once. Keep `ST.stopped = True`. When
       `cancel`: under `p.wlock` (if any) take `turn = p.turn` if it exists, is not done and not `stopping`,
       and set `stopping`; then start one daemon thread running the follow-up with `(p, turn, deadline)`.
     - Follow-up: `send_bounded`; if it returned and there is a `turn`, `turn.done.wait(until the deadline)`;
       if the write hung or the wait timed out, `BRIDGE.kill_group(p, unless=turn.done)` and, when
       `p.group_killed` is set and `done` was not, publish the note. With no `turn`, only the write.

   → verify by
   `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_stop_escalates.py test_stop_all.py test_grant_reader.py test_signin.py test_consent.py test_steer_bridge.py test_lang.py test_camera.py`.
   Deps: 1
   Traps:
   - `stop_proc()` has six callers (6506, 9250, 12983, 13062, 13949, 14992). One runs on the turn's own
     thread while it holds the turn lock (14992). Never join, never take `ST.lock`.
   - `kill_group` takes `p.wlock` itself; do not call it while holding `p.wlock`.
   - The plain `BRIDGE.send()` at 12999 goes away. Tests that expected the `cancel` line the instant
     `stop_proc()` returns must wait for it; `tests/test_bridge.py` 135-171 does (it is skipped without
     `NIXI_SRC`, so run it with the bridge source if it is at hand).
   - `tests/test_stop_all.py` 289-308 counts `cancel` lines from `stop_all()`; `stop_proc(cancel=False)` must
     still write none.
   - Stand-ins (`FakeProc`, `tests/test_consent.py` 607-621) have no `wlock`: read new attributes with a
     default, as `close()` does (8849).
   - The spy in "Stop twice" must wrap the real function, or the test proves the mock.
   Skills: none

3. `app/server.py:8506-8612` (`run_claude`) and `13001-13007` (`stop_proc`, direct mode). Tests first.
   - New `tests/fake_stubborn_agent.py`: ignores SIGTERM, optionally starts a child in its group that also
     ignores it, reads its input to the end, then sleeps. An option makes it exit by itself one second after
     the first SIGTERM.
   - `tests/test_stop_escalates.py`, class `Direct`: the real `run_claude()` on a thread with `BRIDGED` off,
     `claude_bin` patched to `sys.executable` and `build_cmd` patched to return the stand-in's command line.
     Nothing else in `run_claude()` or `stop_proc()` is mocked.
     - **ignores Stop**, alone and with the child: within 5 s of `stop_proc()` the pids are gone,
       `run_claude()` has returned, the events hold `stopped`, the bus got the note, and a second
       `run_claude()` starts.
     - **stops in time:** the stand-in exits after one second. With `os.killpg` wrapped by a spy, only SIGTERM
       was sent, also four seconds later.
     - **collected before the timer:** let the process end and `run_claude()` return, then call the timer's
       function by hand with the old object: the spy saw no call.
     - **Stop twice:** one timer object on the process.
   - Red run on origin/main: "ignores Stop" fails because the process is still alive after 5 s.
   - Code: `proc.reap = threading.Lock()` right after `Popen` (8518), before `ST.proc = proc`. A small
     `_reap(proc)` loop for 8539 and 8604. After each, cancel `proc.stop_timer` if set. `stop_proc()` and the
     timer function as in decisions 8 and 9.

   → verify by
   `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_stop_escalates.py test_consent.py test_camera.py test_stop_all.py`.
   Deps: 2 (same file and function; the logic is independent)
   Traps:
   - Never block in `wait()` while holding `proc.reap`: the timer could not kill a hung process.
   - The consent path (8534-8540) sends its own SIGTERM and then waits. It gets the loop, but no timer: a
     process that ignores that SIGTERM still hangs there. Out of scope; note it in the PR.
   - Stand-ins for `Popen` in existing tests may lack `reap` or return odd `poll()` values: read `reap` with a
     default and keep their tests green before changing anything else.
   - The stand-in agent must not be collected as a test: no `test_` prefix.
   - Each test kills its leftovers by pid in `addCleanup`.
   Skills: none

4. `docs/GUIDE.md`: where Stop is described (`grep -n -i "stop" docs/GUIDE.md`), add: Stop ends a stuck task
   by force after three seconds; in Nixi mode that starts a fresh conversation and ends the grants on it; a
   program that detached itself from the agent can survive, and in a build without nixi's bridge it can keep
   the task waiting.
   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_docs_names.py`.
   Deps: 2, 3
   Traps: promise no more than "Changes" points 1 and 2 allow.
   Skills: none

## Post-merge

1. After the next deploy on p620, in Nixi mode start a long task and press Stop: it stops, and the next
   question is answered in the same conversation.
2. Correct the intent's O1 as approved in "Changes", in its own commit.
3. Comment `@codex review` on the PR when it is opened.

## Tests

- `nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py --exclude test_accessories_fit.py --exclude test_new_character_fit.py`:
  all pass.
- `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_stop_escalates.py` twenty times in a row: all
  pass. These tests wait on real processes and clocks; a flaky one is a finding, not noise.

## Rollback

Revert the commits in reverse order. Steps 2 and 3 can be reverted alone; step 1 only after step 2. No
setting or stored data changes.

Before each commit run `git status`; never `git add -A`. Run `graphify update .` after the code steps.

## Deviations

None yet.

## Evidence

None yet.

## Review triage

None yet.
