---
status: draft
issue: 250
tiers:
  1: "standard — rewrites two page-test cases and adds six; the test is the regression check for step 2"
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
- **O2.** The Omarchy switch is off until turned on, turning it on posts the full enabled list (the other agent's state is kept), and it applies to the next conversation and survives a restart.

## Design

How it works today. The page reads `info.desktop_agents = {installed, enabled}` (from `state_info()` at `app/server.py:12827`, which is the bridge's `desktopAgents` after `desktop_agent_state()` drops names outside `DESKTOP_AGENTS`). `renderSettings` (`index.html:6255-6261`) shows `#desktopAgentsRow` when `installed` has `ai-mirror` and checks the switch when `enabled` has it. The change handler (`:6617-6621`) builds the next list from `enabled` and calls `setSetting({desktop_agents: next})`, which POSTs `/api/settings`. The server (`app/server.py:13363-13372`) accepts a list of `DESKTOP_AGENTS` names alone, sends `{type: "desktopAgents", enabled}` to the bridge, and waits for its ack (`bridge_desktop_agents`, `:12295`). nixi-nixarchy `bridge/bridge.js` (`desktopAgents` handler near `:1218`) validates and stores the list through `mergeSettings` into its settings file, so it survives a restart, and re-emits `ready` and `settings` with `desktopAgents: {installed, enabled}`. It treats `enabled: ["omarchy"]` as a first-class value: `omarchyBlocked` (`:136`) refuses Omarchy tool calls unless `desktopAgents` includes `omarchy` and Omarchy is on disk, and `desktopAgentSettings()` always sends the full list. The server and bridge therefore need no change.

Chosen solution. Generalise the one switch into a small table instead of copying it. In `index.html`:

- Keep the single row `#desktopAgentsRow` and its one hint. Inside it put one `<label class="tg">` per agent, each with `data-desktop-agent="<name>"` (never `data-agent`, see Risks): the existing `ai-mirror` label (id `desktopAgentAiMirrorSw` stays) and a new `omarchy` label (id `desktopAgentOmarchySw`, text `Omarchy`).
- `renderSettings`: loop over the row's `label[data-desktop-agent]`. A label is hidden (`label.hidden`) unless `installed` has its agent; its checkbox is checked only when it is shown and `enabled` has the agent. The row is hidden when no label is shown.
- Change handler: replace the `id==='desktopAgentAiMirrorSw'` block with one block keyed on `e.target.closest('#desktopAgentsRow label[data-desktop-agent]')`. It reads the agent name from that label's `data-desktop-agent` and builds `next` from `enabled` (add or remove that one name, other names untouched), then `setSetting({desktop_agents: next}).then(ok=>{ if(!ok) renderSettings(); })` as today.

- CSS: add `#desktopAgentsRow label[hidden]{display:none}` next to the other per-element `[hidden]` rules (`.bar[hidden]` at `:730`, `#guideOffer[hidden]` at `:218`). `.tg{display:flex}` (`:710`) outranks the browser's `[hidden]{display:none}`, so without it a `hidden` label would still be drawn and clickable.

The ai-mirror behaviour is unchanged. Omarchy is off until switched on because `enabled` comes from the bridge and is `[]` by default.

Alternatives rejected.
- Copy the ai-mirror block for omarchy (a second `if(id==='desktopAgentOmarchySw')` and a second render line): two copies of the add/remove logic that must stay in step, and a third agent would need a third copy.
- Build the row entirely from `installed` in JS (no static labels): needs labels and wording for each name in JS, and the existing page test selects `#desktopAgentAiMirrorSw`; static labels keep that id and the markup style of the rest of Settings.
- Change `server.py`: not needed; `DESKTOP_AGENTS` already has `omarchy` and the endpoint is list-based.
- Bridge-side work: none; #249 is deployed.

Risks.
- A wrong `enabled` list would drop the other agent: the test posts from `enabled: ['ai-mirror']` and expects both names, and from `['omarchy']` toggling ai-mirror, expecting `['omarchy','ai-mirror']`.
- Hidden labels still count in the DOM: the tests count shown switches (`label[data-desktop-agent]:not([hidden]) input`), not all checkboxes, and assert `getComputedStyle(label).display === 'none'` for an uninstalled agent (the `.tg` rule must not win).
- The document-level change handler (`:6591`) reads `e.target.dataset.agent` as the voice-mute agent (`agentClaudeSw` etc., `:1240-1242`). The new attribute is therefore `data-desktop-agent`, on the label only.
- A stored `enabled` name that is not installed (`installed ['ai-mirror'], enabled ['omarchy']`): the Omarchy switch is not drawn and not checked, and toggling ai-mirror posts the full list, keeping `omarchy`. Covered by case 14.
- Existing test case 4 pins "no omarchy switch"; it is rewritten, not deleted.
- "Survives a restart" depends on the deployed bridge; proven post-merge, not in the page test.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 Omarchy switch shown beside ai-mirror when installed, absent when not | `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_desktop_agents_fit.py` (cases 3, 4, 9, 13, 14, and the computed-display asserts) | pre-merge |
| O2a off until turned on, posts the full list (keeps the other agent) | the same run (the unchecked case 4; cases 10, 11, 12) | pre-merge |
| O2b survives a restart, applies to the next conversation | the owner sees the switch on p620, turns it on, restarts Nixi and finds it still on, then starts a new conversation and sees Omarchy's tools allowed (bridge behaviour, not in the page test) | post-merge |

## Steps

1. tests/desktop_agents_fit.mjs:51-107 (cases 3, 4, 5), add cases after 8 (about :139): add expectations for the new switch → run `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_desktop_agents_fit.py` (the pattern is the file's basename, not a path).
   - Use optional chaining on every Omarchy lookup (`document.querySelector('#desktopAgentOmarchySw')?.click()`, `?.checked`), because `ev()` throws on a page exception with no try/catch and one null would abort the script; each case then reports its own `CUT`.
   - Case 3 (`installed ['ai-mirror']`): count shown switches with `row.querySelectorAll('label[data-desktop-agent]:not([hidden]) input').length` (still 1); add `omarchyShown: false` and `omarchyDisplay: 'none'` (`getComputedStyle` of the Omarchy label, which stays in the DOM when step 2 is done) and `omarchyBox: 0` (`getClientRects().length` of its input, so it cannot be clicked).
   - Case 4 becomes "both installed, `enabled: []`": 2 shown switches, both unchecked, `#desktopAgentOmarchySw` present and its label text is `Omarchy`.
   - New case 9 "omarchy only": `installed ['omarchy']`, row not hidden, 1 shown switch, it is the Omarchy one; the ai-mirror label has computed `display: none` and its input has no box.
   - New case 10 "omarchy toggle posts": from `installed ['ai-mirror','omarchy'], enabled ['ai-mirror']`, click `#desktopAgentOmarchySw`, expect post `{desktop_agents: ['ai-mirror','omarchy']}` and checked.
   - New case 11 "keeps the other agent": from `enabled ['omarchy','ai-mirror']`, click the ai-mirror switch off, expect post `{desktop_agents: ['omarchy']}`. Regression guard: the old handler's filter already keeps `omarchy`, so this is green before step 2.
   - New case 12 "reverse order": from `enabled ['ai-mirror','omarchy']`, click the Omarchy switch off, expect post `{desktop_agents: ['ai-mirror']}`.
   - New case 13 "omarchy installed and enabled": `installed ['omarchy'], enabled ['omarchy']` -> Omarchy checked, ai-mirror not drawn (computed `display: none`, no input box).
   - New case 14 "enabled but not installed": `installed ['ai-mirror'], enabled ['omarchy']` -> Omarchy not drawn (computed `display: none`), not checked, ai-mirror shown and unchecked.
   - Baseline: `test_desktop_agents_fit.py` runs and passes today (`ok 6.1s run=1 skips=0`, before any edit), so a red after the new cases is the new cases and nothing else.
   - Red (expected, confirm on the run before step 2): cases 3 and 14 fail on the `label[data-desktop-agent]` selector (no attribute yet, so the shown count is 0); case 4 fails on the missing Omarchy switch (2 switches wanted, 1 found); cases 9, 12 and 13 fail (no Omarchy switch to click or check, row hidden for `['omarchy']`); case 10 fails (the click is a no-op through `?.`, nothing is posted). Case 11 is already green and stays a guard. The run exits non-zero, with one `CUT` line per failing case.
   Deps: none
   Traps: tests run only through the CI runner, never `node` by hand against a desktop browser; the page test uses a headless Chromium with `--disable-gpu` (#138) and a throwaway home (`nixi_env`); never the real HOME or XDG_RUNTIME_DIR.
   Skills: none

2. app/static/index.html:1167 (row markup), CSS near :730, :6255-6261 (render), :6617-6621 (change handler): generalise as in Design → same run now exits 0 with no `CUT` line.
   - Row: add `data-desktop-agent="ai-mirror"` to the existing label, add the `omarchy` label after it, keep the one hint `Applies to your next conversation.`.
   - CSS: `#desktopAgentsRow label[hidden]{display:none}`.
   - Render and handler as in Design; no per-agent copy of the add/remove logic.
   Deps: 1
   Traps: never put `data-desktop-agent` (or any `data-agent`) on the `<input>`: the change handler at `:6591` reads `e.target.dataset.agent` as a voice-mute agent, and the checkbox is the event target. Keep the attribute on the label, and use `data-desktop-agent`, not `data-agent`. `index.html` is one file with inline JS; keep the existing `$`/`$$` helpers and the `setSetting` call and its revert-on-failure; the page may be served from the packaged app, so no new files.
   Skills: none

3. docs/GUIDE.md:973-979, README.md:260, docs/SHOWCASE.md:391: each says there is only an `ai-mirror` switch; reword to "a switch per installed desktop agent (`ai-mirror`, Omarchy)" → `grep -n "ai-mirror switch\|toggles .ai-mirror" docs/GUIDE.md README.md docs/SHOWCASE.md` shows no line that still claims a single switch, and `git diff --stat` lists the page file, the test and these three docs only. No lang files are needed (the label text `Omarchy` is a proper name, like `ai-mirror`).
   Deps: 2 (the wording must match the page)
   Traps: keep the existing meaning ("applies to your next conversation", "the bridge keeps the choice across a restart", "appears once a conversation has started"); do not touch any other docs line.
   Skills: none

## Post-merge

1. Deploy to p620 through the owner's flow (the manager deploys from a clean worktree; the owner OKs it first). No plugin folder changes in this task, so no folder plugin copy needs refreshing.
2. Owner checks on p620: Settings → Desktop agent shows `ai-mirror` and `Omarchy`, Omarchy off; turn it on, start a new conversation, and see Omarchy's tools allowed; restart Nixi and see the switch still on. Tick O2 on the issue.

## Tests

- `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_desktop_agents_fit.py` → exit 0, no `CUT` line (skipped when node or chromium is missing; the CI shell has both).
- `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_desktop_agents.py` → exit 0 (server side, unchanged, as a regression check).

## Rollback

Revert the commit: the page goes back to the one ai-mirror switch. The server and bridge are untouched, and a stored `enabled: ["omarchy"]` stays valid; the page just cannot change it.

## Deviations

None yet.

## Evidence

## Review triage
