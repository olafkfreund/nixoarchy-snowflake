---
status: approved
issue: 149
intent: intent/2026-11-30-149-eyes-code-turn-end.md
---

# Spec: end the "working" code at Claude Code's turn end

## Design

1. **Server** `app/server.py` `attention_parse`: for `frm == "claude"`, a payload with `hook_event_name == "Stop"`
   becomes `("idle", project, "")`, project from `cwd` as for `working`. Checked before the Notification branch, so
   it never becomes "done".
2. **Server** `attention_accept`: `idle` is not rate-limited (a dropped turn end would leave the code on), and it
   clears the `working` slot of that agent, so the next prompt inside 30 s still switches the code on.
3. **Page** `app/static/index.html` attention handler: `kind === 'idle'` calls `CP.agentEnd(from, project)` and
   returns: no card, flash, voice or notification, also when hidden.
4. **nixos_config** `modules/programs/nixi-agent-hooks.nix`: add Claude `Stop` and `Notification` hooks (the same
   `attention --from claude --hook` line) to the managed settings, in the same PR that bumps nixi-companion to the
   release with steps 1–3. The managed hooks merge per event with the existing notify hooks (`zipAttrsWith
   concatLists`). p620's identical hand-added `Notification` line may run twice; the 30 s per-kind limit drops the
   second "done".

The 15-minute fallback stays: one turn can run longer than any shorter limit, and it now matters only for agents that
send no end signal.

## Alternatives rejected

- Shorter fallback alone: cuts off long turns, still on for 15 min (or N min) after short ones.
- Only adding `Notification` on razer: the code lingers ~60 s per turn and headless runs still last 15 min.
- `Stop` as "done": a card and voice at every turn end.
- Codex `Stop`: its `notify` already ends turns; an unverified `requirements.toml` event could break Codex.

## Risks

- A Stop hook elsewhere that blocks makes Claude continue after our `idle`: the code goes off early until the next
  prompt. Accepted (decoration).
- Deploying the hook without the new Nixi shows "Claude finished" each turn: prevented by one PR.
- Razer: the nixos_config deploy also carries earlier unrelated changes on main (the owner deferred razer for 1.8.0).

## Verification

- Unit tests: `Stop` → `idle`; `idle` is not rate-limited and resets the working slot; existing attention tests pass.
- After deploy: the managed settings on p620 list `Stop` and `Notification` nixi lines; a prompt shows the code and it
  goes off at the turn end (`journalctl`/page check).
