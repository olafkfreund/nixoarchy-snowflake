---
status: approved
issue: 250
tiers:
  1: "standard — rewrites two page-test cases and adds eight; the test is the regression check for step 2"
  2: "standard — local page logic: one switch becomes a small list of switches, with the page test as its check"
  3: "light — three doc lines that say there is only an ai-mirror switch; text only, no check beyond a grep"
reviewers:
  - codex (plan)   # plan review (agent-team on): not every step is light
  - codex (diff)   # fresh diff review after step 3: the manager (Claude) implements all three steps, so another provider reviews
files:
  - plan/2026-12-23-250-omarchy-switch.md
  - app/static/index.html
  - tests/desktop_agents_fit.mjs
  - docs/GUIDE.md
  - README.md
  - docs/SHOWCASE.md
dependencies: []
---

# Plan: Settings Omarchy switch beside ai-mirror (#250)

## Why

nixi-nixarchy#249 (PR 269, deployed 2026-12-23) added Omarchy's agent tools as a second desktop-agent backend. The bridge reports `omarchy` in `desktopAgents.installed` when the pinned Omarchy has the tools, and `DESKTOP_AGENTS` in `app/server.py:8197` already allows it. But Settings → Desktop agent draws only the ai-mirror switch (`#desktopAgentAiMirrorSw`, `app/static/index.html:1167`), shows the row only when `installed` has `ai-mirror` (`:6258`), and the change handler (`:6617`) only adds or removes `ai-mirror`. So the owner cannot turn Omarchy on.

## Proposed outcome

- **O1.** Settings → Desktop agent shows an Omarchy switch beside the ai-mirror switch when the bridge reports `omarchy` installed, and no Omarchy switch when it does not.
- **O2.** The Omarchy switch is off until turned on; a toggle posts the enabled list built from the current state of the installed agents' switches (so the other agent's state is kept, even for two quick toggles, and an uninstalled agent is never posted); turning it on applies to the next conversation, turning it off takes effect at once (as the bridge does), and the choice survives a restart.

## Design

