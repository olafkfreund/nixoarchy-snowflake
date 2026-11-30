---
status: draft
issue: 136
spec: spec/2026-11-30-136-one-breath-names.md
coders:
  1: claude   # manager: a few lines in Wake.check, read in-session
  2: claude   # manager: the test mocks transcribe_pcm like the existing wake tests
reviewers:
  - codex     # plan review (agent-team default)
  - codex     # diff review: a provider other than the implementer (Claude)
---

# Plan: name hints for a one-breath wake request

Decisions from the approved spec:

- The first (wake) pass in `Wake.check` is unchanged; the wake decision is made on it.
- Only on the plain wake path (not while he is speaking, not barge-in), when the first pass was the wake-only one
  (`not follow`) and the request part is not empty: transcribe the same clip again with `transcribe_pcm(pcm)` (normal
  beam, `stt_names()` prompt) and take the request from it with `WAKE_RE`.
- Fall back to the first pass's request when the second pass raises, loses the wake word, or has an empty request.

## Steps

1. `app/server.py` `Wake.check`, the `if m:` wake branch (`:5161-5163`): after
   `rest = m.group(2).strip(" .,!?")`, add the second pass when `rest and not follow`:
   `again = WAKE_RE.match(transcribe_pcm(pcm) or "")` inside `try/except Exception` (log like the first pass at
   `:5133`, then keep `rest`), and `rest = again.group(2).strip(" .,!?") or rest` when `again` matched. One-line
   comment with the why (#136).
   → verify: step 2's tests.
   Traps: the barge branch (`:5155-5159`) and the follow branch stay untouched; no change to `run_whisper`.

2. `tests/test_heard_counts.py:111`: the `side_effect` list gains one entry for the second pass of the first (wake)
   call: `["hey nixi hello", "hey nixi hello", "hey nixi hello", "hello there"]`. New test in the same class (it
   already sets up the server under a temp HOME with `nixi_env`): with `transcribe_pcm` mocked,
   - "hey nixi ask nixarchy microvm" then "hey nixi ask nixarchy-microvm" → two calls, the second with no `hint`
     keyword and no `beam`, and the published wake text is "ask nixarchy-microvm";
   - second pass "ask nixarchy-microvm" (wake word lost) → the first pass's text;
   - second pass raises → the first pass's text, still published;
   - "hey nixi" alone → one call;
   - an open follow-up window with "hey nixi what time is it" → one call (test_follow_hold already covers the text).
   → verify: from `tests/`, `nix develop .. -c python3 -m unittest test_heard_counts test_follow_hold test_lang_words`
   passes.
   Traps: tests import server only under a temp HOME and `nixi_env.run_dir()` (#176).

## Tests

The unittest command in step 2. Nothing under `plugins/` or the plugin API changes, so no plugin sandbox run (README
"Working on it").

## Rollback

Revert the PR.
