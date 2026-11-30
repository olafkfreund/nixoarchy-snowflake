---
status: approved
issue: 139
spec: spec/2026-11-30-139-animated-captures.md
coders:
  1: claude   # manager: extends the capture harness written and run in #133
  2: claude   # manager: README lines need the GIFs from step 1 viewed first
reviewers:
  - codex     # plan review (agent-team default)
  - codex     # diff review: a provider other than the implementer (Claude)
---

# Plan: animated README captures

Decisions carried from the approved spec:

- Two GIF loops, `docs/media/idle.gif` (snowflake, 3 s, one blink at about 1 s) and `docs/media/ringing.gif` (the
  "host ringing" handset, 2.2 s), made by the existing capture harness from the headless `--disable-gpu` Chromium in
  the throwaway home. Made-up data only.
- Frames are `Page.captureScreenshot` PNGs in a loop; `ffmpeg` builds each GIF at the measured frame rate, 240 px
  wide, with a palette. Each GIF under 500 KB.
- README **See him**: `idle.gif` first; `ringing.gif` replaces `handset.png` in the handset row. Stills keep their look
  and are still made.

## Steps

1. **Loops.** `docs/media/capture.py`: pass `str(home)` as a fourth argument to `capture.mjs`, and exit with a clear
   message if `ffmpeg` is missing (beside the existing chromium/node check). Update the docstring command to
   `nix develop .#ci -c python3 docs/media/capture.py`.
   `docs/media/capture.mjs`: read the fourth argument `tmp`; add
   `frames(name, h, ms)`: `mkdirSync(tmp/frames-<name>)`, screenshot (same clip as `shot`, but `scale: 0.5`:
   deviation found in the run, full-size frames came at 5–7 fps, half-size at 12–14 fps, and the GIF is 240 px
   wide anyway) in a loop until `ms` has
   passed, writing `000.png`, `001.png`, … consecutively into that folder, and push `{name, dir, n, secs}` onto a
   list. After the last still (`handset.png`), encode each listed loop once:
   `execFileSync("ffmpeg", ["-v","error","-y","-framerate", String(n/secs), "-i", dir+"/%03d.png", "-vf",
   "fps=12,scale=240:-1:flags=lanczos,split[a][b];[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=bayer",
   "-loop","0", out+"/"+name+".gif"])`. `-framerate n/secs` keeps the real duration; `fps=12` then drops frames
   (keeping that duration) so the size has an upper bound. Encoding last means an ffmpeg failure cannot leave the
   stills half refreshed. The frames stay in the throwaway home, which `capture.py` removes in `finally`.
   - Idle: after the character stills, `setCharacter('snowflake')`, wait 1.5 s, set
     `nextBlink=performance.now()+1e9; blinkAt=performance.now()+1000` (one blink about 1 s in, no others), then
     `frames("idle", 320, 3000)`.
   - Ringing: right after `shot("handset", 320)`, `frames("ringing", 320, 2200)`.
   → verify: `nix develop .#ci -c python3 docs/media/capture.py` prints "wrote" for 8 PNGs and 2 GIFs.
   `ls -l docs/media/*.gif`: both under 500 KB; if one is over, lower `fps=` to 8, then the width to 200, and run
   again. Extract the **encoded GIFs'** frames (they are repo files, not throwaway data) with ffmpeg into the
   session scratchpad, and view: an open–closed–open blink sequence around 1 s in `idle.gif`, and in
   `ringing.gif` a frame with the receiver displaced against one at rest (not only the LCD changing).
   `git diff --stat docs/media/*.png`: view each changed still against `git show HEAD:<path>`; same look.
   Traps: never a GPU browser or the live desktop; no network update request (`update_check: false` is already set).
2. **README** `README.md` **See him**: add a centred `<img src="docs/media/idle.gif" width="240" alt="…">` row with a
   one-line caption before the characters row; in the handset row replace `handset.png` with `ringing.gif`
   (width 300, alt text says it rings). `handset.png` stays in the repo and is still made.
   → verify: every `docs/media/*` path the README references exists (`test -f` each).
   Traps: the gallery stays short.

## Tests

- The capture run and views above. No app code changes, so the unit tests and the plugin sandbox run are not
  required (README "Working on it").

## Review

Codex (gpt-6.2-astra) plan review, 2026-11-30: it confirmed the blink timing and the ffmpeg filter graph (ran it on
synthetic frames). Five findings, all confirmed and folded into step 1 and 2: (1) frame names `000.png…` and the
same folder passed to ffmpeg; (2) check the blink in the encoded GIF, not a numbered frame; (3) a size bound
(`fps=12` drops frames, keeping duration) with the fallback carried into the step; (4) check a displaced receiver
frame, not only LCD change; (5) encode after the last still, and the README check is "every referenced image exists".

Codex diff review, 2026-11-30: no actionable defects (checked GIF sizes, durations, README links, script syntax).

## Rollback

Revert the PR.