How it works today. The page reads `info.desktop_agents = {installed, enabled}` (from `state_info()` at `app/server.py:12827`, which is the bridge's `desktopAgents` after `desktop_agent_state()` drops names outside `DESKTOP_AGENTS`). `renderSettings` (`index.html:6255-6261`) shows `#desktopAgentsRow` when `installed` has `ai-mirror` and checks the switch when `enabled` has it. The change handler (`:6617-6621`) builds the next list from `enabled` and calls `setSetting({desktop_agents: next})`, which POSTs `/api/settings`. The server (`app/server.py:13363-13372`) accepts a list of `DESKTOP_AGENTS` names alone, sends `{type: "desktopAgents", enabled}` to the bridge, and waits for its ack (`bridge_desktop_agents`, `:12295`). nixi-nixarchy `bridge/bridge.js` (`desktopAgents` handler near `:1218`) validates and stores the list through `mergeSettings` into its settings file, so it survives a restart, and re-emits `ready` and `settings` with `desktopAgents: {installed, enabled}`. It treats `enabled: ["omarchy"]` as a first-class value: `omarchyBlocked` (`:136`) refuses Omarchy tool calls unless `desktopAgents` includes `omarchy` and Omarchy is on disk, and `desktopAgentSettings()` always sends the full list. The server and bridge therefore need no change.

Chosen solution. Generalise the one switch into a small table instead of copying it. In `index.html`:

- Keep the single row `#desktopAgentsRow` and its one hint. Inside it put one `<label class="tg">` per agent, each with `data-desktop-agent="<name>"` (never `data-agent`, see Risks): the existing `ai-mirror` label (id `desktopAgentAiMirrorSw` stays) and a new `omarchy` label (id `desktopAgentOmarchySw`, text `Omarchy`).
- `renderSettings`: loop over the row's `label[data-desktop-agent]`. A label is hidden (`label.hidden`) unless `installed` has its agent; its checkbox is checked only when it is shown and `enabled` has the agent. The row is hidden when no label is shown.
- Change handler: replace the `id==='desktopAgentAiMirrorSw'` block with one block keyed on `e.target.closest('#desktopAgentsRow label[data-desktop-agent]')`. It reads the changed agent from that label's `data-desktop-agent`, and `installed` from `info.desktop_agents.installed`. If the changed agent is not in `installed`, it calls `renderSettings()` (which resets the checkbox) and returns: nothing is posted, so a programmatic `.click()` or `change` on a hidden switch cannot enable an uninstalled agent. Otherwise it builds `next` from the current checked state of the installed agents' switches (`label[data-desktop-agent]` whose agent is in `installed` and whose input is checked, in row order), not from the last server reply, then `setSetting({desktop_agents: next}).then(ok=>{ if(!ok) renderSettings(); })` as today. Because `next` is read from the DOM at click time, a second toggle made before the first reply arrives still includes the first one. A stored `enabled` name that is not installed is not posted (the bridge intersects `enabled` with `installed` anyway, so it had no effect); this is a deliberate change and the safe direction.
- Hint: keep the sentence `Applies to your next conversation.` and add `Switching Omarchy off takes effect at once.` (the bridge says the same: `bridge.js:122`, `omarchyBlocked` refuses the next Omarchy tool call and pending permissions are rejected on receipt).

- CSS: add `#desktopAgentsRow label[hidden]{display:none}` next to the other per-element `[hidden]` rules (`.bar[hidden]` at `:730`, `#guideOffer[hidden]` at `:218`). `.tg{display:flex}` (`:710`) outranks the browser's `[hidden]{display:none}`, so without it a `hidden` label would still be drawn and clickable.

The ai-mirror behaviour is unchanged. Omarchy is off until switched on: with no saved field the bridge's `resolveDesktopAgents(undefined)` returns `['ai-mirror']`, intersected with installed (`bridge.js:109`, `trust-policy.js:148-150`), so a first run with both installed reports `enabled ['ai-mirror']` (ai-mirror on, Omarchy off). The tests cover both that first-run state and an explicit all-off `[]`.

Alternatives rejected.
- Copy the ai-mirror block for omarchy (a second `if(id==='desktopAgentOmarchySw')` and a second render line): two copies of the add/remove logic that must stay in step, and a third agent would need a third copy.
- Build the row entirely from `installed` in JS (no static labels): needs labels and wording for each name in JS, and the existing page test selects `#desktopAgentAiMirrorSw`; static labels keep that id and the markup style of the rest of Settings.
- Change `server.py`: not needed; `DESKTOP_AGENTS` already has `omarchy` and the endpoint is list-based.
- Bridge-side work: none; #249 is deployed.

Risks.
- A wrong list would drop the other agent: the test posts from `enabled: ['ai-mirror']` clicking Omarchy and expects both names, and from `['omarchy']` clicking ai-mirror on, expecting the full list `['ai-mirror','omarchy']` (row order; the server accepts any order).
- A second toggle before the first reply (stale list): the handler reads the checked state of the DOM, not `info`; case 15 delays the first reply and expects the second POST to carry both names. Limit: the two POSTs are still concurrent, so the server applies them in arrival order and the last (full) list wins; that is the correct end state.
- A hidden switch must not post: `.tg input{display:none}` means the checkbox is never visible, so visibility is measured on the label (`getComputedStyle(label).display` and `getClientRects().length`), and case 16 clicks the uninstalled agent's input programmatically and expects no POST.
- The document-level change handler (`:6591`) reads `e.target.dataset.agent` as the voice-mute agent (`agentClaudeSw` etc., `:1240-1242`). The new attribute is therefore `data-desktop-agent`, on the label only.
- A stored `enabled` name that is not installed (`installed ['ai-mirror'], enabled ['omarchy']`): the Omarchy switch is not drawn and not checked, and toggling ai-mirror posts `['ai-mirror']` only (the unavailable name is dropped, never posted). Covered by case 14.
- Existing test case 4 pins "no omarchy switch"; it is rewritten, not deleted.
- "Survives a restart" depends on the deployed bridge; proven post-merge, not in the page test.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 Omarchy switch shown beside ai-mirror when installed, absent when not | `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_desktop_agents_fit.py` (cases 3, 4, 9, 13, 14: visible label has a box, absent label has `display: none` and no box) | pre-merge |
| O2 off until turned on; the list is built from the installed switches (no stale or uninstalled name); on applies next conversation, off at once; survives a restart | Pre-merge evidence: the same run (case 4 first-run and all-off, cases 10-12, 15 two quick toggles, 16 no POST for an uninstalled agent), and the hint and docs grep from step 3. Post-merge owner check (outstanding until done): see Post-merge 2 | pre-merge evidence, then post-merge owner check |

## Steps

1. tests/desktop_agents_fit.mjs:51-107 (cases 3, 4, 5), add cases after 8 (about :139): add expectations for the new switch → run `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_desktop_agents_fit.py` (the pattern is the file's basename, not a path).
   - Use optional chaining on every Omarchy lookup (`document.querySelector('#desktopAgentOmarchySw')?.click()`, `?.checked`), because `ev()` throws on a page exception with no try/catch and one null would abort the script; each case then reports its own `CUT`.
   - Visibility helpers inside the page script (measure the label, never the input: `.tg input{display:none}` gives the input zero boxes even when the switch is drawn): `lab = n => document.querySelector('#desktopAgentsRow label[data-desktop-agent="'+n+'"]')`; `drawn = n => { const l = lab(n); return !!l && getComputedStyle(l).display !== 'none' && l.getClientRects().length > 0 && l.getBoundingClientRect().width > 0; }`. Guard the null first: `getComputedStyle(null)` throws, and before step 2 `lab()` is null, so `drawn` returns false and the case reports a `CUT` instead of aborting. A missing or absent label is asserted `drawn === false`; an installed one `drawn === true` (so an implementation that hides every label fails).
   - Case 3 (`installed ['ai-mirror']`): `drawn('ai-mirror') === true`, `drawn('omarchy') === false`, and the Omarchy label exists with computed `display: none`.
   - Case 4 splits in two, both with both installed: (a) first run, `enabled ['ai-mirror']` (the bridge's real default): both drawn, ai-mirror checked, Omarchy unchecked, `#desktopAgentOmarchySw` present, its label text is `Omarchy`; (b) explicit `enabled: []`: both drawn, both unchecked.
   - New case 9 "omarchy only": `installed ['omarchy']`, row not hidden, `drawn('omarchy') === true`, `drawn('ai-mirror') === false`.
   - New case 10 "omarchy toggle posts": from `installed ['ai-mirror','omarchy'], enabled ['ai-mirror']`, click `#desktopAgentOmarchySw`, expect post `{desktop_agents: ['ai-mirror','omarchy']}` and checked.
   - New case 10b "ai-mirror added while omarchy is on": from `installed ['ai-mirror','omarchy'], enabled ['omarchy']`, click the ai-mirror switch on, expect post `{desktop_agents: ['ai-mirror','omarchy']}` (the full list in row order, not just `['ai-mirror']`).
   - New case 11 "keeps the other agent": from `enabled ['omarchy','ai-mirror']`, click the ai-mirror switch off, expect post `{desktop_agents: ['omarchy']}`. Regression guard: the old handler's filter already keeps `omarchy`, so this is green before step 2.
   - New case 12 "reverse order": from `enabled ['ai-mirror','omarchy']`, click the Omarchy switch off, expect post `{desktop_agents: ['ai-mirror']}`.
   - New case 13 "omarchy installed and enabled": `installed ['omarchy'], enabled ['omarchy']` -> Omarchy checked and drawn, `drawn('ai-mirror') === false`.
   - New case 14 "enabled but not installed": `installed ['ai-mirror'], enabled ['omarchy']` -> `drawn('omarchy') === false`, Omarchy not checked, ai-mirror drawn and unchecked; then click the ai-mirror switch on and expect post `{desktop_agents: ['ai-mirror']}` (the unavailable name is not posted).
   - New case 15 "two quick toggles": from `installed ['ai-mirror','omarchy'], enabled []`, set `window.__nextSettings` to a function that returns a promise resolved by a handle the test holds (the first reply is held), click ai-mirror, click Omarchy before releasing, then release the first reply and let the second resolve. Expect `__set` to be `[{desktop_agents:['ai-mirror']}, {desktop_agents:['ai-mirror','omarchy']}]` and both switches checked at the end. Red before step 2: the old handler has no Omarchy block, so the second click posts nothing and the second post is missing.
   - New case 16 "uninstalled agent cannot post": `installed ['ai-mirror'], enabled ['ai-mirror']`, programmatically `.click()` the (hidden) Omarchy input (and dispatch a `change` event on it), expect `__set` unchanged (no POST) and Omarchy unchecked afterwards.
   - Baseline: `test_desktop_agents_fit.py` runs and passes today (`ok 6.1s run=1 skips=0`, before any edit), so a red after the new cases is the new cases and nothing else.
   - Red (expected, confirm on the run before step 2): cases 3 and 14 fail on the `label[data-desktop-agent]` selector (no attribute yet, so the shown count is 0); case 4 fails on the missing Omarchy switch (2 switches wanted, 1 found); cases 9, 12 and 13 fail (no Omarchy switch to click or check, row hidden for `['omarchy']`); cases 10, 10b (the full-list assert) and 15 fail (the click on the missing switch is a no-op through `?.`, nothing or the wrong list is posted). Case 16 is green before step 2 (nothing exists to post) and stays a guard against step 2. Case 11 is already green and stays a guard. The run exits non-zero, with one `CUT` line per failing case.
   Deps: none
   Traps: tests run only through the CI runner, never `node` by hand against a desktop browser; the page test uses a headless Chromium with `--disable-gpu` (#138) and a throwaway home (`nixi_env`); never the real HOME or XDG_RUNTIME_DIR.
   Skills: none

2. app/static/index.html:1167 (row markup), CSS near :730, :6255-6261 (render), :6617-6621 (change handler): generalise as in Design → same run now exits 0 with no `CUT` line.
   - Row: add `data-desktop-agent="ai-mirror"` to the existing label, add the `omarchy` label after it, and set the one hint to `Applies to your next conversation. Switching Omarchy off takes effect at once.` (the test's `hasHint` check is an `includes` on the first sentence and still holds).
   - CSS: `#desktopAgentsRow label[hidden]{display:none}`.
   - Render and handler as in Design (list from the installed switches' checked state, early return for an uninstalled agent); no per-agent copy of the add/remove logic.
   Deps: 1
   Traps: never put `data-desktop-agent` (or any `data-agent`) on the `<input>`: the change handler at `:6591` reads `e.target.dataset.agent` as a voice-mute agent, and the checkbox is the event target. Keep the attribute on the label, and use `data-desktop-agent`, not `data-agent`. `index.html` is one file with inline JS; keep the existing `$`/`$$` helpers and the `setSetting` call and its revert-on-failure; the page may be served from the packaged app, so no new files.
   Skills: none

3. docs/GUIDE.md:973-979, README.md:260, docs/SHOWCASE.md:391: each says there is only an `ai-mirror` switch; reword to "a switch per installed desktop agent (`ai-mirror`, Omarchy)", and say when a change lands: switching a desktop agent on applies to your next conversation (a running one keeps its tools), switching Omarchy off takes effect at once (GUIDE.md:978 "a running one keeps its tools" must not be left as a blanket rule) → `grep -n "shows a switch for\|ai-mirror switch\|toggles .ai-mirror\|keeps its tools\|next conversation" docs/GUIDE.md README.md docs/SHOWCASE.md`, then read the resulting text in each of the three files: no line still claims a single switch, and each says Omarchy off applies at once; `git diff --stat` lists the page file, the test and these three docs only. No lang files are needed (the label text `Omarchy` is a proper name, like `ai-mirror`).
   Deps: 2 (the wording must match the page)
   Traps: keep the existing meaning ("applies to your next conversation" for switching on, "the bridge keeps the choice across a restart", "appears once a conversation has started"); do not touch any other docs line.
   Skills: none

## Post-merge

1. Deploy to p620 through the owner's flow (the manager deploys from a clean worktree; the owner OKs it first). No plugin folder changes in this task, so no folder plugin copy needs refreshing.
2. Owner checks on p620 (the O2 post-merge check). The bridge starts in Guide, which attaches no desktop tools, and the Omarchy tools attach to Claude only, so use a new Claude conversation in Mechanic mode. Settings → Desktop agent shows `ai-mirror` and `Omarchy`, Omarchy off. Turn Omarchy on, start a new Claude Mechanic conversation, and ask it to use one harmless Omarchy tool that is not a foreground screen verb (for example listing windows; screen verbs such as screenshot or click are still refused until A4's grant), and see the tool answer. Then switch Omarchy off and ask again in the same conversation: it is refused at once ("Omarchy is switched off"). Restart Nixi, send a first message (the switch only appears after the bridge has started a conversation) and see the switch still in its last state. Tick O2 on the issue.

## Tests

- `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_desktop_agents_fit.py` → exit 0, no `CUT` line (skipped when node or chromium is missing; the CI shell has both).
- `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_desktop_agents.py` → exit 0 (server side, unchanged, as a regression check).

## Rollback

Revert the commit: the page goes back to the one ai-mirror switch. The server and bridge are untouched, and a stored `enabled: ["omarchy"]` stays valid; the page just cannot change it.

## Deviations

- Step 2: desktop-agent saves are queued (`saveDesktopAgents`): the server refuses an overlapping save with 409 (`bridge_desktop_agents`, app/server.py:12297), so a quick second toggle waits for the first and sends the latest list. Case 15 now asserts the second POST waits. The hint and the three docs say switching Omarchy off takes effect once saved, and that a save during a reply is refused (codex diff r1). While a save is queued, a reply re-applies the queued list to the switches, so it never unticks a waiting toggle (PR review).

## Evidence

- 1 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_desktop_agents_fit.py` before step 2 → FAIL, 10 failed (CUT lines for the omarchy cases, the first-run state, two quick toggles and the uninstalled agent; cases 11 and 16 green as planned)
- 1: tests/desktop_agents_fit.mjs
- 2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_desktop_agents_fit.py test_desktop_agents.py` → 2/2 files passed
- 3: docs/GUIDE.md
- 3: README.md
- 3: docs/SHOWCASE.md
- 2 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_desktop_agents_fit.py` with the 99221de page → CUT two quick toggles: whileHeld 2 (the second save did not wait)
- 2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_desktop_agents_fit.py test_desktop_agents.py` after the save queue → 2/2 files passed
- 2 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_desktop_agents_fit.py` with the 2216e81 page → CUT two quick toggles: omarchyWhileQueued false (the first reply unticked the queued toggle)
- 2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_desktop_agents_fit.py test_desktop_agents.py` after keeping queued toggles → 2/2 files passed
- O1: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_desktop_agents_fit.py` → 1/1 files passed (Omarchy drawn only when installed; an uninstalled switch is not drawn and never posted)
- O2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_desktop_agents_fit.py` → 1/1 files passed (Omarchy off on first run; toggling one agent keeps the other); restart and next-conversation are the post-merge owner check

## Review triage
- codex-plan r1: 8 findings
- codex-plan r1 F1 second toggle posts a stale enabled list => fixed (60bc9cd): the handler builds the list from the checked state of the installed switches, not the last reply; case 15 holds the first reply and expects both names in the second POST
- codex-plan r1 F2 check installed membership before posting => fixed (60bc9cd): handler returns early (re-render, no POST) for an agent not in `installed`; case 16 programmatic click on the uninstalled agent posts nothing
- codex-plan r1 F3 measure the visible label, not the hidden checkbox => fixed (60bc9cd): `drawn()` helper on the label (display plus box), installed asserted true, absent false, null guarded before `getComputedStyle`; holds, `.tg input{display:none}` at index.html:711
- codex-plan r1 F4 exercise adding ai-mirror while Omarchy is enabled => fixed (60bc9cd): new case 10b asserts `['ai-mirror','omarchy']`; case 14 now also asserts its POST (`['ai-mirror']`, unavailable name dropped, per the lead's steer)
- codex-plan r1 F5 live check needs a supported session and observable result => fixed (60bc9cd): new Claude Mechanic conversation, a harmless non-foreground tool, off-at-once check, first message before looking for the switch after restart (verified against origin/master 3bf7298 trust-policy.js and bridge.js)
- codex-plan r1 F6 document that switching Omarchy off is immediate => fixed (60bc9cd): hint, O2, step 3 wording and the grep (now includes `shows a switch for` and `keeps its tools`), read-through of each file; bridge.js:122 confirms
- codex-plan r1 F7 outcome ids O1/O2a/O2b/O2 mismatch => fixed (60bc9cd) in the lead's form, not as the review's O3: O1 and O2 only, one Done-when row each, O2's pre-merge evidence and post-merge owner check split inside its row; checklist ticks O2
- codex-plan r1 F8 fixture must use the bridge's real first-run default => fixed (60bc9cd): case 4 split into first-run `enabled ['ai-mirror']` (Omarchy off) and explicit `[]`; confirmed `resolveDesktopAgents(undefined)` returns `['ai-mirror']`
- codex-diff r1: 2 findings
- codex-diff r1 F1 a quick second toggle could be refused with 409 and lost => fixed (4d77d4f)
- codex-diff r1 F2 the hint said switching Omarchy off takes effect at once, but a save during a reply is refused => fixed (4d77d4f)
- codex-pr r1: 1 finding
- codex-pr r1 F1 a reply during a queued save unticked the waiting toggle => fixed (63aae97)
