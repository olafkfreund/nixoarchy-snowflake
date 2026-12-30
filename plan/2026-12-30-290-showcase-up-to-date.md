---
status: approved
issue: 290
tiers:
  1: "light — repair two lines of a check, run it in the suite, regenerate one file"
  2: "light — documentation, checked by coverage.py"
  3: "light — documentation, checked by test_docs_names.py"
  4: "light — two text fields on GitHub, nothing in the repository"
reviewers:
  - codex (diff)   # team default; no plan review: every step is light and has a check
files:
  - plan/2026-12-30-290-showcase-up-to-date.md
  - docs/media/coverage.py
  - docs/media/promo/inventory.md
  - tests/test_showcase.py
  - docs/SHOWCASE.md
  - README.md
  - docs/GUIDE.md
dependencies: []
---

# Plan: bring the showcase, README and guide up to date (#290)

## Why

The showcase was written on 23 December and has not followed the code since. Its own check crashes and nothing runs it, so nobody
saw. New visitors read that Nixi has six characters, and about none of the newest features.

## Proposed outcome

- **O1.** The showcase covers every phrase, setting, key, character and plugin the code has, and the test suite fails when it does not.
- **O2.** The showcase tells what came after 23 December, including #286, #287 and #288.
- **O3.** The README names the twelve characters and leads to the newest features. The guide says how to show the agent's desktop and
  how to add to a running task.
- **O4.** "About" on GitHub describes Nixi, not Void.

## Design

Text is written from the code and the guide, not from memory; each new sentence is checked against the line that does it. Where a
feature works only in Nixi mode, or only outside it, the text says so. No new pictures: the clip for the README is #285.

The check runs in the normal suite, so a pull request that adds a phrase must also add it to the showcase. That is a small extra step
each time, and the reason it will not go stale again. Rejected: a reminder in AGENTS.md only, which is what failed.

Risk: a wrong claim in public text. The diff review checks each claim against the code.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 The showcase covers what the code has, and the suite checks it | `test_showcase.py` | pre-merge |
| O2 The newer features are in it | reading it against the list in step 2; the diff review | pre-merge |
| O3 README and guide are right | `test_docs_names.py`; the diff review | pre-merge |
| O4 "About" describes Nixi | `gh repo view --json description,homepageUrl` | post-merge |

## Steps

1. `docs/media/coverage.py`, `docs/media/promo/inventory.md`, `tests/test_showcase.py` (new).
   Find `handle` by `def handle(text` in both places (63, 110), so another argument does not break it. Map `APP_ADD` to "Memory" and
   `VOICE_NO` to "Agents and terminals". The new test runs `check()` and prints what is missing. Then
   `coverage.py --write <main sha>`.
   → verify by `python3 -B .github/ci/run_tests.py test_showcase.py`: fails before (crash), passes after
   Deps: none
   Traps: the test only reads files; it must not import the server.
2. `docs/SHOWCASE.md`, under the headings it has:
   - Agents and terminals: approving by voice (the whole answer must be yes; "always" needs a click), which agents can be approved.
   - Messages and notifications: sending mail needs your click.
   - Stopping and steering: a task that does not stop is ended by force after three seconds; Restart Nixi when clicks are off.
   - Phone and calls: open an app, what is on the screen, home, back, scroll; picking a phone or tablet by name.
   - Camera and screen look: he does not look when he cannot confirm the session or that the screen is unlocked; private windows.
   - Memory: a note for one app; what he won't remember, and what he misses.
   - ai-mirror: grant cards, one Stop for everything, "show me the agent desktop" and "hide the agent desktop", the sign-in card.
   - Keys: searching his actions from Omarchy.
   → verify by `python3 docs/media/coverage.py`, and each sentence against the code
   Deps: 1
   Traps: the three fixes #286 to #288 are on main but not yet on every machine; the text describes main.
