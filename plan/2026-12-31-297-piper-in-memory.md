---
status: approved
issue: 297
tiers:
  1: "light — one entry in the package's Python environment and a build check, one file"
reviewers:
  - codex (diff)   # team default; no plan review: the only step is light and has a check
files:
  - plan/2026-12-31-297-piper-in-memory.md
  - nix/package.nix
dependencies: []   # piper-tts is in the package already, as a command
---

# Plan: keep the Piper voice in memory (#297)

## Why

`piper_inproc()` in `app/server.py` loads a Piper voice once and keeps it. In the Nix package it never works: Piper is only on the
PATH, not in Nixi's Python, so `import piper` fails and each sentence starts the command and loads the voice again. Measured: 1.4
seconds for a sentence of a few words, against 0.07 when the voice stays loaded.

## Proposed outcome

- **O1.** The installed Nixi speaks Piper sentences from memory, and the package does not build when that is not possible.
- **O2.** On razer, a visitor's first word comes sooner than the 4.5 seconds measured on 30 December. The goal of two seconds
  belongs to #291 and is measured there.

## Design

- `nix/package.nix`: add `(p.toPythonModule piper)` to `py`. It is the same `piper` override the PATH already has, so nothing new is
  downloaded. The command stays as the fallback.
- An `installCheckPhase` runs `${py}/bin/python -c` and imports `piper.PiperVoice.synthesize_wav` and `piper.SynthesisConfig`, the
  two names the server uses. CI builds the package, so a later change can't bring the slow path back unseen.
- `app/server.py` does not change.

**Rejected:** a helper process that keeps Piper loaded outside Nixi. More code, and it saves nothing.

**Risks**

- Memory: about 260 MB more for one loaded voice, and more for a guest's second voice.
- Licence: Piper is GPL-3.0 and Nixi is MIT. MIT allows the combination and Nixi's own source stays MIT, but a built package that
  someone passes on with Piper loaded into it falls under the GPL's terms as a whole. Today Piper runs as a separate program.
- A crash inside Piper would now take Nixi down instead of one command.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 The installed Nixi speaks Piper sentences from memory, and the package does not build otherwise | the package build with its check, and `piper_inproc` run in the built Python with a real voice | pre-merge |
| O2 A visitor's first word comes sooner than 4.5 seconds on razer | the same question as on 30 December, after the deploy | post-merge |

## Steps

1. `nix/package.nix`: the module in `py`, and the check → verify by `nix build .#packages.x86_64-linux.default`, which must fail with
   the check but without the module.
   Deps: none
   Traps: tests never import the server under the real home folder; run the speech tests in the CI shell.
   Skills: none

## Post-merge

1. Deploy to p620 and razer, protecting the running session. The log no longer says "piper in-process unavailable". Measure O2.

## Tests

- `nix build` of the package, `nix flake check`, and the full suite in the CI shell. Expected: all pass.
- `piper_inproc` in the built Python under a temporary home folder: returns sound, and the second sentence takes under 0.5 seconds.

## Rollback

Revert the commit and deploy again; the command path is unchanged.

## Deviations

- The design said `app/server.py` does not change. It does, after the diff review: the in-memory path had never run in the package, and
  it kept every voice ever used (110 to 160 MB each) and went on using a voice whose file was replaced. `piper_inproc` now keeps two
  voices, yours and a guest's, and loads again when the voice's files change. `tests/test_tts_engine.py` checks both.
- The build check also turns a word into sounds, which fails when Piper's language data is missing.

## Evidence

None yet.

## Review triage

None yet.
