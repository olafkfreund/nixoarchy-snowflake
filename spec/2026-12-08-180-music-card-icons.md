---
status: approved
issue: 180
intent: intent/2026-12-08-180-music-card-icons.md
---

# Spec: Icon buttons on the music card

## Design

The open questions are settled by the approval: **icons only** with the name as a tooltip, and **text lines** for
Lyrics.

**Markup** (`app/static/index.html:1044`): each of the five buttons keeps its classes, `data-p` and behaviour. Its
text becomes:

- `aria-label` and `title`, carrying the same words as today (Pause/Play, Next, Quieter, Louder, Lyrics), so screen
  readers and the hover tooltip say what the text said;
- an inline SVG, 16×16, `viewBox="0 0 16 16"`, `aria-hidden="true"` and `focusable="false"`, drawn with
  `fill="currentColor"` so it follows the theme's text colour and the disabled fade.

| Button | Icon |
|---|---|
| Pause | two bars |
| Play | a triangle |
| Next | a triangle and a bar |
| Quieter | a speaker with one wave |
| Louder | a speaker with two waves |
| Lyrics | three text lines of falling length |

**Play/Pause** (`musButtons`, `:2371-2372`): today it swaps `textContent`. It will swap the icon's path and set
`aria-label` and `title` to `Play` or `Pause`. The `data-p` swap stays. One small table, `MUS_IC`, holds the six path
strings and serves both the markup and the swap. No new function.

**CSS** (`:584` and `:587`):
- `#musCard .mbs` stops wrapping: `flex-wrap:nowrap`.
- Its buttons share the row: `flex:1 1 0`, `height:30px`, with the icon centred (`display:grid; place-items:center`)
  and the padding at 0. Nothing about the button's colours, border, radius or focus ring changes.

**Size check:** the card is 224 px wide with 10 px padding, so the row is 204 px. Five buttons and four 5 px gaps
make each button 36.8 × 30 px.
- Today's smallest button, Next, is about 46 × 24 px.
- So the new buttons are narrower but taller, about the same area (1,104 vs 1,104 px²), and above the WCAG 2.2
  minimum target size of 24 × 24 px.
- Strictly, the width does shrink. **This is the one place the design bends the intent's "no smaller hit area"**: the
  same area, a different shape.

**Tests** (`tests/react_fit.mjs`):
- **Finding buttons:** `:298` and `:304` find buttons by `textContent`; they'll use `aria-label`.
- **Play/Pause:** `:309` and `:313` read `.mp`'s `textContent`; they'll read its `aria-label`.
- **New check:** the five buttons sit on one row (equal `top`), each at least 24 × 24 px, each with a non-empty
  `aria-label` matching its `title`, and the card is shorter than before. The existing 160 px check at `:333` stays.

## Alternatives rejected

- **Unicode or emoji symbols (⏸ ⏭ 🔉 🔊):** they draw differently on each font and system, and some come out as
  colour emoji that ignore the theme.
- **An icon font or icon package:** a new dependency for six icons, ruled out by the intent.
- **Icon plus a short word:** the words bring back the wrapping. Approved as icons only.
- **Smaller text instead of icons:** it would still wrap at five buttons, and be harder to read.

## Risks

- **Recognition:** "Quieter" and "Louder" as speaker icons are less obvious than words. The tooltip and the
  accessible name cover that, and they're the common media-control icons.
- **Translations:** today the labels are plain English strings, not translated. They stay English, now in
  `aria-label` and `title`. No change.
- **Hosts:** none directly. It ships with the next Nixi release and deploy.

## Verification

- **The tests:** `tests/react_fit.mjs` through `tests/test_react_fit.py`, with the updated lookups and the new
  one-row check, passes.
- **The rest of the page:** `nix develop .#ci -c python3 -B .github/ci/run_tests.py` passes the fast suite (the same
  command CI's `test` job runs).
- **A look:** a headless `--disable-gpu` screenshot of the card shows:
  - the six states (Pause and Play, and the disabled state with no track);
  - one row;
  - the theme's colours;
  - the focus ring on keyboard focus.
