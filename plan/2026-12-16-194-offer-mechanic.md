---
status: draft
issue: 194
spec: spec/2026-12-16-194-offer-mechanic.md
coders:
  1: codex   # independent: server refusal-event mapping and bridge_trust tests pass on their own; small tricky protocol boundary → Codex
  2: agy     # independent: page refusal card and offer_mechanic_fit.mjs stub /api/ask SSE directly; owner asked for Codex and agy in parallel
  3: codex   # independent once step 2 lands: extends mirror_fit.mjs for Mirror ownership interaction with the card
tiers:
  1: "standard — new refusal-prefix detection on bridge status in run_bridge() plus unit tests for refusal negatives and bridge_trust error paths"
  2: "standard — new conversation offer card in send(), one-card-per-turn deduplication, in-flight click guard, and new headless Chromium fit test"
  3: "light — extends existing tests/mirror_fit.mjs with Mirror off/pending/agent checks against the offer card, under 40 lines"
reviewers:
  - codex (plan)    # agent-team plan reviewer: steps 1 and 2 are standard
  - claude (diff)   # agent-team diff reviewer: Codex and agy implement, so a fresh Claude reviews the diff
files:
  - plan/2026-12-16-194-offer-mechanic.md
  - app/server.py
  - app/static/index.html
  - tests/test_offer_mechanic.py
  - tests/offer_mechanic_fit.mjs
  - tests/test_offer_mechanic_fit.py
  - tests/mirror_fit.mjs
dependencies: []
---

# Plan: Offer Mechanic after Guide blocks an action

The approved spec, made self-contained:

- **Trigger: bridge refusal only.** At Guide (or when trust switches to Guide mid-check), `nixi-nixarchy/bridge/bridge.js`
  emits a `status` message whose text starts with `"Guide · not run: "` (current bridge lines 590, 600, 620). The bridge
  is not changed.
  - In `app/server.py:7896` (`run_bridge()`, status mapping at `7988-7989`), match that prefix ONLY when `ty == "status"`
    (never on `notice`, generic `status`, or agent `text`) and emit a distinct page event (`t="guide_refused"`).
- **The card.** In `app/static/index.html:4901` (`send()`), record the refusal for that turn.
  - Wait until the turn releases the bridge (after `readSSE` finishes and `busy = false` at line 4922) so `/mechanic`
    cannot hit a spurious HTTP 409; show **one** card in that conversation even if several actions were refused.
  - Reuse card controls (`hx`, `stageBtn` at `3857, 3896-3899`), placed so it never covers `#mirBar` / `#mirBarBtn` (`940`).
  - Copy explains: the action was blocked; Mechanic can run requested commands with approval (including an approval the
    user chose earlier to remember).
  - **Desktop control disclosure** (visible before either button): the user decides who controls the desktop; an
    ai-mirror session needs its own grant dialog; a later Omarchy `--foreground` session needs a Nixi grant; switching
    trust gives neither grant; names the companion's `"Take control back"` button.
  - Buttons: `"Switch to Mechanic"` and `"Stay at Guide"`. Dismissing closes the offer; neither choice retries the
    blocked action.
- **The switch.** Only a user click on `"Switch to Mechanic"` sends the existing `/mechanic` command
  (`app/server.py:12689-12697` → `bridge_trust()` under `ST.lock`).
  - Ignore repeat clicks while the request is pending.
  - Show the outcome on the card: acknowledgement, refusal, busy (HTTP 409), or bridge exit before confirmation
    (`app/server.py:11088-11111`).
  - Refresh trust from companion state (`refresh()`).
  - Desktop ownership stays tied to `Mirror.snapshot()` (`app/server.py:11585`); `#mirBarBtn` (`940`) keeps calling
    `mirRevoke()` (`3492-3497`). No new endpoint or dependency.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 When Guide blocks a requested action, the user sees a card in that conversation explaining Mechanic and offering a switch | `tests/test_offer_mechanic.py` (prefix + negative controls) and `tests/offer_mechanic_fit.mjs` (two refusals → one card) | pre-merge |
| O2 A user who dismisses the offer stays at Guide, and the blocked action stays unrun | `tests/offer_mechanic_fit.mjs`: Stay at Guide closes card, trust remains Guide, zero `/mechanic`, replay, or grant requests | pre-merge |
| O3 A user who chooses the switch sees whether the bridge confirmed Mechanic, or why the change failed | `tests/offer_mechanic_fit.mjs` (double-click sends once; ack, refusal, 409 busy, exit-before-ack visible; no replay) and `tests/test_offer_mechanic.py` | pre-merge |
| O4 Before switching, the user sees how to take control back; when an agent has control, "Take control back" works from the companion | `tests/offer_mechanic_fit.mjs` + `tests/mirror_fit.mjs` (off/pending/agent; switch does not alter Mirror) + desk check on p620 after deploy | post-merge |

## Steps

