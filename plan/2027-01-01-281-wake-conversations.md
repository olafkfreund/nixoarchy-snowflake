---
status: approved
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

- **O1.** A table of clips and their words runs through the real `Wake.session()` and `Wake.check()` with the fake mic, and each row names the events it expects.
- **O2.** His name only mentioned in a sentence doesn't wake him.
- **O3.** A real call gives exactly one `wake` event with all the words, the right `path` and `follow`: in one breath, and as a follow-up without his name.
- **O4.** An echo of his own ordinary answer starts nothing and interrupts nothing; the same words said when he is silent, in the follow-up window, do.
- **O5.** The same timed recording with two requests is played with a fast and with a slow transcription, and the test states which words survive today.

## Design

`tests/test_wake_talk.py` drives `server.Wake.session()` with `turn_clips.FakeMic` and a fake clock, as `tests/test_stop_words.py:235` does, with its
isolation (`:38`, `:50`). Replaced: `transcribe_pcm`, `speech_seconds`, `last_speech_end` and `media_playing`, so no speech model is needed. Each word of a clip has
its own tone; the fake transcription returns only the words whose samples it got, so a cut request can't get its full text. Real: cutting the speech out,
`check()`, the follow-up window, `voice_word`, `WAKE_RE`. Every row that expects nothing also states that the transcription was reached (or, for noise, that it wasn't).

The border is the server's `wake` event. What the page does with it is covered by `tests/test_heard_fit.py` and its neighbours.

**The timed mic (O5).** The recorder writes in real time into a pipe of 64 KB, 2 seconds of sound. The fake does the same: sound arrives by the clock, up to
the pipe's size is kept, and more than that is lost. The result of a 0.5, 2 and 4 second transcription is written down as it is, with a note that #284 changes it.

Not covered, on purpose: an echo of "stop" or "Hey Nixi" in his own voice. Today those interrupt him.

Rejected: recorded voices (private, and a model is slow in CI), and a copy of the wake loop in the test.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 A table runs through the real loop | `test_wake_talk.py` | pre-merge |
| O2 A mention doesn't wake him | its rows; red when `WAKE_RE` loses its `^` and is used with `search` | pre-merge |
| O3 One complete request per call | its rows; red when it is published twice, and when the last half second is cut off | pre-merge |
| O4 An echo of his answer does nothing | its rows, with the same words said in silence as the opposite case; red when `in_window()` no longer asks whether he speaks | pre-merge |
| O5 Which words survive a slow transcription | its rows with 0.5, 2 and 4 seconds | pre-merge |

## Steps

1. `tests/test_wake_talk.py` (and `tests/turn_clips.py` if needed): the design above. Prove each group by breaking the server in a scratch copy:
   the changes in the table must each turn the test red → verify by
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

- The table names "the last half second cut off" for O3. That change stays green: a sentence ends in at least 0.7 seconds of silence, so half a second removes only silence and no word. A full second goes red. An earlier
  evidence line said that the half second was red; that was the implementer's report, not rerun, and wrong.
- O5 measures a pipe that holds two seconds and drops the rest. What the real recorder does when nobody reads it was not measured.

## Evidence

- 1: `python3 -B .github/ci/run_tests.py test_wake_talk.py test_stop_words.py test_turn_replay.py` → 3/3 files passed
- O1: `tests/test_wake_talk.py`
- O2: `WAKE_RE` without `^` and with `search` → red at the "mention" row
- O3: `wake` published twice → red at "one breath"; the last full second cut off → red at "mention" and "one breath" (rerun by the manager)
- O4: `in_window()` without the test for speaking → red at "answer echo"
- O5: `test_two_requests_at_different_transcription_speeds` → at 0.5 s both requests are whole; at 2 and 4 s the second loses its last word

## Review triage

- codex-plan r1: 5 findings
- codex-plan r1 F1 [blocker] O5 assumes the result it should measure => fixed (the timed mic)
- codex-plan r1 F2 [blocker] O2's mutation can't turn the test red => fixed (Done when, O2)
- codex-plan r1 F3 [blocker] O4 promises speaker identification => fixed (O4 and "Not covered")
- codex-plan r1 F4 O3 conflates a wake event with a request => fixed (the border is the server's event)
- claude-diff r1: 4 findings
- claude-diff r1 F1 half a second cut off can't turn the test red => fixed (Deviations and Evidence)
- claude-diff r1 F2 O5's loss comes from the fake pipe => fixed (Deviations, and the comment in the test)
- claude-diff r1 F3 O4's mutation is seen through the feedback events only => rejected: that is the plan's mutation and it is red; check() has its own second test for speaking
- claude-diff r1 F4 the full suite isn't recorded => fixed (CI on the pull request runs it)
- codex-plan r1 F5 the harness needs more than a transcription stub => fixed (Design)