3. `README.md:27-29, 286-297`, `docs/GUIDE.md` (While it works; Desktop agent).
   All twelve characters with their pictures. Links under "Next" to notes for one app, what he won't remember and sign-ins. In the guide:
   the phrases for the agent's desktop, and that what you say while he works goes to the running task.
   → verify by `python3 -B .github/ci/run_tests.py test_docs_names.py test_showcase.py`
   Deps: 2
   Traps: the README's opening stays as it is; #285 changes it.
4. After the merge, on GitHub: the description becomes "A snowflake desktop companion for nixarchy. Say "Hey Nixi" and the agent does the
   work, under nixi's rules." The homepage becomes the showcase. The credit to Void stays at the end of the README.
   → verify by `gh repo view --json description,homepageUrl`
   Deps: 3

## Post-merge

1. Step 4.

## Tests

The commands above, then the full suite.

## Rollback

Revert the merge. The old "About": "A voice-first desktop companion for Claude Code. Say "hey Void" and a little orb (or a notch in
your screen's edge) does the work. Windows and Linux, 100% local voice.", homepage https://github.com/PLAYER99-void/void/releases/latest.

## Deviations

- Step 1: `--write` also crashed, on `phone_device_generic`, which is a table and not a list. Fixed in the same line.
- Step 1, after the review: the check also wants an example in the text for every phrase, and every setting and plugin by name.
- Steps 2 and 3, after the review: three settings were missing from both tables (`phone_screen_on`, `mail_on`, `agent_approvals`).

## Evidence

- 1 red: `python3 -B .github/ci/run_tests.py test_showcase.py` → 0/1 files passed, 2 errors (the check could not find `handle`)
- 1: `python3 -B .github/ci/run_tests.py test_showcase.py` → 1/1 files passed, 251 items
- 2: `python3 docs/media/coverage.py` → total=251, no FAIL line
- 3: `python3 -B .github/ci/run_tests.py test_docs_names.py test_showcase.py` → 2/2 files passed
- O1: `python3 -B .github/ci/run_tests.py test_showcase.py` → 1/1 files passed; without the phone's screen in the tour it fails
- O2: docs/SHOWCASE.md
- O3: `python3 -B .github/ci/run_tests.py test_docs_names.py` → 1/1 files passed

## Review triage

- codex-diff r1: 14 findings
- codex-diff r1 F1 [blocker] The check passes when a feature's text is removed => fixed (docs/media/coverage.py)
- codex-diff r1 F2 [blocker] The sign-in privacy promise is too strong => fixed (docs/GUIDE.md)
- codex-diff r1 F3 [blocker] The README says secrets are always refused => fixed (README.md)
- codex-diff r1 F4 [blocker] "Stop" does not take desktop access back; Super+Shift+Esc does => fixed (docs/SHOWCASE.md)
- codex-diff r1 F5 The check misses the desktop phrases and some settings => fixed (docs/media/coverage.py), except new alternatives of a known phrase: the tour shows examples, not every wording
- codex-diff r1 F6 When words go to the running task => fixed (docs/GUIDE.md)
- codex-diff r1 F7 Some Mechanic cards need a click => fixed (docs/SHOWCASE.md)
- codex-diff r1 F8 Which mail replies have a Send card => fixed (docs/SHOWCASE.md)
- codex-diff r1 F9 The phone's screen works without Flux => fixed (docs/SHOWCASE.md)
- codex-diff r1 F10 An unknown device name asks nothing => fixed (docs/SHOWCASE.md)
- codex-diff r1 F11 The session check, and the two kinds of screenshot => fixed (docs/SHOWCASE.md)
- codex-diff r1 F12 The agent asks for a sign-in; the site may be unknown => fixed (docs/GUIDE.md)
- codex-diff r1 F13 `VOICE_NO` belongs to agent approvals => fixed (docs/media/promo/inventory.md)
- codex-diff r1 F14 When Restart Nixi is not shown => fixed (docs/SHOWCASE.md)
- codex-github r1: 1 finding
- codex-github r1 F1 the example check skips the phrases the page itself understands => fixed (docs/media/coverage.py)
