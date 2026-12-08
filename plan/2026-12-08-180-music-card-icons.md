---
status: approved
issue: 180
spec: spec/2026-12-08-180-music-card-icons.md
tiers:
  1: "light — markup, CSS and a two-line swap in one file, checked by the existing react_fit music cases"
  2: "light — test lookups and one new layout check in one file, with its own run"
reviewers:
  - codex (diff)  # a provider other than the implementer (Claude, the manager); no plan review: every step is light with a check
files:
  - plan/2026-12-08-180-music-card-icons.md
  - app/static/index.html
  - tests/react_fit.mjs
dependencies: []
---

# Plan: Icon buttons on the music card

The manager does both steps; there are no hand-offs.

## Approved decisions

- **Icons only:** the five music-card buttons show icons, with no words.
- **Names kept:** each button keeps its words as `aria-label` and `title`: Pause/Play, Next, Quieter, Louder and
  Lyrics.
- **The icons:** inline 16×16 SVGs, `aria-hidden="true"` and `focusable="false"`, drawn in `currentColor`. Lyrics is
  three text lines.
- **Play/Pause:** swaps the icon, `aria-label` and `title`. `data-p` swaps as today.
- **The row:** it doesn't wrap. The buttons share it, `flex:1 1 0`, 30 px tall, the icon centred, no padding. The
  colours, border, radius and focus ring stay.
- **Size:** about 36.8 × 30 px each, against today's smallest of about 46 × 24 px. The area is about the same, and
  above the WCAG 2.2 minimum of 24 × 24 px.

## Steps

1. **The page:** `app/static/index.html`.
   - **The icons:** before `const mus=sel=>` (`:2339`), add one table:

     ```js
     const MUS_IC={pause:'<path d="M4 3h3v10H4zM9 3h3v10H9z"/>', play:'<path d="M5 3l8 5-8 5z"/>',
       next:'<path d="M3 3l7 5-7 5zM11 3h2v10h-2z"/>',
       quieter:'<path d="M2 6h3l4-3v10l-4-3H2z"/><path d="M11 5.5a3.5 3.5 0 0 1 0 5" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>',
       louder:'<path d="M2 6h3l4-3v10l-4-3H2z"/><path d="M11 5.5a3.5 3.5 0 0 1 0 5M12.8 3.5a6 6 0 0 1 0 9" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>',
       lyrics:'<path d="M2 3h12v2H2zM2 7h10v2H2zM2 11h7v2H2z"/>'};
     ```

     Plus a one-line helper: `musIcon(btn, key, label)` sets the button's `innerHTML` to
     `<svg viewBox="0 0 16 16" width="16" height="16" fill="currentColor" aria-hidden="true" focusable="false">` with
     `MUS_IC[key]` inside, and sets `aria-label` and `title` to `label`.
   - **The markup** (`:1044`): the five buttons keep their classes and `data-p`. Their text goes, and each gets its
     `aria-label` and `title` (Pause, Next, Quieter, Louder, Lyrics).
   - **Filling the icons:** where the card is wired up (`:2480-2484`, next to the `.mly` listener), call `musIcon` for
     each of the five once:
     - `.mp`: `pause`;
     - `.mn`: `next`;
     - `[data-p=quieter]`: `quieter`;
     - `[data-p=louder]`: `louder`;
     - `.mly`: `lyrics`.
   - **The swap** (`musButtons`, `:2372`): replace `pause.textContent=paused?'Play':'Pause';` with
     `musIcon(pause,paused?'play':'pause',paused?'Play':'Pause');`. The `data-p` swap stays.
   - **The CSS:** `#musCard .mbs` at `:587` gets `flex-wrap:nowrap`. Add
     `#musCard .mbs button{flex:1 1 0;height:30px;padding:0;display:grid;place-items:center}`.

   Verify by `nix develop .#ci -c python3 -B -m unittest test_react_fit` (from `tests/`) after step 2. On its own,
   step 1 breaks the text lookups, which step 2 fixes.
   Deps: none
   Traps:
   - The card is torn down and rebuilt nowhere else; check with `grep -n "mbs" app/static/index.html` that nothing
     else writes the buttons' text.
   - Headless `--disable-gpu` only, for any look.

2. **The tests:** `tests/react_fit.mjs`.
   - **Finding buttons by name:** at `:298` and `:304`, `b.textContent==='${label}'` becomes
     `b.getAttribute('aria-label')==='${label}'`.
   - **Reading Play/Pause:** at `:309`, `:310` and `:313`, `$('#musCard .mp').textContent` becomes
     `$('#musCard .mp').getAttribute('aria-label')`.
   - **A new check,** after the card first opens (next to `:296`):
     - every `.mbs button` has the same `getBoundingClientRect().top`;
     - each is at least 24 px wide and tall;
     - each has a non-empty `aria-label` equal to its `title`, and an `svg` child;
     - the card's height is under 110 px with a short title.

     Name: `card: the five controls are icons on one row, each named and at least 24px`.

   Verify by `nix develop .#ci -c python3 -B -m unittest test_react_fit` (from `tests/`) → OK.
   Deps: 1
   Traps: the #176 rule: the test servers use `nixi_env`; don't change that.

## Post-merge

1. Ships with the next version: a version PR, then a release, then a nixos_config bump, then deploy p620 and razer,
   then restart Nixi.
2. Close #180 with the PR.

## Tests

- `test_react_fit` → OK.
- The fast suite, `nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py --exclude test_accessories_fit.py --exclude test_new_character_fit.py`
  → all pass. That's CI's `test` job.
- A headless `--disable-gpu` screenshot of the card in four states: Pause, Play, no track (disabled) and keyboard
  focus. Each shows one row in the theme's colours.

## Rollback

Revert the commits. The text buttons return.

## Deviations

- Step 2: a third Play/Pause text read, at `tests/react_fit.mjs:422` (`b.textContent` through a local variable), wasn't in the plan's list; it failed the first run ("resets the button to Pause → ["","pause",false]") and now reads `aria-label` like the others.

## Evidence

- 1: cf7210b (app/static/index.html)
- 2: 7f41a9a (tests/react_fit.mjs)
- 2: `nix develop .#ci -c python3 -B -m unittest test_react_fit` (from tests/) → Ran 1 test, OK, including "card: the five controls are icons on one row, each named and at least 24px"
- 2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py --exclude test_accessories_fit.py --exclude test_new_character_fit.py` → 110/110 files passed
- 1: headless --disable-gpu screenshots of the card at Playing, Paused, no track and keyboard focus → one row of five icons in the theme's text colour, Play in place of Pause when paused, Pause/Next/Lyrics faded with no track, the focus ring on Next; card 224 × 104 px

## Review triage

- codex-diff r1: 0 findings
