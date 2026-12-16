---
status: approved
issue: 194
spec: spec/2026-12-16-194-offer-mechanic.md
coders:
  1: codex   # independent: server refusal-event mapping and bridge_trust tests pass on their own; small tricky protocol boundary → Codex
  2: agy     # independent: page refusal card and offer_mechanic_fit.mjs stub /api/ask SSE directly; owner asked for Codex and agy in parallel
  3: codex   # independent once step 2 lands: extends mirror_fit.mjs for Mirror ownership interaction with the card
tiers:
  1: "standard — new refusal-prefix detection on bridge status in run_bridge() plus unit tests for refusal negatives and bridge_trust error paths"
  2: "heavy — security/trust boundary: click handler is the new path from a Guide refusal to a /mechanic trust-elevation request, plus conversation offer card, one-card-per-turn deduplication, in-flight click guard, and headless Chromium fit test"
  3: "light — extends existing tests/mirror_fit.mjs with Mirror off/pending/agent checks against the offer card, under 40 lines"
reviewers:
  - codex (plan)    # agent-team plan reviewer: step 1 is standard and step 2 is heavy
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
  emits a `status` message whose text starts with `"Guide · not run: "` (current bridge lines 538, 548, 568). The bridge
  is not changed.
  - In `app/server.py:7896` (`run_bridge()`, status mapping at `7988-7989`), match that prefix ONLY when `ty == "status"`
    (never on `notice`, generic `status`, or agent `text`) and emit a distinct page event (`t="guide_refused"`).
- **The card.** In `app/static/index.html:4901` (`send()`), record the refusal for that turn.
  - Wait until the turn releases the bridge (after `readSSE` finishes and `busy = false` at line 4922) and cancellation /
    ignored handling completes (`4925-4926`), rendering **before** the `if (failed)` early return (`4934`) so `/mechanic`
    cannot hit a spurious HTTP 409 and a refusal on a failed turn is not lost; show **one** card in that conversation even
    if several actions were refused.
  - Mount the card in `#guideOffer` inside `#plate` (`app/static/index.html:1061`), reusing card controls (`hx`, `stageBtn`
    at `3857, 3896-3899`), placed so it never covers `#mirBar` / `#mirBarBtn` (`940`). Register `#guideOffer` in
    `sendRegion()` (`6284`, beside `plate` at `6308`) whenever visible and call `sendRegion(true)` on show and dismiss so
    both buttons accept native pointer input in click-through mode.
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
| O1 When Guide blocks a requested action, the user sees a card in that conversation explaining Mechanic and offering a switch | `tests/test_offer_mechanic.py` (prefix + negative controls) and `tests/offer_mechanic_fit.mjs` (two refusals → one card; refusal-then-error still shows card; absent before EOF; button centres in registered input regions) | pre-merge |
| O2 A user who dismisses the offer stays at Guide, and the blocked action stays unrun | `tests/offer_mechanic_fit.mjs`: zero trust requests before click; Stay at Guide closes card, trust remains Guide, zero `/mechanic`, replay, or grant requests | pre-merge |
| O3 A user who chooses the switch sees whether the bridge confirmed Mechanic, or why the change failed | `tests/offer_mechanic_fit.mjs` (double-click sends once; ack, refusal, 409 busy, exit-before-ack visible; no replay) and `tests/test_offer_mechanic.py` | pre-merge |
| O4 Before switching, the user sees how to take control back; when an agent has control, "Take control back" works from the companion | `tests/offer_mechanic_fit.mjs` + `tests/mirror_fit.mjs` via `test_mirror_fit.py` (off/pending/agent; switch does not alter Mirror; calm-mode `#mirBarBtn` non-overlap and reachability) + desk check on p620 after deploy | post-merge |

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
   - **Red run required (heavy step — record as `- 2 red:` in `## Evidence`):** write `tests/offer_mechanic_fit.mjs` and
     `tests/test_offer_mechanic_fit.py` first and run them red before editing `app/static/index.html`, modelled on
     `tests/camera_fit.mjs` and `tests/test_camera_fit.py` (`nixi_env`, headless Chromium with `--disable-gpu`):
     - (a) Deliver two `{"t":"guide_refused","text":"Guide · not run: bash"}` SSE events in one turn while holding the
       stream open briefly → assert the offer card is absent before EOF; after turn finishes, assert exactly one offer card
       appears in `#guideOffer` inside `#plate`, showing what Mechanic allows, desktop-control disclosure (ai-mirror grant
       dialog, Omarchy `--foreground` Nixi grant, switching gives neither, `"Take control back"`), and both buttons; assert
       zero trust (`/mechanic`) requests are sent upon receiving the refusal or displaying the card before either button is
       clicked; verify in click-through mode that both button centres fall inside a registered input region from
       `sendRegion()` while the offer is visible.
     - (b) Deliver `guide_refused` followed by a turn `error` (`failed = true`) → assert the offer card still renders after
       stream completion.
     - (c) Click `"Stay at Guide"` → card closes, trust stays Guide, zero `/mechanic`, replay, or grant requests sent.
     - (d) Click `"Switch to Mechanic"` twice while pending → only one `/mechanic` request sent.
     - (e) Exercise positive acknowledgement, refusal message, HTTP 409 busy response, and bridge exit before confirmation →
       card displays the outcome, refreshes trust state, and never replays the blocked action.
   - `app/static/index.html:4897-4943, 6284-6321`:
     - Track `let guideRefused = false;` per turn in `send()`; set `guideRefused = true` in `case 'guide_refused':`.
     - After `busy = false` (`4922`) and the cancellation / `ignored` early returns (`4925-4926`), **before** the
       `if (failed)` return (`4934`), if `guideRefused && !stopped && !ignored`, render one offer card in `#guideOffer`
       inside `#plate` (`1061`), reusing `hx` / `stageBtn` patterns (`3857, 3896-3899`), positioned so it never overlaps
       `#mirBar` (`940`).
     - Register `#guideOffer` in `sendRegion()` (`6284`, beside `plate` at `6308`) whenever visible and call
       `sendRegion(true)` when showing or dismissing the card.
     - Guard `"Switch to Mechanic"` with a `pending` boolean; POST `/api/ask` with `{ prompt: '/mechanic', you: '/mechanic' }`
       (matching existing `/mechanic` path at `4853` / `server.py:12689`), render the returned message or error on the card,
       and call `refresh()`.
   - Verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_offer_mechanic_fit.py`.
   Deps: none
   Traps:
   - Card must wait until after `readSSE` completes and the turn releases `ST.lock` (otherwise `/mechanic` gets HTTP 409),
     and must render before `if (failed)` (`4934`) so a failed turn after a refusal does not drop the offer.
   - Card must be registered in `sendRegion()` so click-through mode does not swallow button clicks.
   - Card must never cover `#mirBar` / `#mirBarBtn` (`index.html:940`).
   - Headless Chromium with `--disable-gpu` only; `nixi_env` home only.
   Skills: none

