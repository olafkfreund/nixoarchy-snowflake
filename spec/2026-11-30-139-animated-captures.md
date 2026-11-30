---
status: approved
issue: 139
intent: intent/2026-11-30-139-animated-captures.md
---

# Spec: animated README captures

## Design

- `docs/media/capture.mjs` gains a `loop(name, h, ms)` helper. It takes `Page.captureScreenshot` PNG frames (the same
  clip as `shot`) as fast as the headless page gives them for `ms`, into a frames folder inside the throwaway home,
  and records the real elapsed time. Then it runs `ffmpeg` once: frame rate = frames / elapsed seconds (headless
  software rendering is uneven, so a fixed rate would play too fast or too slow), scaled to 240 px wide, with
  `palettegen` / `paletteuse` for a small GIF, written to `docs/media/<name>.gif`. The frames folder is removed.
- Two loops:
  - `idle.gif`: the snowflake character, 3 s, with one blink set to land at about 1 s (`blinkAt`), his normal float.
  - `ringing.gif`: the existing "host ringing" handset (Ada Lovelace), 2.2 s (two 1.1 s shakes,
    `#handset.ring .hb`), taken after the same asserts as `handset.png`.
- `docs/media/capture.py` passes its throwaway home to `capture.mjs` as a fourth argument for the frames, and needs
  `ffmpeg` on PATH (the `.#ci` shell has it, `flake.nix:72`).
- `README.md` **See him**: the characters row stays; `idle.gif` comes first, and `ringing.gif` replaces `handset.png`
  in the handset row (the still stays in the repo and is still made).

## Alternatives rejected

- WebM/MP4: GitHub does not play a repo-relative video inline in a README.
- `Page.startScreencast`: JPEG frames with their own pacing; screenshots in a loop are simpler and reuse `shot`.
- A montage of all six characters: longer and larger; the stills row shows them.

## Risks

- GIF size: 240 px wide and a palette keep each loop small; the plan checks sizes and lowers fps or width if a loop
  is over 500 KB.
- Uneven frame pacing in headless software rendering: the measured rate keeps the speed right; some jitter is fine.
- `prefers-reduced-motion` stops the handset animation (`app/static/index.html:487`); headless Chromium does not set it.

## Verification

`nix develop .#ci -c python3 docs/media/capture.py` writes the 8 PNGs and 2 GIFs; each GIF is viewed (frames
extracted), shows motion and is under 500 KB; the stills look unchanged.
