---
status: approved
issue: 292
spec: spec/2027-01-01-292-visit-everyday.md
coders:
  1: codex   # independent worktree with its own checks
  2: codex   # the same agent, after step 1
  3: codex   # the same agent, after step 2
tiers:
  1: "heavy — security: a new request from another machine"
  2: "heavy — concurrency: several machines at once, and a thread that waits"
  3: "standard — a new card with page tests"
reviewers:
  - codex (plan)     # agent-team default plan reviewer
  - claude (diff)    # Codex implements, so another provider reads the diff
files:
  - intent/2027-01-01-292-visit-everyday.md
  - spec/2027-01-01-292-visit-everyday.md
  - plan/2027-01-01-292-visit-everyday.md
  - app/visits.py
  - app/visit_wire.py
  - app/visit_serve.py
  - app/quick.py
  - app/server.py
  - app/static/index.html
  - app/static/style/gallery.mjs
  - app/static/style/surfaces.md
  - app/lang/*.json
  - docs/GUIDE.md
  - README.md
  - tests/**
  - graphify-out/**
dependencies: []
---

# Plan: visits for every day (#292)

Decisions from the spec:

- **Note:** a fourth question `built` with empty readings, through the path that exists. On the desk: no collecting, shown even right after a visit and with the scene off (as the small line), the same one within a
  minute shown once, held in a list of its own (one for each machine) and shown before the kept visits' line. The sender hears the same whether it was shown or waits. Anything unclear after sending is `unsure`, "I don't know": one POST, no fallback to the
  status service. HTTP 400 is `old`, "can't do that yet".
- **Free:** one request through `Asker._begin`; `ask(peer, "load")` through one shared pool of four, this machine through `collect("load")`; every event is the whole picture with a counting number. The card owns its request: closing or replacing
  it ends the request, showing it doesn't, and late events never reopen it. Lowest processor use, then most free memory, then
  the configured order; no reading can't win. A card kind `free`: small `nw` windows with plate, head and two meters; the best with a bright edge and the words "least busy".
- **Back:** `visits.Watch`: in memory, one thread, every 30 seconds a connection to the visit port or else the status port; connected or refused = there. Back: up to two minutes for its door to accept, then until `card_hold()` is empty and nothing else
  runs, one more look, then take the entry under the lock (only if it is still the same) and start a normal visit `ok`, which `visit_call` opens on the page. Visits off empties the list at once. Ends by sentence, after 24 hours, with visits off, at a restart.
- Whole sentences only, in three languages (table in the spec). No new key, port or setting. Nothing from another machine reaches an agent.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 Which machine is free | `tests/test_visit_free.py` and the page test in both themes | pre-merge |
| O2 The note arrives, or waits | `tests/test_visit_note.py`, two desks | pre-merge |
| O3 Nixi says when a machine is back | `tests/test_visit_back.py` with a fake clock, one real port | pre-merge |
| O4 Waiting ends in four ways | `tests/test_visit_back.py` | pre-merge |
| O5 Three languages, nothing to an agent | `tests/test_visit_free.py`, `tests/test_visit_note.py` | pre-merge |
| O6 An older machine | `tests/test_visit_note.py` with the old HTTP handler, and an old desktop | pre-merge |

## Steps

1. `app/visit_wire.py:6`, `app/visits.py` (`_PARTS`, `Desk._one`, `answer`, `_show`, `_wait`, `answer_lines`, `told`, `visited`, `_door`, `_post`, `ask`), `app/server.py:13912` (the scene switch), `app/quick.py:532`, the phrases, `tests/test_visit_note.py` → verify by
   `python3 -B .github/ci/run_tests.py test_visit_note.py` and every other `tests/test_visit*.py`
   Deps: none
   Traps: `visit_wire.py` runs in the door with the standard library only. In `app/lang/`, every key goes into all three files. Tests never use the live door, port 9189 or the live Nixi.
   Skills: none
2. `app/visits.py` (`Asker`, new `Watch`), `app/server.py:13882` (`visit_start`), `:13967`, the settings route at `:14716`, the shutdown at `:15874`, `tests/test_visit_free.py`, `tests/test_visit_back.py` → verify by those two and `tests/test_visit*.py`
   Deps: 1
   Traps: results are published only while the request is the current one, under `Asker.lock`, like `_command`. Threads are daemons and end at shutdown.
   Skills: none
3. `app/static/index.html` (card kind `free` in `stageBuild`, its request in `stageShow` `:4726` and `stageClose` `:4747`, the visit that opens by itself), `app/static/style/gallery.mjs`, `surfaces.md`, `docs/GUIDE.md`, `README.md` (one line each), a page test → verify by
   `python3 -B .github/ci/run_tests.py test_style.py test_style_fit.py`, `test_visit_fit.py` alone, and the pictures
   Deps: 2
   Traps: read `app/static/style/README.md` first. Chromium headless with `--disable-gpu`. `test_visit_fit.py` takes about 3 minutes.
   Skills: none

## Post-merge

1. Deploy to p620 and razer. With the owner: the three sentences for real, one of them with razer suspended.

## Tests

The files above, then the full suite and the plugin sandbox tests. Steps 1 and 2 are shown failing before the change.

## Rollback

Revert the commit. A machine with the old version refuses the new question.

## Deviations

- `docs/SHOWCASE.md` and `docs/media/promo/inventory.md` name the new sentences too: `tests/test_showcase.py` asks for every phrase there.
- The check against the version before this change was run once with a copy of its code and isn't kept as a test.
- A machine that comes back also waits while you record or the agent answers, and it leaves a card you have open alone: then only words appear. The spec named visits, comparisons and commands.
- O5 is also proven by `tests/test_visit_phrases.py`, where the sentences of all three languages are.

## Evidence

- 1: `python3 -B .github/ci/run_tests.py test_visit_note.py test_visit_phrases.py test_visit_serve.py test_visits.py test_visit_two.py test_visit_voice.py` → all passed
- 1 red: `python3 -B .github/ci/run_tests.py test_visit_note.py` with the old `app/` → FAIL, 'unreadable' != 'old'
- 2: `python3 -B .github/ci/run_tests.py test_visit_free.py test_visit_back.py test_visit_commands.py test_visit_command_ask.py test_visit_two_commands.py` → all passed
- 2 red: `python3 -B .github/ci/run_tests.py test_visit_free.py test_visit_back.py` with the old `app/` → both FAIL (no `free`, no `Watch`)
- 3: `python3 -B .github/ci/run_tests.py test_style.py test_style_fit.py test_visit_fit.py test_lang_words.py test_showcase.py` → all passed
- O1: tests/test_visit_free.py
- O2: tests/test_visit_note.py
- O3: tests/test_visit_back.py
- O4: tests/test_visit_back.py
- O5: tests/test_visit_phrases.py
- O6: `python3 -B .github/ci/run_tests.py test_292_old_installation_local.py` with the code before this change, once as the door and once as the desktop → 1/1 files passed
- Full suite without the plugin sandbox and the long artwork files: 174 of 175 files passed; `test_style.py` compared with a newer `main` and passes since the merge

## Review triage

- codex-plan r1: 7 findings
- codex-plan r1 F1 a held note can disappear => fixed (spec, a list of its own)
- codex-plan r1 F2 a wrong outcome after the note arrived => fixed (spec, `unsure`)
- codex-plan r1 F3 the comparison's card cancels its own request => fixed (spec, Free)
- codex-plan r1 F4 a cancelled wait can still open a visit => fixed (spec, Back, steps 2 to 4)
- codex-plan r1 F5 the two minutes have no step => fixed (spec, Back, step 1)
- codex-plan r1 F6 the old version refuses at the door, not at the desk => fixed (spec, `old`)
- codex-plan r1 F7 the limit of four for each comparison => fixed (spec, one shared pool)
- claude-diff r1: 6 findings
- claude-diff r1 F1 [blocker] a finished comparison keeps a return from being told => fixed (the page ends it with the last reading; without a page it ends after 30 seconds, tested)
- claude-diff r1 F2 no answer in the notch, calm and other places without cards => fixed (he says it, tested in two)
- claude-diff r1 F3 a return replaces an open card with a draft => fixed (words only, and it waits for a recording or an answer, tested)
- claude-diff r1 F4 24 hours don't count a laptop's sleep => fixed (`_awake()`)
- claude-diff r1 F5 one fault ends the watcher => fixed (caught, tested)
- claude-diff r1 F6 O5 names other tests => fixed (Deviations)