3. Mirror ownership interaction check (`tests/mirror_fit.mjs`):
   - Extend `tests/mirror_fit.mjs` (write cases first, show red if card overlaps or mutates Mirror):
     - Trigger the Guide refusal offer card with Mirror ownership `off`, `pending`, and `agent`, asserting `"Switch to Mechanic"`
       does not change `MIR.owner` in any of the three states.
     - In calm mode (`document.body.classList.contains('calm')`) with `agent` ownership—where `#mirBar` is actually displayed
       (`app/static/index.html:774`)—assert `#mirBarBtn` has non-zero size, the offer card does not overlap `#mirBarBtn`,
       and clicking `"Take control back"` still posts `/api/mirror/off` and revokes control.
   - Verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_mirror_fit.py`.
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

- Step 2: the offer card's helpers sit after `setYou()`, outside the `let lastTiming=` … `send(` slice that tests/test_request_timing.py runs in Node (CI's main job caught it).
- Step 2: the offer card is not drawn in bar, calm, hover or peek modes (CSS `display:none`), and only a drawn card keeps the caption open or takes Esc. The spec did not say what the card does there; in bar mode the buttons were clipped and in calm mode they were inert. The refusal stays in the answer, and the next refusal in normal view offers again.
- Step 3: the mirror_fit case waits up to 3 s for Mirror to read "off" after "Take control back", instead of a fixed 500 ms; GitHub's runner took longer (PR #202 CI, check 9 of 9 false while the revoke call itself had gone out).
- Step 2: Enter and Space on a focused offer button stop at the card, so the window's shortcuts (ask box, push-to-talk) no longer swallow them (Codex review on PR #202). tests/offer_mechanic_fit.mjs gains case (g); it failed before the change.

## Evidence

- 1: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_offer_mechanic.py` → 1/1 files passed (6 tests)
- 1 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_offer_mechanic.py` without the server.py change → 0/1 files passed, FAILED (failures=1)
- 2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_offer_mechanic_fit.py test_browser.py` → 2/2 files passed
- 2 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_offer_mechanic_fit.py` without the index.html change → 0/1 files passed; failed: test_offer_mechanic_fit.py
- 2 (review fixes): `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_offer_mechanic_fit.py test_mirror_fit.py test_browser.py` → 3/3 files passed (adds (f) bar/calm/hover/peek and the confirmed/failed colour in (e))
- 2 red (review fixes): `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_offer_mechanic_fit.py` with the first step-2 page → 0/1 files passed ((f) bar and (f) calm)
- 3: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_mirror_fit.py` → 1/1 files passed (off, pending, agent unchanged by Switch; calm agent bar not covered; Take control back revokes)
- full: `nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py --exclude test_accessories_fit.py --exclude test_new_character_fit.py` → 115/115 files passed
- fit: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_character_fit.py test_accessories_fit.py test_new_character_fit.py --deadline 1800` → 3/3 files passed
- 2 (Codex #202): `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_offer_mechanic_fit.py test_mirror_fit.py test_request_timing.py test_browser.py` → 4/4 files passed
- 2 red (Codex #202): `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_offer_mechanic_fit.py` without the keydown guard → 0/1 files passed ((g): Enter and Space reached the window)
- O1: tests/test_offer_mechanic.py
- O1: tests/offer_mechanic_fit.mjs
- O2: tests/offer_mechanic_fit.mjs
- O3: tests/offer_mechanic_fit.mjs
- O4: tests/mirror_fit.mjs

## Review triage

- codex-plan r1: 6 findings
- codex-plan r1 F1 step 2 leaves native button reachability unverified => fixed (plan: named `#guideOffer` container inside `#plate`, registered it in `sendRegion()` on show/dismiss, and added button-centre input-region checks in step 2)
- codex-plan r1 F2 step 2 can lose a genuine refusal on a failed turn => fixed (plan: moved card render after cancellation/ignored checks and before the `if (failed)` return, and added refusal-then-error and pre-EOF absence tests in step 2)
- codex-plan r1 F3 step 3 names wrong check and can pass with take-back button hidden => fixed (plan: switched step 3 check to `test_mirror_fit.py` and added calm-mode `agent`-ownership overlap and reachability assertions for `#mirBarBtn`)
- codex-plan r1 F4 post-merge copies uncommitted theme into p620 worktree => rejected: the owner's live theme is deliberately uncommitted in `~/.config/nixos`; without the copy a deploy changes the theme (standing deploy rule)
- codex-plan r1 F5 step 2 tier understates trust boundary => fixed (plan: raised step 2 tier to `heavy`, required `- 2 red:` evidence, and added zero-trust-requests-before-click assertion)
- codex-plan r1 F6 stale bridge line references => fixed (plan: updated bridge lines to 538, 548, 568)
- claude-diff r1: 7 findings
- claude-diff r1 F1 [blocker] in bar (notch) mode the card's buttons are likely clipped while their input region still swallows clicks => fixed (index.html: not drawn in bar mode; test (f); deviation recorded)
- claude-diff r1 F2 in calm mode the card shows buttons that do nothing => fixed (index.html: not drawn in calm, hover or peek; test (f))
- claude-diff r1 F3 a notification turning the caption off leaves an invisible open card that takes Esc => fixed (index.html: Esc and the caption timer use guideOfferVisible())
- claude-diff r1 F4 evidence lines were pasted into step 2's text => fixed (moved under ## Evidence)
- claude-diff r1 F5 test (e) checks only the result text, not its confirmed/failed colour => fixed (offer_mechanic_fit.mjs: okShown checked per outcome)
- claude-diff r1 F6 "Stay at Guide" still reads that way after a confirmed switch => rejected: the button only closes the card, and the confirmed result above it says the trust level; renaming it is copy polish beyond the spec
- claude-diff r1 F7 no automated check for Esc or outside clicks => rejected: the plan lists no such check; Esc now follows the same guideOfferVisible() the tests cover
- codex-pr r1: 1 finding
- codex-pr r1 F1 Enter and Space on a focused offer button reach the window's shortcuts, so the keyboard cannot choose => fixed (keydown/keyup guard on #guideOffer, test case (g))
