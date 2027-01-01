---
status: draft
issue: 281
author: olafkfreund
coders:
  1: codex    # independent: tests only, in its own worktree
tiers:
  1: "standard — a new test on the existing fake mic"
reviewers:
  - codex (plan)     # agent-team default plan reviewer
  - claude (diff)    # Codex implements, so another provider reads the diff
files:
  - plan/2027-01-01-281-wake-conversations.md
  - tests/test_wake_talk.py      # new
  - tests/turn_clips.py          # only if the fake mic needs a small addition
  - graphify-out/**
dependencies: []
---

# Plan: whole conversations from the wake word to the request (#281)

## Why

No test runs from "Hey Nixi" to the request. #283 and #284 change the timing of exactly that part, so it needs a test first.

## Proposed outcome

- **O1.** A table of clips and their words runs through the real `Wake.session()` with the fake mic, and each row names the events it expects.
- **O2.** His name only mentioned in a sentence doesn't wake him.
- **O3.** A real call gives exactly one complete request: in one breath, and as a follow-up without his name.
- **O4.** His own voice in the mic interrupts nothing and starts nothing.
- **O5.** Two requests with a pause between them give two requests, in order; the words during a slow transcription are measured and written down as today's gap (#284).

## Design

`tests/test_wake_talk.py` drives `server.Wake.session()` with `turn_clips.FakeMic` and a fake clock, as `tests/test_stop_words.py:235` does. The
words come from a stub for `transcribe_pcm` that recognises each clip by its samples, so no speech model is needed. Everything else is real:
cutting the speech out, `check()`, the follow-up window, `voice_word`. The table has English, Norwegian and Polish rows. Events are caught at `BUS.pub`.

A row is: name, clips with their words and pauses, the state (talking, follow-up window open, wake word off), the expected `wake`, `barge`,
`resume` events with their text.

Words lost during a slow transcription: the row lets the stub take 2 seconds of the fake clock while the mic goes on. Today the second request is
lost or cut; the test states what happens now, with a note that #284 turns it round.

Rejected: recorded voices (private, and a model is slow in CI) and a second copy of the wake loop in the test.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 A table runs through the real loop | `test_wake_talk.py` | pre-merge |
| O2 A mention doesn't wake him | its rows; red when `WAKE_RE.match` is changed to `search` | pre-merge |
| O3 One complete request per call | its rows; red when the request is published twice or cut | pre-merge |
| O4 His own voice does nothing | its rows; red when the "he is talking" test is removed | pre-merge |
| O5 Two requests in order, and today's gap | its rows | pre-merge |

## Steps

1. `tests/test_wake_talk.py` (and `tests/turn_clips.py` if needed): the design above. Prove each group by breaking the server in a scratch copy:
   the three changes in the table must each turn the test red → verify by
   `python3 -B .github/ci/run_tests.py test_wake_talk.py test_stop_words.py test_turn_replay.py`
   Deps: none
   Traps: tests never import the server under the real HOME, never open a real mic, never use the live ai-mirror. Under 20 seconds in all.
   Skills: none

## Post-merge

1. Close #281; #284 and #283 build on it.

## Tests

The three files above, and the full suite.

## Rollback

Revert the commit: tests only.

## Deviations

None yet.

## Evidence

## Review triage