1. Server refusal event mapping and Python unit tests (`app/server.py`, `tests/test_offer_mechanic.py`):
   - Write `tests/test_offer_mechanic.py` first (show it red), using `nixi_env` (never the real HOME):
     - Feed `run_bridge()` a bridge `status` whose text starts with `"Guide · not run: "` → assert `t="guide_refused"` is emitted.
     - Negative controls: a bridge `notice` with `"Guide · not run: ..."`, a generic `status` (`"Thinking…"`), and agent `text` containing `"Guide · not run: ..."` → assert zero `guide_refused` events.
     - Exercise `bridge_trust("mechanic")` and the `/mechanic` handler for positive ack, failure ack, busy `ST.lock` (HTTP 409), and bridge EOF/fatal before ack.
   - `app/server.py:7988-7989`: split `elif ty in ("notice", "status"):` so that when `ty == "status"` and
     `str(o.get("text") or "").startswith("Guide · not run: ")`, emit `emit(t="guide_refused", text=...)` (in addition to
     or alongside `status` as appropriate without duplicating user noise).
   - Verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_offer_mechanic.py`.
   Deps: none
   Traps:
   - Never match the prefix on `notice`, `text`, or non-status bridge messages.
   - Tests must use `nixi_env`, never the real HOME.
   Skills: none

2. Conversation offer card and browser fit test (`app/static/index.html`, `tests/offer_mechanic_fit.mjs`, `tests/test_offer_mechanic_fit.py`):
   - Write `tests/offer_mechanic_fit.mjs` and `tests/test_offer_mechanic_fit.py` first (show them red), modelled on
     `tests/camera_fit.mjs` and `tests/test_camera_fit.py` (`nixi_env`, headless Chromium with `--disable-gpu`):
     - (a) Deliver two `{"t":"guide_refused","text":"Guide · not run: bash"}` SSE events in one turn → after turn finishes,
       exactly one offer card appears in the conversation, showing what Mechanic allows, desktop-control disclosure
       (ai-mirror grant dialog, Omarchy `--foreground` Nixi grant, switching gives neither, `"Take control back"`), and both buttons.
     - (b) Click `"Stay at Guide"` → card closes, trust stays Guide, zero `/mechanic`, replay, or grant requests sent.
     - (c) Click `"Switch to Mechanic"` twice while pending → only one `/mechanic` request sent.
     - (d) Exercise positive acknowledgement, refusal message, HTTP 409 busy response, and bridge exit before confirmation →
       card displays the outcome, refreshes trust state, and never replays the blocked action.
   - `app/static/index.html:4897-4943`:
     - Track `let guideRefused = false;` per turn in `send()`; set `guideRefused = true` in `case 'guide_refused':`.
     - After `busy = false` (`4922`) and `refresh()`, if `guideRefused && !stopped && !ignored`, render one offer card
       reusing `hx` / `stageBtn` patterns (`3857, 3896-3899`), positioned so it never overlaps `#mirBar` (`940`).
     - Guard `"Switch to Mechanic"` with a `pending` boolean; POST `/api/ask` with `{ prompt: '/mechanic', you: '/mechanic' }`
       (matching existing `/mechanic` path at `4853` / `server.py:12689`), render the returned message or error on the card,
       and call `refresh()`.
   - Verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_offer_mechanic_fit.py`.
   Deps: none
   Traps:
   - Card must wait until after `readSSE` completes and the turn releases `ST.lock` (otherwise `/mechanic` gets HTTP 409).
   - Card must never cover `#mirBar` / `#mirBarBtn` (`index.html:940`).
   - Headless Chromium with `--disable-gpu` only; `nixi_env` home only.
   Skills: none

3. Mirror ownership interaction check (`tests/mirror_fit.mjs`):
   - Extend `tests/mirror_fit.mjs` (write cases first, show red if card overlaps or mutates Mirror):
     - Trigger the Guide refusal offer card with Mirror ownership `off`, `pending`, and `agent`.
     - Assert `"Switch to Mechanic"` does not change `MIR.owner`, the card does not overlap `#mirBarBtn`, and clicking
       `"Take control back"` still posts `/api/mirror/off` and revokes control.
   - Verify by running `tests/mirror_fit.mjs` against a `nixi_env` server and headless Chromium with `--disable-gpu`
     (plus `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_mirror.py`).
   Deps: 2
   Traps:
   - Headless Chromium with `--disable-gpu` only; `nixi_env` home only.
   Skills: none

## Post-merge

1. Bump `nixi-companion` in `nixos_config` to the merge commit, open PR, wait for CI, merge.
2. Deploy p620 from a clean worktree (copy the uncommitted `~/.config/nixos` `nixarchy-theme.nix` in). Announce on the agent bus before and after.
3. Desk check on p620 (**O4**):
   - In Guide mode, trigger a refused action and confirm the card appears with desktop-control instructions.
   - Grant a test `ai-mirror` session, click `"Take control back"` in the companion, and confirm the agent loses control.
4. Tick O4 on #194's issue checklist and close #194. razer follows via p620; p510 needs the owner's OK.

## Tests

- Single files as listed in each step.
- CI's main job:
  `nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py --exclude test_accessories_fit.py --exclude test_new_character_fit.py`.
- CI's second job runs the three excluded browser tests with `--deadline 1800`.

## Rollback

- Revert the merge commit in `nixoarchy-snowflake`.
- Revert the `nixi-companion` bump in `nixos_config`.
- `nixi-nixarchy` bridge and `ai-mirror` control revocation are untouched throughout.

## Deviations

None yet.

## Evidence

## Review triage
