---
status: approved
issue: 194
intent: intent/2026-12-16-194-offer-mechanic.md
---

# Spec: Offer Mechanic after Guide blocks an action

## Design

**Trigger: the bridge's refusal.**
- At Guide, the bridge cancels the permission request and sends a `status` whose text starts with
  `Guide · not run: ` (`nixi-nixarchy/bridge/bridge.js:534-539`).
- The same signal covers a trust change during a permission check (lines 544-549 and 564-569).
- The bridge is not changed.
- In the companion's `run_bridge()` (`app/server.py:7896`, status mapping at 7988-7989), recognise that prefix
  only on a bridge `status`, and pass a distinct refusal event to the page.
- Agent prose, quoted commands and generic notices cannot trigger the offer.

**The card.**
- In the `send()` stream handler (`app/static/index.html:4901`), remember the refusal for that turn.
- When the turn releases the bridge, show one card in the conversation, even if several actions were refused.
- Reuse the card controls used at lines 3896-3899.
- The card explains:
  - that the action was blocked;
  - that Mechanic can run requested commands with approval, including an approval the user chose earlier to
    remember.
- It offers "Switch to Mechanic" and "Stay at Guide". Dismissing it closes the offer.
- Neither choice retries the blocked action.

**Who controls the desktop.** Before either button, the card says that the user decides who controls the desktop:
- An ai-mirror session needs its own grant dialog.
- A later Omarchy `--foreground` session needs a Nixi grant.
- Switching trust gives neither grant.
- It names the companion's "Take control back" button.

**The switch.**
- Only a user click on "Switch to Mechanic" sends the existing `/mechanic` command.
- Repeat clicks are ignored while the result is pending.
- The server's command handler (`app/server.py:12689-12697`) calls `bridge_trust()` under the turn lock.
- The card shows the outcome: the acknowledgement, or the failure, including a busy response and a bridge exit
  before confirmation (`app/server.py:11088-11111`).
- Trust is refreshed from companion state.
- Desktop ownership stays tied to `Mirror.snapshot()` (`app/server.py:11585`).
- The existing button (`app/static/index.html:940`) calls `mirRevoke()` through the binding at lines 3492-3497.

No new endpoint or dependency.

## Alternatives rejected

- **Matching the words "do it for me".** That would offer a switch even when Guide had blocked nothing.
- **Switching automatically, or replaying the request.** That turns a refusal into an action without a fresh
  decision by the user.
- **Explaining only in Settings.** That leaves the refusal unexplained in the conversation.

## Risks

- **Wording dependency.** The refusal prefix is the bridge's wording. If the wording changes, the card stops
  appearing. A test pins the prefix.
- **Timing.** Offering the switch before the turn releases the bridge could give HTTP 409, so the card waits for
  the release.
- **Placement.** A card that covers the take-back button could get in the way of revoking control.
- **Hosts.** Check p620 first, then razer via p620. Work on p510 needs the owner's OK.

## Verification

- **O1.**
  - With `nixi_env`, feed `run_bridge()` a Guide refusal and check the page event. Use a generic status, a notice,
    and agent text containing the same phrase as negative controls.
  - In a `tests/*_fit.mjs` page test (headless Chromium with `--disable-gpu`), deliver two refusals in one turn.
    Check that one card appears in that conversation, with the explanation and both choices.
- **O2.** Dismiss the card. Check that trust still reads Guide, and that the page sent no trust command, no
  replay and no desktop grant request.
- **O3.**
  - Click the switch twice while the first request is pending, and check that only one `/mechanic` request went
    out.
  - Exercise a positive acknowledgement, a refusal, a busy response and an exit before confirmation. Check the
    visible result in each case, and that the blocked action never runs.
  - Python tests use `nixi_env`, never the real HOME.
- **O4.**
  - Before switching, the grant and take-back instructions are visible.
  - In `tests/mirror_fit.mjs`, exercise the offer with Mirror ownership off, pending and held by the agent.
    Switching trust alone must not change ownership.
  - Desk check on p620 after deploy: grant a test ai-mirror session, click "Take control back" in the companion,
    and confirm the agent loses control.
