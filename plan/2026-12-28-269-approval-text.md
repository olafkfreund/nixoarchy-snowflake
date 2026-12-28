---
status: approved
issue: 269
tiers:
  1: "light — one sentence in one page file, checked by grep and the existing approvals test"
  2: "light — documentation, five lines in one file, checked by grep and test_docs_names.py"
  3: "light — documentation, one line in one file, checked by grep"
  4: "light — three text sources of the promo, one line each, checked by grep"
files:
  - plan/2026-12-28-269-approval-text.md
  - app/static/index.html            # the Settings sentence
  - docs/GUIDE.md
  - docs/SHOWCASE.md
  - docs/media/promo/script.md
  - docs/media/promo/reddit.md
  - docs/media/promo/film/index.html # the caption text the promo film is rendered from
dependencies: []
---

# Plan: say that only Codex can be approved from Nixi (#269)

No coders and no extra reviewers: every step is a small text edit with a check, done by the manager.

## Why

Nixi can show a card for another agent's command, and a click on yes runs it. The server accepts such
requests from Codex only: `AGENT_APPROVE_FROM = frozenset({"codex"})` (`app/server.py` 92). Claude Code was
left out on purpose in #211, because when two hooks disagree it takes whichever answers first.

Seven places still say Claude Code is included:

| Place | What it says |
|---|---|
| `app/static/index.html` 1244 | Settings → Agents: "Claude Code and Codex ask in Nixi's card…" |
| `docs/GUIDE.md` 514 | heading "Approve or deny from Nixi (Claude Code and Codex)" |
| `docs/GUIDE.md` 516 | "Claude Code and Codex can ask in Nixi's card instead of their terminal…" |
| `docs/GUIDE.md` 522-523 | hook example with `approve --from claude` and `result --from claude` |
| `docs/GUIDE.md` 1021 | command table: `--from claude\|codex` for `approve` and `result` |
| `docs/SHOWCASE.md` 169 | "Claude Code and Codex can ask in Nixi's card…" |
| `docs/media/promo/script.md` 13, `reddit.md` 13, `film/index.html` 135 | "Approve Claude Code and Codex in one click." |

The guide contradicts itself: lines 531-533, a few lines below the example, already say that approvals work
for Codex and Claude Code is left out.

Someone who follows the example adds two hooks to Claude Code that do nothing. The server answers a Claude
request with "no decision" (`app/server.py` 1844-1846), and Claude Code asks in its own terminal as before.
Nothing unsafe happens; the text is simply wrong.

## Proposed outcome

- **O1.** Settings → Agents says that Codex asks in Nixi's card, and that Claude Code and agy keep asking in
  their own terminal.
- **O2.** The guide's approval section, its hook example and its command table name only Codex for `approve`
  and `result`. The Claude Code alert hook (`attention --from claude`) stays.
- **O3.** The showcase and the promo's text sources no longer say that Claude Code can be approved from Nixi.
- **O4.** Nothing changes in behaviour: a Claude Code hook that still calls `approve` gets no decision, as today.

## Design

Text only. Replace the sentence in each place; change no code.

Left alone on purpose:

- `bin/nixi-companion` still accepts `--from claude` for `approve` and `result` (136-148). An old Claude Code
  hook keeps working as a harmless no-op. Removing it would break those hooks for no gain.
- `docs/GUIDE.md` 524, `UserPromptSubmit … attention --from claude --hook`: this is the alert and the
  "working" display, not approval, and it works for Claude Code.
- `docs/GUIDE.md` 531-533 and 546: already correct.
- The translations (`app/lang/*.json`) and the Nix files do not make the claim (checked with grep).

Rejected:

- Adding Claude Code to `AGENT_APPROVE_FROM` to make the text true: #211 measured that this is unsafe.
- Hiding the Settings switch from Claude Code users: the switch is for Codex and the sentence now says so.

Risk: the two rendered films, `docs/media/promo/promo.mp4` and `promo-square.mp4`, show the old caption from
second 50 to 59. This plan corrects the text the films are made from, not the films. Rendering them again
needs the film pipeline and its checks (`docs/media/promo/NOTE.md`) and is a separate task. Until then the
source and the films differ in that one caption.

Not checked: the Home Manager module and docs in the `nixi-nixarchy` repository.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 Settings says Codex asks in the card and Claude Code and agy keep their own terminal | `grep -c "Codex asks in Nixi's card; only a click on yes runs it. Claude Code and agy keep asking in their own terminal." app/static/index.html` prints 1 | pre-merge |
| O2 the guide names only Codex for approve and result and keeps the Claude Code alert hook | `grep -c -e "approve --from claude" -e "result --from claude" -e "(Claude Code and Codex)" docs/GUIDE.md` prints 0, and `grep -c "attention --from claude --hook" docs/GUIDE.md` prints 2 | pre-merge |
| O3 the showcase and the promo text sources no longer make the claim | `grep -rnI "Claude Code and Codex" app docs README.md bin` prints nothing | pre-merge |
| O4 behaviour is unchanged | `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_agent_approvals.py test_agent_hooks.py test_docs_names.py` passes, and `git diff --stat origin/main` lists no file outside `files:` | pre-merge |

