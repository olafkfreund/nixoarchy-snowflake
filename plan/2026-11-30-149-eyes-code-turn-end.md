---
status: approved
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

- Claude's `Stop` and `StopFailure` hook payloads → kind `idle` (project from `cwd`), never "done".
- `idle` is not rate-limited, does not move the focus target, and clears the matching `working` rate slot.
- Entries are per session, not per project (plan review): the CLI forwards `session_id`; the server publishes a short
  hash of it as `sid`; the page keys entries by agent, project and `sid`, and an end with a `sid` removes only that
  session's entry. `working` is rate-limited per agent and session (or project when there is no session).
- The page ends that entry on `idle` and shows nothing else, hidden or not.
- nixos_config installs Claude `Stop` and `Notification` nixi hooks in the managed settings in the same PR as the
  nixi-companion bump. The 15-minute fallback stays. Codex and agy unchanged.

## Steps

1. `bin/nixi-companion:67`: add `session_id` to the forwarded hook fields (12 fields at most, the server's cap).
   `app/server.py` `attention_parse` (line ~1667): in the Claude branch, `hook_event_name` `Stop`/`StopFailure` sets
   `kind, why = "idle", ""` and falls through to the shared project rule (`elif` for the notification case).
   `attention_accept`: `sid` = first 12 hex of sha1 of a `session_id` matching `[\w-]{8,64}`, else ""; update
   `_ATTN_TARGET` only when the kind is not `idle`; rate key `(frm, kind, sid or project)` for `working`, none for
   `idle` (which pops `(frm, "working", sid or project)`); publish `sid`.
   → verify: step 3 tests.
   Traps: the Notification branch treats any non-ask payload as "done"; Stop must be caught before it.
2. `app/static/index.html`: line 3128 adds `if(ev.kind==='idle'){ CP.agentEnd(ev.from,ev.project,ev.sid); return; }`
   after the `working` line, and the done/ask `agentEnd` call passes `ev.sid`; `CP.agent` (line ~5588) stores
   `{from, project, sid, last}` under `from|project|sid`; `agentEnd(from,project,sid)` deletes that agent's entries
   with that `sid` when given, else that project, else all.
   → verify: read the handler; a page check in a headless Chromium is not needed for three lines.
   Traps: no card, flash, voice or desktop notification for idle.
3. `tests/test_agent_approvals.py` next to `test_working_from_each_agent`: replace the `Stop != working` assert with
   `Stop`/`StopFailure` with `cwd` → `("idle", "proj", "")`, without → `("idle", "", "")`; a new test: two sessions
   start at 100 and 105 (both published, with different `sid`), session A idle at 110 and again at 112 (both
   published, not rate-limited), A works again at 115 (published: slot cleared), and an idle does not change
   `_ATTN_TARGET`.
   → verify: `nix develop -c python3 -m unittest discover -s tests` has no failures that `main` lacks.
   Traps: tests must not import server under the real HOME (they use the existing setUpClass).
4. After merge and a `v1.9.0` release (version bump PR): nixos_config `modules/programs/nixi-agent-hooks.nix` adds
   `Stop`, `StopFailure` and `Notification` entries (`nixi "attention --from claude --hook"`, timeout 5) beside `UserPromptSubmit`,
   in one PR with the `nixi-companion` input bump to v1.9.0. Deploy p620 from a clean worktree (theme file copied in),
   `nix store diff-closures` first; razer per the owner.
   → verify: `/etc/claude-code/managed-settings.json` lists the three nixi Claude hooks; Nixi reports 1.9.0; a prompt
   switches the code on and the turn end switches it off.
   Traps: never the hook without the bump; deploys keep the uncommitted theme; restart Nixi with the live Hypr
   signature right after the switch (until then the old server turns a Stop into "finished"). Then remove p620's
   hand-added nixi `Notification` line from `~/.claude/settings.json` so it does not run twice.

## Tests

`nix develop -c python3 -m unittest discover -s tests`. No plugin code changes, so no plugin sandbox run.

## Review

Codex (gpt-6.2-astra) plan review, 2026-11-30, six findings, all confirmed and folded in: (1) a Stop cleared other
sessions' entries in the same or an empty project → per-session `sid`; (2) deploy order → restart Nixi right after
the switch, rollback removes the hooks first; (3) the `working` limit dropped a second session's start, and a Stop's
target moved the focus → per-session rate key, idle leaves the target; (4) p620's duplicate `Notification` → removed
after deploy; (5) failed turns emit `StopFailure` → wired too; (6) `proj` is set after the branches → fall through,
and the Stop test needs `cwd`.

Codex (gpt-6.2-astra) diff review, 2026-11-30, three findings, all confirmed and fixed in the same commit as this
note (deviations from step 1): a rate-limited `done`/`ask` now still publishes a quiet `idle` for that work (else a
second Codex session's code stayed on); the CLI reads up to 8 MiB of hook JSON (a `Stop` with a long last reply passed
64 KiB, failed to parse and became a "needs you" card); `_ATTN_LAST` drops entries older than 30 s on each call.

## Rollback

Revert the Nixi PR and the nixos_config PR (hooks first: an old Nixi with the Stop hook shows "finished" each turn).
