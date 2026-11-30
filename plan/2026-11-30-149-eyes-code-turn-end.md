---
status: draft
issue: 149
spec: spec/2026-11-30-149-eyes-code-turn-end.md
coders:
  1: claude   # manager: a few lines in attention_parse/accept, below the handoff threshold
  2: claude   # manager: one line in the page
  3: claude   # manager: tests next to the existing attention tests
  4: claude   # manager: nixos_config hook lines, deployed by the manager
reviewers:
  - codex     # plan review (agent-team default)
  - codex     # diff review: a provider other than the implementer (Claude)
---

# Plan: end the "working" code at Claude Code's turn end

Decisions from the approved spec:

- Claude's `Stop` hook payload → kind `idle` (project from `cwd`), never "done".
- `idle` is not rate-limited and clears that agent's `working` rate slot.
- The page ends that agent's entry on `idle` and shows nothing else, hidden or not.
- nixos_config installs Claude `Stop` and `Notification` nixi hooks in the managed settings in the same PR as the
  nixi-companion bump. The 15-minute fallback stays. Codex and agy unchanged.

## Steps

1. `app/server.py` `attention_parse` (line ~1667): after the `working` branch and before `if frm == "claude":`, add
   `if frm == "claude" and g("hook_event_name") == "Stop":` returning `("idle", proj, "")` with the same project
   rule. `attention_accept` (line ~1776): skip the 30 s check when `kind == "idle"` and
   `_ATTN_LAST.pop((frm, "working"), None)`.
   → verify: step 3 tests.
   Traps: the Notification branch treats any non-ask payload as "done"; Stop must be caught before it.
2. `app/static/index.html:3128`: after the `working` line add
   `if(ev.kind==='idle'){ CP.agentEnd(ev.from,ev.project); return; }`.
   → verify: read the handler; `CP.agentEnd` already exists (line ~5589).
   Traps: no card, flash, voice or desktop notification for idle.
3. `tests/test_agent_approvals.py` next to `test_working_from_each_agent`: replace the `Stop != working` assert with
   `Stop` → `("idle", "proj", "")`; a new test: working at 100, idle at 110 and 115 both published, working at 120
   published (slot cleared).
   → verify: `nix develop -c python3 -m unittest discover -s tests` has no failures that `main` lacks.
   Traps: tests must not import server under the real HOME (they use the existing setUpClass).
4. After merge and a `v1.9.0` release (version bump PR): nixos_config `modules/programs/nixi-agent-hooks.nix` adds
   `Stop` and `Notification` entries (`nixi "attention --from claude --hook"`, timeout 5) beside `UserPromptSubmit`,
   in one PR with the `nixi-companion` input bump to v1.9.0. Deploy p620 from a clean worktree (theme file copied in),
   `nix store diff-closures` first; razer per the owner.
   → verify: `/etc/claude-code/managed-settings.json` lists the three nixi Claude hooks; Nixi reports 1.9.0; a prompt
   switches the code on and the turn end switches it off.
   Traps: never the hook without the bump; deploys keep the uncommitted theme; restart Nixi with the live Hypr
   signature.

## Tests

`nix develop -c python3 -m unittest discover -s tests`. No plugin code changes, so no plugin sandbox run.

## Rollback

Revert the Nixi PR and the nixos_config PR (hooks first: an old Nixi with the Stop hook shows "finished" each turn).
