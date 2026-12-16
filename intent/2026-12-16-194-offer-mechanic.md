---
status: approved
issue: 194
author: olafkfreund
---

# Intent: Offer Mechanic when a Guide user asks Nixi to act

## Problem

At Guide, "do it for me" can end as "Guide · not run" when the bridge refuses an action
(`nixi-nixarchy/bridge/bridge.js:538`). The companion explains the trust switch only in its command card and in
Settings (`app/static/index.html:3899`, `app/static/index.html:5658`). At the moment of the refusal, the user
needs to know three things:
- what switching would allow;
- who decides whether Nixi gets desktop control;
- how to take control back.

## Proposed outcome

- **O1.** When Guide blocks a requested action, the user sees a card in that conversation. It explains what
  Mechanic would allow and offers a switch.
- **O2.** A user who dismisses the offer stays at Guide, and the blocked action stays unrun.
- **O3.** A user who chooses the switch sees whether the bridge confirmed Mechanic, or why the change failed.
- **O4.** Before switching, the user can see how to take control back. When an agent has control, "Take control
  back" works from the companion.

## Affected users and systems

- **Companion:** Guide users meet the offer in `app/static/index.html` (olafkfreund/nixoarchy-snowflake).
- **Bridge:** trust changes cross into olafkfreund/nixi-nixarchy through `app/server.py:11094`.
- **Desktop control:** olafkfreund/ai-mirror is involved. The companion exposes its state at
  `app/server.py:11585`, and its take-back button is at `app/static/index.html:940`.
- **Hosts:** check p620 first. razer deploys via p620. Work on p510 needs the owner's OK.

## Constraints

- **Explicit choice.** Switching trust needs the user's own choice, never the agent's.
- **Reuse.** Use the bridge's trust request and its acknowledgement (`app/server.py:11094-11106`), and the
  existing Mirror snapshot (`app/server.py:11585`).
- **Mechanic is not control.** Switching to Mechanic grants no desktop control. ai-mirror's grant dialog stays the
  authority for its sessions.
- **Later backends.** When the Omarchy agent tool arrives (#195, nixi-nixarchy #249-#251), the card must not
  suggest that Mechanic lets it onto the user's screen. Its `--foreground` mode needs a Nixi grant.
- **Tests** use `nixi_env`, never the real HOME. No new dependencies.

## Open questions

None.
