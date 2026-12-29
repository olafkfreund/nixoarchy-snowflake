---
status: approved
issue: 268
author: olafkfreund
---

# Intent: after a page crash, say what is locked and offer a restart

## Problem

The page gets Nixi's click key once per start. A second request for the key is treated as an attack: the
server locks the key for the rest of its run (`app/server.py` 13779-13791).

A crash of the page's renderer triggers exactly that. The window reloads the page after 0.4 seconds
(`app/window.py` 447-448), the new page asks for the key again, and the key is locked. Staying locked is right
and stays: the server cannot tell a crashed page from another program asking, and the key must never be handed
out a second time. The owner has agreed to this.

What is wrong is what you are told, and what you can do about it.

- **The note names one feature.** It says "Agent approvals are off: something else asked for the click key.
  Restart Nixi to turn them back on." (13789). In fact every click-only action is off:
  - approving another agent's command, and Nixi's own click-only cards (sends, herdr writes);
  - allowing a desktop grant, the sign-in card's buttons, and show or hide of the agent desktop;
  - sending a text, replying to a phone notification, starting a call, and the call controls;
  - everything in WhatsApp that needs a click: send, send a file, download, forget, play, summary;
  - sending mail, once issue 266 is done.
- **The note is easy to miss.** It is shown in the small chip for 3.4 seconds
  (`app/static/index.html` 3704, 4857-4858), and only if the reloaded page is already listening for events when
  it is sent.
- **Later failures look like something else.** A refused click says "Message was not sent." or "The call
  didn't start. Check your phone." Nothing points to the locked key.
- **It blames "something else"** also when the cause was Nixi's own page crashing.
- **There is no restart button.** You have to know the command.

Found by reading the code; the crash itself was not reproduced.

## Proposed outcome

O2 and O4: narrowed by the owner on 2026-12-28. The wording in the plan's "Changes" and "Done when" applies.

- **O1.** After a page crash the click-only actions stay locked until Nixi restarts, and the click key is never
  given out a second time.
- **O2.** While the key is locked, the page shows a notice that stays until Nixi restarts. A page that loads
  after the lock shows it too.
- **O3.** The notice says that actions which need a click are off, names them in plain groups (approvals,
  grants and sign-in, phone, WhatsApp, mail), and does not blame another program when the cause is unknown.
- **O4.** The notice has a Restart Nixi button. One click restarts Nixi, and afterwards the click-only actions
  work again.
- **O5.** A click-only action that is refused because the key is locked says so and points to the restart.

## Affected users and systems

- Everyone who uses Nixi's page; most of all people with phone, WhatsApp, mail or agent approvals on.
- `app/server.py` (the click key, state for the page, a restart action), `app/static/index.html` (the notice
  and the refusal messages), `app/window.py` (the reload after a crash), tests around the click key
  (`tests/test_agent_approvals.py`), and `docs/GUIDE.md`.
- Issue 266: mail sending joins the locked actions, and its refusal message should use the same wording.

## Constraints

- The click key is never handed out twice in one server run. No "unlock" without a restart.
- The restart button must work without the click key, since the key is what is locked. It needs the window's
  token and must not be reachable with the tool token.
- A restart ends a running turn and, in Nixi mode, the bridge's conversation. The button must say so or ask
  when a turn is running.
- No automatic restart loop: a renderer that crashes again and again must not restart Nixi again and again.
- Restart handling touches the deployment path and the trust boundary, so the plan needs a heavy tier.

## Decisions

The owner accepted every recommendation below on 2026-12-28.

1. **Restart by button only, or by itself after a crash?** Recommendation: button only. An automatic restart
   would end a running turn without asking and can loop.
2. **Where does the notice live?** Recommendation: a fixed bar in the page, driven by a "key locked" flag in
   the page's state, so it survives reloads and does not depend on catching one event.
3. **Wording.** Recommendation: "Actions that need your click are off until Nixi restarts: approvals, grants
   and sign-in, phone, WhatsApp and mail. This happens after the page reloads or when something else asks for
   Nixi's click key."
4. **May anything holding the window's token restart Nixi?** Recommendation: yes. Resetting a shared setting
   already restarts Nixi with that token (`app/server.py` 14041), so no new power is given.
5. **Other reloads that lock the key** (the "server restarted" reload against a server that did not restart,
   F5 or a second tab in the browser fallback). Not checked in detail. Recommendation: no special cases; the
   same notice and button cover them.
6. **Order with 266.** Recommendation: 266 first, then this, so the list of locked actions is written once.
