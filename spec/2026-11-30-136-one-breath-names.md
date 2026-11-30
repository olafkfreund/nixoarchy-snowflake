---
status: approved
issue: 136
intent: intent/2026-11-30-136-one-breath-names.md
---

# Spec: name hints for a one-breath wake request

## Design

In `Wake.check` (`app/server.py:5120-5170`), the first pass stays as it is: beam 1 with the wake-only hint, unless a
follow-up window is open. Only on the plain wake path (`if m:` at `:5161`, not while he is speaking) and only when
that pass was the wake-only one (`not follow`) and the request part is not empty, the same clip is transcribed again
with `transcribe_pcm(pcm)`: the normal beam and `stt_names()` prompt (`run_whisper`, `:4315-4317`). The request is
taken from the second text with `WAKE_RE`. If the second pass raises, or no longer matches `WAKE_RE` with a non-empty
request, the first pass's request is used.

The wake decision is made on the first pass only, so the wake check and the false-wake rate do not change. "Hey
Nixi" alone (empty request) costs nothing extra.

Both feature reviews (Claude and agy, 2026-11-30) proposed this shape.

## Alternatives rejected

- **Names in the wake hint:** changes the wake check (the #95 intent rules it out).
- **Second pass on barge-in too** (`:5157-5158`): he must stop talking at once; an extra Whisper pass before `hush()`
  delays it. Barge-in requests keep the first-pass text.
- **Transcribe only the audio after the wake word:** needs word timestamps; more code for the same result.

## Risks

- One extra Whisper pass for one-breath requests: fast on the GPU, noticeable on a CPU-only host.
- With names in the prompt, Whisper may hear a name in a mumble (the #95 spec's known risk).

## Verification

A unit test: a one-breath wake with a request calls `transcribe_pcm` twice, the second with no hint, and publishes the
second pass's request; a second pass without the wake word, or one that raises, falls back to the first; "Hey Nixi"
alone and the follow-up path transcribe once. The existing wake tests (`tests/test_heard_counts.py`,
`tests/test_follow_hold.py`, `tests/test_lang_words.py`) still pass.
