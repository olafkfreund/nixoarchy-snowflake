---
status: approved
issue: 301
spec: spec/2027-01-01-301-question-cards.md
tiers:
  1: "heavy — security: the cards on which the owner allows things"
reviewers:
  - codex (plan)     # agent-team default plan reviewer
  - codex (diff)     # Claude implements, so another provider reads the diff
files:
  - intent/2027-01-01-301-question-cards.md
  - spec/2027-01-01-301-question-cards.md
  - plan/2027-01-01-301-question-cards.md
  - app/static/index.html
  - app/static/style/**
  - tests/test_style.py
  - tests/style_fit.mjs
  - tests/question_cards_fit.mjs
  - tests/test_question_cards_fit.py
  - tests/test_consent_fit.py     # the buttons by their new class
  - tests/stages_fit.mjs     # two checks that failed by chance in CI
  - .github/workflows/ci.yml  # the time limit
  - tests/test_ui_tokens.py       # knows the oval radius
dependencies: []
---

# Plan: the cards that ask you something, in the shared look

Decisions carried over from the spec:

- `#appr` and `#consentCard` get `nw ask`, `#pwbox` gets `nw danger`, `#plugCons` gets `nw ask` without a plate. Plate, room and sill from `nixi.css`; no new shape.
- The plate says "Nixi asks", on the password card "sudo password". Who asks stays in the room, in full.
- The command is `nw-code` with its own scrolling; the room doesn't scroll.
- Buttons are `nw-b`; yes, Allow, Show me and Done have the accent. Order and place stay, and none gets smaller.
- Ids, `data-` names, texts, the waking up of the buttons and the focus stay. The only script change is `plugConsent()`, which puts its parts into a room and a sill.
- Rejected: new colours only, the agent's name on the plate, green for yes.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 All five cards are Nixi's window | `test_style.py`, the gallery, pictures before and after | pre-merge |
| O2 All of their text can be read | `test_style_fit.py` on `appr`, `appr__long`, `appr__grant`, `appr__signin`, `appr__visit_nb`, `appr__visit_pl`, `consentCard`, `consentCard__long`, `pwbox`, `plugCons`, both themes; `test_question_cards_fit.py`: every expected text is there and visible | pre-merge |
| O3 They behave as before | the cards' own tests without a changed expectation; `test_question_cards_fit.py`, green on the old and on the new cards: what each button sends, and that no control got smaller; the script's difference is `plugConsent()` only | pre-merge |

## Steps

1. **First the test of today's behaviour**, `tests/question_cards_fit.mjs`, green on the unchanged page, with a real pointer and stand-ins for the server: plugin question A replaced by B, then Allow sends exactly B's id and hash, and Cancel
   sends nothing; the password card has the focus, Enter sends the (made-up) word once, Escape and cancel send none, and the field is empty afterwards. It also holds today's size of every visible control on every card and both parts of the sign-in, and
   a control may never be smaller. A command of many lines overflows its box at the size the page asks for (`cardWant`, `consentWant`), scrolls to its last line, and all buttons are in the window and under the pointer.
   Then `app/static/index.html:639-684`, `:1232-1245`, `:6590`: the markup and the rules; the raw colours leave, `baseline.json` gets smaller. `gallery.mjs`: the cases above, each in a window of the size the page asks for; the two translated ones use the server's own sentences (`app/lang/nb.json`, `pl.json`); the plugin question is measured itself, not
   only Settings around it. `surfaces.md`: the four rows become "Fits". →
   verify by `test_style.py`, `test_style_fit.py`, and the unchanged tests of these cards: `test_agent_approve_fit.py`, `test_approve_e2e_fit.py`, `test_grant_fit.py`, `test_signin_fit.py`, `test_consent_fit.py`, `test_settings_fit.py`, `test_stages_fit.py`,
   `test_visit_command_fit.py`, `test_notify_fit.py`, `test_react_fit.py`, `test_click_lock_fit.py`. Red first: with the rows on "Fits", the old cards fail on their own names, not on a missing card.
   Deps: none
   Traps: read `app/static/style/README.md` and `POLICY.md` first. Headless Chromium with `--disable-gpu` only. `#appr` is as wide as its command (312 to 640 pixels, `fitCard()`), and that width includes the frame. `body.pw` hides the other two cards.
   Skills: none

## Post-merge

1. Look at the cards once in a light desktop theme, with the owner.

## Tests

The files above, then the full suite. CI runs the plugin sandbox tests.

## Rollback

Revert the commit.

## Deviations

- After merging main: the consent tests of #277 look for the buttons by their new class, and the radius test knows the oval.
- `tests/stages_fit.mjs` failed by chance in CI, also on main. The page asks for its state every 30 seconds, and the answer closed the meeting card or brought back the default quick actions in the middle of a check. The test now asks for the state itself at those two places, and answers it.
- The password field is at least 32 pixels high, like the buttons beside it: its height came from the font, and CI has another one.

## Evidence

- 1 red: `node tests/style_fit.mjs … light appr appr__long appr__grant appr__signin consentCard pwbox`, with the old cards → 14 failed, among them "This can reach beyond this computer" at 3.0 to 1
- 1: 43e7d48
- 1: 67f5a81
- O1: `python3 -B app/static/style/check.py` → the style holds; 261 old raw values left, from 302
- O2: `run_tests.py test_style_fit.py test_question_cards_fit.py` → passed, both themes; with the line "who asks" made see-through it fails on that line
- O3: `tests/question_cards_fit.mjs` on the unchanged page → every check of behaviour passed, and its sizes are the ones the test holds now
- O3: `run_tests.py test_agent_approve_fit.py test_approve_e2e_fit.py test_grant_fit.py test_signin_fit.py test_consent_fit.py test_click_lock_fit.py` → passed, without a changed expectation
- O3: `run_tests.py test_visit_command_fit.py test_settings_fit.py test_stages_fit.py test_notify_fit.py test_react_fit.py` → passed

## Review triage

- codex-plan r1: 5 findings
- codex-plan r1 F1 [blocker] the inventory change leaves the cards out of the page test => fixed (25e63e0)
- codex-plan r1 F2 no test presses the plugin and password buttons => fixed (25e63e0)
- codex-plan r1 F3 the gallery opens a long command in a window that is too small => fixed (25e63e0)
- codex-plan r1 F4 three languages and hidden text aren't checked => fixed (25e63e0)
- codex-plan r1 F5 nothing measures that no button gets smaller => fixed (25e63e0)
- codex-diff r1: 5 findings
- codex-diff r1 F1 [blocker] the diff to main holds the small shapes too => rejected: this branch sits on pull request 315, which is merged first; then only the cards are left
- codex-diff r1 F2 Allow is checked only for its first request => fixed (67f5a81)
- codex-diff r1 F3 a see-through warning would pass => fixed (67f5a81)
- codex-diff r1 F4 no evidence in the plan => fixed (plan/2027-01-01-301-question-cards.md)
- codex-diff r1 F5 the cards don't use the shared motion => fixed (67f5a81)
