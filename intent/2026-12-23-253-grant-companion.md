---
status: approved
issue: 253
author: olafkfreund
---

# Intent: Grant card, one bridge reader and stop_all in the companion (A4 companion half)

Source: the approved A4 spec (issue #251), section 5 (companion half), with
section 7 for the bridge contract. A4 is issue #251; #249 and PR 269 are the
Omarchy backend it builds on. The intent fixes the scope and the settled
choices below; the spec that follows owns the how and works out the heavy
parts. Docs outside the trust text (README, SECURITY.md, flake assertions)
belong to A4's plan step 8 in nixi-nixarchy, not to this repo.

## Problem

The Omarchy bridge (A4, issue #251) will ask the person before an agent
acts on the real screen or in its own desktop, and will take a Stop. The
companion (`app/server.py`, `app/static/index.html`) cannot take part yet:

- Nothing reads the bridge's stdout between turns. Five separate
  `for line in p.stdout` loops (`Bridge.start`, `run_bridge`, `bridge_trust`,
  `bridge_desktop_agents`, `bridge_remember`) each run only while a caller is
  active. An idle `grants` event, a `grant_request` outside a turn and the
  `stop` ack have no reader. Mid-turn, `run_bridge` drops `grant_request`,
  `grant_request_end`, `grants` and the stop ack, so a grant card would never
  open.
- There is no grant card and no route that sends the person's answer back.
- Stop is not one action. `/api/mirror/off`, the voice "off" phrase, the menu
  entry, the mark and bar clicks, `/api/stop` and the window `cancel` each
  stop a different part. The window `cancel` only reaches the page, so a busy
  page can drop it.
- The control indicator knows only ai-mirror (watch or agent). It does not
  show an agent working in its own desktop or a pending grant request.
- The trust text (`index.html:3823`) still describes the old behaviour.

## Proposed outcome

- **O1.** The companion starts the bridge with `NIXI_GRANT_CARD=1`, keeps
  `ready.grants` and shows it as `grants` in `state_info`. `ready` capability
  fields are stored beside `grants` (#195 adds more). Against a bridge with no
  `ready.grants`, Stop sends today's `cancel` and the page shows only the
  ai-mirror mark; the Stop button stays. In that case the grant and bridge
  parts are skipped, not failed.
- **O2.** One reader thread owns the bridge's stdout from `ready` to exit. It
  handles `grant_request`, `grant_request_end`, `grants` and the stop ack
  itself, and hands turn events and acks to `run_bridge`, `bridge_trust`,
  `bridge_desktop_agents` and `bridge_remember` through a queue. An idle
  `grants` event and a `grant_request` with no turn running reach the page.
  Grant state clears on EOF, `fatal` and `BRIDGE.close()`. The spec pins:
  each reader and queue is bound to its own `proc`, so a retired reader never
  clears a newer process's grant state; the queue gets an EOF/`fatal`
  sentinel so a blocked turn ends after a kill; acks route by `of` plus `id`;
  the 10 s `p.kill` timers in the three ack-wait helpers become queue
  timeouts of the same bound. The dispatch is a stable table: `grant_request`,
  `grant_request_end`, `grants`, `ack`, plus the hooks #195 needs
  (`signin_request`, `signin_end`, `desk_state` handled where `grant_request`
  is, and a generic `ack` keyed by `of` and `id`, e.g. `desk_show`/`desk_hide`).
  An `ack` `ok:false` reason is shown as-is.
- **O3.** A `grant_request` opens a card that names the scope in plain words
  ("let the agent use its own desktop" or "let the agent control your
  screen"), the agent, and its lifetime ("until this task ends" or "this
  conversation"). `grant_request_end` and Stop close it. The card is a
  distinct `grant` bus event, not an `approve` event, because `approve` carries
  `say=` and the card must never be spoken. This half builds the `hold`/`quiet`
  path for it: while `held_reason()` is set (dnd, locked, fullscreen, meeting,
  call) the card is marked only, with no pop-up and no speech, and shows when
  the hold ends (`quietNow`); "hidden" (`Wake.asleep`) is not in
  `held_reason()`, so the spec handles it explicitly. The bridge's 30 s expiry
  ends it. #195 reuses this path for sign-in. The broker allows one pending
  request per scope, so two can be pending: cards, `/api/grant` and
  `grant_request_end` are keyed by id, not by the single-scope `pending` of
  the `grants` event. `scope` is allowlisted (`foreground` or
  `agent-desktop`); an unknown scope gets no Allow button. `agent` is capped
  and written with `textContent`. The page line in `mirSet`'s pending branch
  (`index.html:3552`, "answer in ai-mirror's dialog") is wrong for a grant
  request and changes too.
- **O4.** `POST /api/grant {id, answer}` sends `{type:"grant", id, answer}` to
  the bridge. Allow needs a real click key; Deny is always accepted; an
  unknown or old id is refused. The route is not in `TOOL_PATHS`, no voice
  route reaches it, and `quick.py` gets no grant phrase. A test pins that.
- **O5.** One `stop_all()` serves every Stop entry point: `/api/mirror/off`,
  the voice off phrase, the menu entry, the mark and bar-button clicks, the new
  Stop button in the ai-mirror Settings row, and the window `cancel` (now
  server-side). It runs `Mirror.revoke()` in parallel with the bridge `stop`,
  waits up to 3 s for the ack (the bridge's own 2 s stop budget plus a 1 s margin), and on no ack kills the bridge's process group
  (the next prompt starts a fresh bridge). It also cancels approvals and
  closes the grant and sign-in cards. It reports failed parts by name and
  points to Super+Shift+Esc; "Control is back with you." is said only when all
  parts are ok. "All parts ok" is computed from `parts` and `forced`, not the
  top-level `ok`: a known part (`grants`, `calls`, `browser`, `turn`) that is
  missing or false counts as failed, `forced` above 0 names the forced kill as
  a failed part with the Super+Shift+Esc hint, and unknown extra parts
  (`parts.desk` from #195) are tolerated and reported by name when false.
  Concurrency rules the spec must pin: `stop_all` never takes `ST.lock` (a turn
  holds it, as do `bridge_trust`, `bridge_desktop_agents`, `bridge_remember`
  while they wait for acks); it never calls `BRIDGE.start()` when no bridge is
  running (Stop works with no session); the `killpg` fallback retires the proc
  as `Bridge.close()` does (`proc=None`, `APPROVALS.cancel_all`, state clear)
  and uses SIGKILL, since a bridge that never acked likely ignores SIGTERM.
  The window `cancel` is server-side by the window process POSTing to the
  server with its window token (the spec names the route) while the page
  `cancel` handler (`agentStop()` and `interrupt()`) still runs. The entry
  points also include `/api/stop` and `stop_proc()` (sets `ST.stopped`, kills
  the camera process, sends `cancel`) and `/api/say`; the spec says whether
  `stop_all` calls `stop_proc` for the "turn cancelled" part and reconciles the
  set with A4 section 5's route list.
- **O6.** The control indicator shows one state: `screen`, `agentdesk`,
  `pending` or `watch`, per A4 section 5, with the texts "An agent is
  controlling your screen through Nixi's tools: click to stop", "An agent is
  working in its own desktop" and "An agent is asking to use the desktop".
  `agentdesk` counts as a non-empty kind everywhere `mirKind()` is read.
  Ranking: `screen` over `agentdesk` over `pending` over `watch`; when
  ai-mirror's owner is `pending` and `agentdesk` is true, `agentdesk` wins. The
  combined state is a pure function of the `grants` and `mirror` events, so
  #195's separate sign-in flag layers on it. The mood lines
  (`index.html:2689-2690`) change too, per A4 section 5.
- **O7.** The trust text (`index.html:3823`) drops "a later" and states the
  section 7 caveat. README, SECURITY.md and the `keys.cancel` flake assertions
  live in nixi-nixarchy and are owned by A4's plan step 8; this repo does not
  edit them.
- **O8.** Tests prove O1 to O7 with the `nixi_env` pattern (temp HOME plus its
  own `XDG_RUNTIME_DIR`), including a fake bridge with real pipes for the
  idle-time reader and the no-ack fallback. Each check has a stated red: the
  `/api/grant` check runs with the route present against a `TOOL_TOKEN`
  request, a missing or wrong `X-Nixi-Click` on Allow, a voice phrase and an
  unknown id, and against a mutant that drops `click_ok`. A fake bridge that
  spawns a grandchild in the same process group proves `killpg` locally.
  Also: wording tests that no string claims more than brokered tools; a
  headless `--disable-gpu` preview of the three marks; `ready` without
  `grants:true` leads to `cancel` and only the ai-mirror mark; a bridge exit
  clears the grant half; two back-to-back `stop` messages route their acks by
  id.

## Affected users and systems

- `app/server.py`: `Bridge`, `run_bridge`, `bridge_trust`,
  `bridge_desktop_agents`, `bridge_remember`, a new `Grants` class beside
  `Approvals`, `Mirror.publish` and `snapshot`, `state_info`, `/api/grant`,
  `/api/mirror/off`, `/api/say` mirror-off branch, a new `stop_all()`.
- `app/quick.py` (off phrase), `app/window.py` (`cancel`).
- `app/static/index.html`: grant card, `MIR`, `mirKind`, `MIR_TXT`, `mirSet`,
  `mirRevoke`, the menu, the Settings row, the trust text.
- `README.md`, `SECURITY.md`, tests under `tests/`.
- The person at the keyboard (they are the only one who can grant), the
  agents using Nixi's tools, and issue 195, whose later halves depend on the
  single reader and on the `grants`, `stop` and `ack` names.

## Constraints

- Only a click grants. No voice, no key press, no tool path may answer Allow.
- Stop is never gated by trust level or session. Stop works with no turn
  running.
- Compatible with an old bridge: without `ready.grants` nothing new is shown
  and Stop sends `cancel`. Unknown events stay ignored.
- Names follow A4's bridge: `grant_request`, `grant_request_end`, `grants`,
  `ready.grants`, `ack of stop` with `parts` and `forced`. If A4's plan renames
  anything, this follows.
- Order: A4's bridge half merges first, or this work is tested against a
  fake bridge until it does.
- Tests must not import the server under the real HOME or XDG_RUNTIME_DIR.
  Page previews use headless `--disable-gpu` Chromium only.
- p620 desk checks only confirm the real orphan case (the fake bridge proves
  `killpg` locally); they need the owner's OK before any build or deploy.
- The plan's steps are expected to grade heavy (the reader, the grant card and
  route, `stop_all`), so heavy path: this intent, then a spec, then a plan.

## Settled questions

1. `forced`: show it. A4's plan Post-merge item 1 requires the companion to
   name a forced kill (`forced` above 0) as a failed part with the
   Super+Shift+Esc hint.
2. Grant card: a distinct `grant` event, not `approve`-shaped (`approve`
   carries `say=`; the card is never spoken).
3. `stop_all` tolerates unknown `parts` keys and reports any false one by name.
4. A4's emit shapes are in its approved spec section 1 and plan Decisions:
   `grant_request {id,scope,agent}`, `grant_request_end {id}`,
   `grants {agentDesktop,foreground,pending}`, `ack {of:"stop",id,ok,parts,forced}`,
   stdin `{type:"grant",id,answer}` and `{type:"stop",id}`. This intent's names
   match them; if A4 renames anything, this follows.
