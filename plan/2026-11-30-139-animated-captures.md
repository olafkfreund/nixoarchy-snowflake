---
status: draft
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
   `loop(name, h, ms)`: `mkdirSync(tmp/frames-<name>)`, screenshot (same clip as `shot`) in a loop until `ms` has
   passed, then `execFileSync("ffmpeg", ["-v","error","-y","-framerate", String(n/secs), "-i", dir+"/%03d.png",
   "-vf", "scale=240:-1:flags=lanczos,split[a][b];[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=bayer",
   "-loop","0", out+"/"+name+".gif"])`, then `rmSync(dir, {recursive:true})`.
   - Idle: after the character stills, `setCharacter('snowflake')`, wait 1.5 s, set
     `nextBlink=performance.now()+1e9; blinkAt=performance.now()+1000` (one blink about 1 s in, no others), then
     `loop("idle", 320, 3000)`.
   - Ringing: right after `shot("handset", 320)`, `loop("ringing", 320, 2200)`.
   → verify: `nix develop .#ci -c python3 docs/media/capture.py` prints "wrote" for 8 PNGs and 2 GIFs;
   `ls -l docs/media/*.gif` both under 500 KB; extract frames with ffmpeg into the scratchpad and view the first,
   the blink frame and a mid shake frame; `git diff --stat docs/media/*.png` shows the stills only re-rendered
   (view each changed still against `git show HEAD:<path>`).
   Traps: never a GPU browser or the live desktop; frames stay in the throwaway home (removed in `finally`); no
   network update request (`update_check: false` is already set).
2. **README** `README.md` **See him**: add a centred `<img src="docs/media/idle.gif" width="240" alt="…">` row with a
   one-line caption before the characters row; in the handset row replace `handset.png` with `ringing.gif`
   (width 300, alt text says it rings).
   → verify: `test -f` both GIFs; the README still names each image that exists.
   Traps: the gallery stays short.

## Tests

- The capture run and views above. No app code changes, so the unit tests and the plugin sandbox run are not
  required (README "Working on it").

## Rollback

Revert the PR.
