---
status: approved
issue: 227
author: olafkfreund
tiers:
  1: "standard — a fake-bridge case that forces the timing; test-only, one file"
  2: "standard — child-process cleanup in Bridge.close(); no locking change, checked by step 1's test turning green"
reviewers:
  - codex (plan)    # agent-team default plan reviewer
  - codex (diff)    # agent-team diff reviewer: the manager (Claude) implements every step
files:
  - plan/2026-12-21-227-bridge-close-stdin.md
  - tests/test_desktop_agents.py
  - app/server.py
  - graphify-out/**                  # `graphify update .` after code changes (AGENTS.md rule 3)
dependencies: []
---

# Plan: Bridge.close() closes the child's stdin

## Why

`tests/test_desktop_agents.py::test_eof_and_fatal_release_lock_and_clear_state` fails
about 3 in 40 runs (measured on main, 2026-12-21) with a chained `BrokenPipeError` and no
stack frames. Codex and Fable found the same cause independently and both reproduced it
by forcing the timing:

1. In the `["omarchy"]` case the fake child exits. `bridge_desktop_agents()`
   (`app/server.py:11715`) reads EOF and calls `BRIDGE.close()` (`:11735`).
2. If the child has closed its pipes but is not yet reaped, `close()` sees
   `p.poll() is None` (`:8024`) and writes `{"type":"close"}` (`:8027-8028`). The
   `BrokenPipeError` is caught, but the line stays in the text-mode stdin buffer.
3. The test's cleanup `p.stdin.close()` (`tests/test_desktop_agents.py:94-95`) flushes it
   again and raises twice (text layer, then buffer). unittest calls that builtin directly,
   so there are no Python frames.

The server itself is not harmed: the request returns 502 and releases `ST.lock`. But
`Bridge.close()` never closes the child's stdin, so a retired bridge keeps an open pipe
with a stale write that its finalizer flushes later (`Exception ignored while finalizing
file` on Python 3.14, reproduced by Codex).

## Proposed outcome

- **O1.** `Bridge.close()` always leaves the retired child's stdin closed, whether the
  child was alive, half-dead (pipes closed, not reaped) or already exited.
- **O2.** `test_desktop_agents.py` passes every time, including when the child closes its
  pipes before it exits.

## Design

`Bridge.close()` (`app/server.py:8018-8038`), inside the existing write lock:

```python
            if not p:
                return
            try:
                with p.stdin:                         # closed in every case: a failed write can't stay buffered
                    if p.poll() is None:
                        p.stdin.write('{"type":"close"}\n')
            except (OSError, ValueError):
                pass
            if p.poll() is not None:
                return
```

`with p.stdin` closes the file on exit; its close flushes the line, and if the pipe is
broken that flush raises once more but still marks the file closed. The existing handler
catches it. A child that has already exited now also gets its stdin closed (today it
returns early and leaves it open). The `p.wait(2)` / `SIGTERM` part after the lock is
unchanged.

Rejected:
- Closing stdin only after a failed write (Fable's sketch): fixes the test, but still
  leaves stdin open when the child has already exited.
- Making the test's cleanup tolerant (`contextlib.suppress`): hides a real leftover in
  the server.

Risk: a caller that writes to `BRIDGE.proc.stdin` after `close()`. None does: `close()`
sets `self.proc = None` first, and `send()` checks `obj.proc is not self.proc`.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 the retired child's stdin is closed in every case | `tests/test_desktop_agents.py` asserts `p.stdin.closed` after the EOF and fatal requests | pre-merge |
| O2 the file passes with the forced timing | `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_desktop_agents.py` red before step 2, then green; 40 runs in a row green | pre-merge |

## Steps

1. `tests/test_desktop_agents.py`: in `FAKE_BRIDGE`, the `["omarchy"]` branch closes its
   pipes, waits, then exits (`os.close(0); os.close(1); time.sleep(0.5); os._exit(0)`;
   `import os` at the top of the fake), so `close()` always meets a child that is
   unreachable but not yet reaped. In `test_eof_and_fatal_release_lock_and_clear_state`,
   keep the `p` that `self.start()` returns and assert `p.stdin.closed` after each
   request.
   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_desktop_agents.py`
   failing (the frameless BrokenPipe, and `p.stdin.closed` false) before step 2.
   Deps: none
   Traps: the fake runs as a separate script; keep `flush=True` prints; `os._exit` so no
   exit-time flush hits the closed fd 1.
   Skills: none
2. `app/server.py:8018-8038` (`Bridge.close()`): the change in Design.
   → verify by the same command passing, then 40 runs in a row passing.
   Deps: 1
   Traps: keep the write inside `self.lock` (a prompt is written whole or never); run
   `graphify update .` after the change.
   Skills: none

## Post-merge

None: the change ships with the next bump of Nixi.

## Tests

- `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_desktop_agents.py` → passes,
  and 40 runs in a row pass.
- The full suite (`run_tests.py` excluding the three slow character files) → all files pass.

## Rollback

Revert the PR.

## Deviations

- Step 2 (codex-plan r1 F1): `Bridge.close()` closes stdin with an explicit
  `try`/`finally: p.stdin.close()` instead of `with p.stdin:`. The consent tests' `FakeIn`
  double (`tests/test_consent.py:585`) has `close()` but no context-manager methods, so
  `with` raised `TypeError` there (the suite failed `test_consent.py`). Behaviour is the
  same: the close line goes only to a live child, and stdin is closed in every case.
- Step 1 (codex-plan r1 F3): the fake's EOF branch closes its pipes and then sleeps until
  `Bridge.close()` sends SIGTERM, instead of exiting after 0.5 s, so `close()` always meets
  a live child with a broken pipe (deterministic, not likely).
- Step 1 (codex-plan r1 F2, and agy's second case): a new test,
  `test_close_after_the_child_exited_closes_stdin`, covers a child that has already exited
  after a failed `send()` left a line buffered.

## Evidence

- 1 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_desktop_agents.py` on b304006 (old Bridge.close) with the new tests, 3 runs → each: ERROR test_eof_and_fatal… (frameless BrokenPipe) and test_close_after_the_child_exited…; FAIL p.stdin.closed for ['omarchy'], ['omarchy','ai-mirror'] and the exited child
- 1: before the fix, the natural failure rate on main: 3 of 40 runs of `test_desktop_agents.py`
- 2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_desktop_agents.py test_consent.py` → 2/2 files passed
- 2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py --exclude test_accessories_fit.py --exclude test_new_character_fit.py` → 136/137 files passed; test_settings_fit.py failed once (connector toggling, a page test this branch does not touch) and then passed 4 of 4 runs alone
- 2: the same full-suite command after the codex-diff r1 fixes → 137/137 files passed
- O2: 40 runs of `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_desktop_agents.py` → 0 of 40 failed
- O1: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_desktop_agents.py` → ok, run=12 (asserts p.stdin.closed for a half-dead, a fatal and an exited child)

## Review triage

- codex-plan r1: 3 findings
- codex-plan r1 F1 [blocker] `with p.stdin` breaks the consent tests' FakeIn double => fixed (app/server.py)
- codex-plan r1 F2 [blocker] no check for an already-exited child => fixed (tests/test_desktop_agents.py)
- codex-plan r1 F3 the 0.5 s sleep makes the broken pipe likely, not deterministic => fixed (tests/test_desktop_agents.py)
- codex-diff r1: 3 findings
- codex-diff r1 F1 [blocker] no clean full-suite pass recorded (136/137, then isolated reruns) => fixed (plan/2026-12-21-227-bridge-close-stdin.md)
- codex-diff r1 F2 the EOF case could pass through the 10 s watchdog; the fatal case did not prove its branch ran => fixed (tests/test_desktop_agents.py)
- codex-diff r1 F3 the exited-child test relied on send() to make the failed write => fixed (tests/test_desktop_agents.py)