## Steps

1. `app/static/index.html:1244`: inside the `<small>` of the `agentApproveSw` label, replace
   `Claude Code and Codex ask in Nixi's card; only a click on yes runs it. agy can't be approved here.` with
   `Codex asks in Nixi's card; only a click on yes runs it. Claude Code and agy keep asking in their own terminal.`
   Keep the label text and the `id` → verify by the O1 grep (prints 1) and
   `grep -c "agy can't be approved here" app/static/index.html` (prints 0).
   Deps: none
   Traps: change the sentence only, not the checkbox `id` or the label, which the page script and tests use.
   Do not preview the page in a GPU Chrome; the grep is the check.
   Skills: none

2. `docs/GUIDE.md`:
   - 514: heading becomes `### Approve or deny from Nixi (Codex)`.
   - 516: replace the sentence with `Codex can ask in Nixi's card instead of its terminal. While Claude Code
     or Codex works, Nixi shows a decorative terminal.`
   - 522-523: delete the two lines `PermissionRequest … approve --from claude` and
     `PostToolUse, PostToolUseFailure … result --from claude`. Keep 521 (`# ~/.claude/settings.json`) and
     524 (`UserPromptSubmit … attention --from claude --hook`).
   - 1021: `(--from claude\|codex)` becomes `(--from codex)`.

   → verify by the O2 greps, `grep -n "nixi-companion approve" docs/GUIDE.md` (the row shows `--from codex`),
   and `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_docs_names.py`.
   Deps: none
   Traps: line 1020, the `attention` row, keeps `--from claude\|codex\|agy`. Nothing links to the old
   heading's anchor (checked with grep), so no link needs updating.
   Skills: none

3. `docs/SHOWCASE.md:169`: replace `Claude Code and Codex can ask in Nixi's card instead of in the terminal.`
   with `Codex can ask in Nixi's card instead of in its terminal. Claude Code and agy keep asking in their own.`
   → verify by `grep -c "Claude Code and Codex" docs/SHOWCASE.md` (prints 0).
   Deps: none
   Traps: none
   Skills: none

4. The promo's text sources:
   - `docs/media/promo/script.md:13` and `docs/media/promo/film/index.html:135`: replace
     `Approve Claude Code and Codex in one click.` with `Approve Codex in one click.`
   - `docs/media/promo/reddit.md:13`: replace `Claude Code and Codex can ask for approval on his card, and you
     answer with one click.` with `Codex can ask for approval on his card, and you answer with one click.`

   → verify by the O3 grep (prints nothing).
   Deps: none
   Traps: do not touch `promo.mp4`, `promo-square.mp4` or `poster.png`. In `film/index.html` change the
   caption string only; the two numbers before it are its start and end second.
   Skills: none

## Post-merge

1. After the next deploy, open Settings → Agents and read the sentence under "Approve other agents' commands
   here".
2. The two films stay as they are (owner, 2026-12-28).

## Tests

- `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_agent_approvals.py test_agent_hooks.py test_docs_names.py`:
  all pass.
- `grep -rnI "Claude Code and Codex" app docs README.md bin`: no output.
- `grep -c -e "approve --from claude" -e "result --from claude" docs/GUIDE.md`: 0.

## Rollback

Revert the commit. Only text changes; no setting, data or hook is touched.

## Deviations

None yet.

## Evidence

- 1: `grep -c "Codex asks in Nixi's card; only a click on yes runs it. Claude Code and agy keep asking in their own terminal." app/static/index.html` → 1
- 2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_agent_approvals.py test_agent_hooks.py test_docs_names.py` → 3/3 files passed
- 3: `grep -rnI "Claude Code and Codex" app docs README.md bin` → no output
- 4: `grep -rnI "Claude Code and Codex" app docs README.md bin` → no output
- O1: `grep -c "Codex asks in Nixi's card; only a click on yes runs it. Claude Code and agy keep asking in their own terminal." app/static/index.html` → 1
- O2: `grep -c -e "approve --from claude" -e "result --from claude" docs/GUIDE.md` → 0
- O2: `grep -c "attention --from claude --hook" docs/GUIDE.md` → 2
- O3: `grep -rnI "Claude Code and Codex" app docs README.md bin` → no output
- O4: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_agent_approvals.py test_agent_hooks.py test_docs_names.py` → 3/3 files passed

## Review triage

None: no `reviewers:` listed.
