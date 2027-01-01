---
status: approved
issue: 301
tiers:
  1: "standard — card shells and builders in the page, with page tests in both themes"
  2: "light — the baseline, checked by check.py"
reviewers:
  - codex (plan)     # agent-team default plan reviewer
  - codex (diff)     # the manager (Claude) implements, so another provider reads the diff
files:
  - plan/2027-01-01-301-message-cards.md
  - app/static/index.html
  - app/static/style/gallery.mjs
  - app/static/style/surfaces.md
  - app/static/style/baseline.json
  - tests/**                        # old class names; the notification reply in phone_fit.mjs; button bounds in style_fit.mjs
  - graphify-out/**
dependencies: []
---

# Plan: WhatsApp and phone cards in the shared look (#301, second follow-up)

## Why

Nineteen cards still have a look of their own: a wooden desk for the phone and a copy of WhatsApp's app. Beside the new windows they look like another program.

## Proposed outcome

- **O1.** All nineteen cards (twelve for the phone, seven for WhatsApp) have the frame, plate, room and sill of `app/static/style/`, in both desktop themes.
- **O2.** A chat still reads as a chat: bubbles left and right, sender, time, sent marks, unread count, round initials.
- **O3.** Long names, long messages and long file names are never cut without "…" and never push a button out of the card.
- **O4.** Every send, call, download and play still needs the same real click, and sends the same request.

## Design

- **Shell.** `stageBuild()` gives `phone_*` and `wa_*` the look `nw`. The `desk` and `wa` looks and their rules go.
- **Shapes.** All nineteen are the plain card `nw`, also the call questions and the phone's screen (it is text, not a picture). `surfaces.md` says "Question" and "Scene" there today; that is corrected.
- **Accent.** WhatsApp cards set `--nw-acc` to WhatsApp's green through `nwAcc()`; the phone keeps the theme's accent. That is the only difference in colour between the two.
- **Rows.** `it` rows also get `nw-r`. The name is the strong line, the rest is dim. In a list of phones, chats or messages every row's button is a plain `nw-b`.
- **Buttons.** All become `nw-b` through `stgSb()`. The one that does the thing (Send, Call, Open, Use as reply) is `nw-b p`; a card has at most one bright button.
- **Bubbles.** The other person's on `--nw-btn`, one's own on a mix of the accent and the room. Text is `--nw-ink`, times `--nw-dim`. Both pairs are checked for contrast by the page test.
- **Initials.** The eight colours stay, because they tell people apart; the letters become dark, so they can be read on all eight.
- **QR code.** Stays black on white with its white edge: a phone has to read it.
- **Unchanged:** every handler, `isTrusted` and pointer check, `CLICKKEY`, token, text limit, focus and the order of messages.

Rejected: keeping WhatsApp's own colours (two looks in one place, and the request was one look for everything); new classes in `nixi.css` for bubbles (only one card uses them, so they stay in the page).

Risk: a test or a plugin that looks for `desk` or `wa`. Searched in step 1; plugins can't set a look.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 All nineteen in the shared look | `test_style_fit.py` with the nineteen as "Fits", both themes | pre-merge |
| O2 A chat reads as a chat | `test_stages_fit.py` chat checks; pictures of a direct chat, a group chat and a QR code looked at; the sender's name has enough contrast | pre-merge |
| O3 Long text stays inside | `__long` cards in `test_style_fit.py`, with an unbroken file name beside Play and Download; every button lies inside the card | pre-merge |
| O4 Same clicks, same requests | `test_phone_fit.py` (new: the reply to a phone's notification, with a made-up click, Enter and a real click), `test_phone_screen_fit.py`, `test_stages_fit.py`, `test_click_lock.py` | pre-merge |

## Steps

1. `app/static/index.html:315-346` (WhatsApp rules), `:313-314` (desk), `:4078` (look), `:4133-4230` (phone builders), `:4231-4420` (WhatsApp builders), `app/static/style/gallery.mjs`:
   and the verdicts in `app/static/style/surfaces.md`. First the `__long`, group and QR cards, the button check and the nineteen verdicts "Fits", seen failing on the old page; then the look → verify by
   `python3 -B .github/ci/run_tests.py test_style_fit.py test_phone_fit.py test_phone_screen_fit.py` and `test_stages_fit.py` alone
   Deps: none
   Traps: read `app/static/style/README.md` first; names from `nixi.css` only. `.sb` inside `.nw` must still be found by the click tests. Chromium headless with `--disable-gpu`.
   Skills: none
2. `app/static/style/baseline.json` (`check.py --update`) → verify by `python3 app/static/style/check.py` and `test_style.py`
   Deps: 1
   Traps: the baseline may only shrink.
   Skills: none

## Post-merge

1. After the deploy: open a WhatsApp chat and a phone card on the real desktop, with the owner.

## Tests

The files above, then the full suite. The pictures of all nineteen cards, dark and light, looked at by a person.

## Rollback

Revert the commit; only the page changes.

## Deviations

- Step 1: the phone's own message thread is drawn as bubbles too, so both chats look the same.
- Step 1: three faults found on the way are fixed here: a card opened scrolled down after a long chat, `style_fit.mjs` measured the part of a shortened text that isn't drawn, and
  the rules of the old look, which nothing uses any more, are gone (also for the line under the title).

## Evidence

- 1: `python3 -B .github/ci/run_tests.py test_stages_fit.py test_phone_fit.py test_phone_screen_fit.py` → 3/3 files passed
- 1: `node tests/style_fit.mjs` with all 39 cards, dark and light → all ok; on the old page `phone_pick is the shared window` and 11 more failed in a sample of six
- 2: `python3 app/static/style/check.py` → the style holds; 426 old raw values left
- O1: `node tests/style_fit.mjs` → all ok in both themes
- O2: `gallery.py`, all nineteen cards, the group chat and the code → looked at, dark and light
- Full suite without the plugin sandbox and the long artwork files → all passed; CI runs those
- O3: `node tests/style_fit.mjs`, "keeps its buttons inside" → ok for every card
- O4: `python3 -B .github/ci/run_tests.py test_phone_fit.py test_click_lock.py test_stages_fit.py` → passed, with the new reply to a phone notification

## Review triage

- codex-plan r1: 6 findings
- codex-plan r1 F1 the reply to a phone notification has no browser test => fixed (Done when, O4)
- codex-plan r1 F2 the red run would look at no card => fixed (step 1 owns the verdicts)
- codex-plan r1 F3 nineteen kinds, and the shapes of three differ => fixed (O1, Shapes)
- codex-plan r1 F4 no group chat and no QR code in the pictures => fixed (Done when, O2)
- codex-plan r1 F5 no check that buttons stay inside => fixed (Done when, O3)
- codex-plan r1 F6 wrong line for the desk rules => fixed (step 1)
- codex-diff r1: 2 findings
- codex-diff r1 F1 no attachment with a long name and both buttons => fixed (`wa_thread__long`, ok in both themes)
- codex-diff r1 F2 full suite and all nineteen pictures aren't recorded => fixed (Evidence); looking at them showed the sample chats upside down, oldest first, which is fixed too
