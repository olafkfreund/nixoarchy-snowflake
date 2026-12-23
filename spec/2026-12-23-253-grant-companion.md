---
status: approved
issue: 253
intent: intent/2026-12-23-253-grant-companion.md
---

# Spec: Grant card, one bridge reader and stop_all in the companion (A4 companion half)

Binding sources: the approved intent; A4's approved spec section 5 and section 7 and its approved plan
(`nixi-nixarchy-251`: `spec/2026-12-23-251-grant-broker.md`, `plan/2026-12-23-251-grant-broker.md`);
A4's committed `bridge/grant-broker.js` (emits `grants {agentDesktop, foreground, pending}`,
`grant_request {id, scope}` (no `agent` field today), `grant_request_end {id}`); and #195's approved spec section 1 (the hooks it needs from
this half). Line numbers are from this worktree at `031c57c`.

## Design

### 0. Names this half depends on (from A4; if A4 renames one, this follows)

| Direction | Message | Shape |
|---|---|---|
| bridge to us | `ready` | gains `grants: true` (and later `signin`, #195) |
| bridge to us | `grant_request` | `{id, scope, agent?}`; `scope` is `foreground` or `agent-desktop`; `agent` is optional (A4's committed broker does not send it; A4's spec text does) and an empty or missing one shows as "An agent" |
| bridge to us | `grant_request_end` | `{id}` |
| bridge to us | `grants` | `{agentDesktop, foreground, pending}`; `pending` is a scope or `null` |
| bridge to us | `ack` | `{of, id?, ok, ...}`; for stop `{of:"stop", id, ok, parts:{grants,calls,browser,turn,...}, forced}` |
| us to bridge | `grant` | `{type:"grant", id, answer}` with `answer` `"allow"` or `"deny"` |
| us to bridge | `stop` | `{type:"stop", id}` |

A4's plan says only `answer` without its values (the broker's `answer(id, allow)` takes a boolean). This half sends
the strings `"allow"` and `"deny"`; the plan step that adds the stdin handler must read those, or A4's plan names
other values and this follows. It is the one open pin and is carried to the plan as a first-step check against A4's
merged `bridge.js`.

### 1. One reader, `Bridge` in `app/server.py:8206`

**Where it starts.** `Bridge.start()` (`:8233`) keeps its pre-`ready` loop (`:8251`): nothing else can be reading
yet. The moment it parses `ready` it stores the capabilities and starts one daemon thread, `Bridge._read(p)`, for
that `proc`, then returns. The thread owns `p.stdout` until EOF. No other code touches `p.stdout` after this
change: the five loops (`Bridge.start` only until `ready`, `run_bridge` `:8687`, `bridge_trust` `:12278`,
`bridge_desktop_agents` `:12312`, `bridge_remember` `:12348`) are rewritten as below.

**Capabilities.** Per process, never global: `start()` sets `p.caps`, a dict with one strict bool per name in
`READY_CAPS = ("grants",)` (`o.get(name) is True`), on the process object before the reader starts. There is no
`Bridge.caps`. Every reader of a capability (`on_grants`, `on_request`, `stop_all`, `state_info`) takes `p` once and
reads `p.caps` only, so a restart between two reads can never judge a retired process by a newer bridge's caps. #195
adds `"signin"` to the tuple and nothing else. A bridge without `ready.grants` is `p.caps["grants"] == False`, which
is the whole old-bridge path (section 4). `state_info()` (`:12808`) gets `"grants": BRIDGED and BRIDGE.alive() and
BRIDGE.proc.caps.get("grants") is True` (from one read of `BRIDGE.proc`).

**Per-process state.** `start()` gives each process `p.caps`, `p.q = queue.Queue()` (turn events) and `p.waiters = {}`
guarded by `p.wlock`. The reader, its queue and its waiters are bound to that `p`; nothing global is written by a
retired reader except through a `p`-checked call (below). This is the answer to "a retired reader never clears a newer
process's state".

**Logging.** Everything this half logs to stderr (a late `stop` ack, a handler exception, a failed window POST) carries
only the event type, the scope or the part name, and a fixed string. It never carries `agent`, `reason`, `message`,
`text`, a window title or `repr(o)` (the `ack` `message` of `desk_show`/`desk_hide` can hold window titles). An
exception is logged as its class name only.

**The table.** One module dict, `BRIDGE_EVENTS = {}`, next to `BRIDGE` (`:8322`), maps an event `type` to
`fn(p, o)`. This half registers `grant_request`, `grant_request_end` and `grants` (the `Grants` methods, section 2).
`ack` is handled by the reader itself. #195 registers `signin_request`, `signin_end` and `desk_state` by adding
dict entries; it never touches the reader. A second list, `BRIDGE_GONE = []`, holds `fn(p)` callbacks run when a
process ends; this half appends `Grants.gone`, #195 appends its flag clear.

**What the reader does with a line** (parse failure or a non-dict: skip, as today):
1. `fatal`: put it on `p.q` and wake every waiter with it (so a blocked turn or helper ends), then call
   `BRIDGE_GONE`; keep reading to EOF.
2. `ack`: look up `p.waiters[(o["of"], o.get("id"))]`, then `p.waiters[(o["of"], None)]`. A hit puts the dict on that
   waiter's queue and removes it. A miss: an ack of `stop` is dropped (logged to stderr: a late ack must never reach
   a turn), any other ack goes to `p.q` (today's `steer` ack stays a turn event, unchanged).
3. a type in `BRIDGE_EVENTS`: call it (inside `try/except`, logged by class name only; a bad payload never stops the
   reader), and do not put it on `p.q`. A handler runs on the reader thread, so it must not block: it stores its state
   and returns (`Grants.on_request` defers anything slow, section 2).
4. anything else (`text`, `tool`, `permission`, `done`, `settings`, ...): `p.q.put(o)`. Unknown types stay ignored by
   the consumers, as today.

**EOF.** The `finally` in `_read` runs each step in its own `try/except` (class name logged), so one raising step
never skips a later one. Order: first the two steps a blocked caller needs, wake all waiters with `None` and
`p.q.put(None)` (the sentinel); then each `BRIDGE_GONE` callback, each in its own `try/except` (`Grants.gone` publishes
and #195 appends its own); last `BRIDGE.close(only=p)`. `close()` gains an optional `only` argument whose check is its
**first statement**, before `APPROVALS.cancel_all()` and before the lock: when set and `self.proc is not only` it
returns at once, so a retired process's EOF neither retires a newer one nor cancels its approval cards. `close()`
itself (`:8291`) also calls the `BRIDGE_GONE` callbacks and `APPROVALS.cancel_all()` as today. `run_bridge`'s own
`BRIDGE.close()` calls (the sentinel and `fatal` paths, `:8743`, `:8751`) become `BRIDGE.close(only=p)` too.

**Consumers.**
- `run_bridge` replaces `for line in p.stdout` with `while True: o = p.q.get()`. `None` is the old "loop ended"
  branch (`:8747`: `stopped` or "The nixi bridge exited." then `BRIDGE.close()`). The body is otherwise unchanged
  (the `json.loads` and `isinstance(o, dict)` guard go). A `fatal` is handled where it is today.
- The three ack helpers share one new method, `Bridge.ask_ack(p, of, msg, timeout=10, id=None)`: register the
  waiter `(of, id)` under `p.wlock` before sending, start `BRIDGE.send(msg)` on a short-lived daemon thread, then
  `w.get(timeout)`. The write is on that thread because `Bridge.send` writes to the bridge's stdin while holding
  `BRIDGE.lock` (`:8278`); a hung bridge with a full stdin pipe (about 64 KB, for example after a prompt with images)
  blocks the write, and the old 10 s `p.kill` timers covered exactly that. The timeout therefore starts before the
  write, never after it. It returns the ack dict, or `None` on a `fatal`, EOF, a refused send (`send` returned False
  because `p` is retired: returned at once, no wait) or a timeout. On `queue.Empty` it removes its own waiter
  (`p.waiters.pop`, so a late ack is dropped by the reader, not queued) and calls `Bridge.kill_group(p)` (below),
  never a leader-only `p.kill()`: killing the group breaks the pipe, which releases a blocked write and the lock, and
  the reader's EOF then retires the process. The 10 s `p.kill` timers go. The callers keep their messages:
  `bridge_trust` "The nixi bridge stopped before it confirmed the trust level.", `bridge_desktop_agents` its 502
  message, `bridge_remember` "The nixi bridge stopped before it saved that.".
- `Bridge.kill_group(p)`: `os.killpg(p.pid, signal.SIGKILL)` (the bridge leads its own group, `start_new_session=True`
  `:8239`, so the pgid is `p.pid`; SIGKILL because a bridge that never answered likely ignores SIGTERM), swallowing
  `ProcessLookupError`, then `BRIDGE.close(only=p)`. It runs without `BRIDGE.lock`. Its only guard is
  `p.returncode is None`: the leader is not yet reaped by anyone, which holds because every caller signals the group
  **before** any leader-only kill and before any `poll()` that could reap it. It does not test `BRIDGE.proc is p` or
  `p.poll()`: a reader that retired `BRIDGE.proc` first, or a `poll()` that reaped a dead leader, must not let the
  grandchildren in the group survive. The guard skips only a leader that died on its own and was already reaped; its
  group is then not signalled (a reaped pgid may be reused, so signalling it is the worse risk; accepted).
- Because acks now route by key and not by who happens to be reading, `ST.lock` is no longer what makes an ack
  reachable. The three helpers still hold it for their other reasons (unchanged).

An idle `grants` event, a `grant_request` outside a turn and a late `stop` ack now have a reader.

### 2. `Grants`, beside `Approvals` (`:1360`)

```
class Grants:
    state   = {"agentDesktop": False, "foreground": False, "pending": None}
    cards   = {}          # id -> {"scope", "agent", "proc"}
    lock    = threading.Lock()
```

- `on_grants(p, o)`: ignored unless `p.caps["grants"] is True` and `p is BRIDGE.proc`. Two bools and a `pending` that is a
  member of `SCOPES = ("agent-desktop", "foreground")` or `None` (anything else becomes `None`). Publishes
  `BUS.pub(t="grants", **state)` when it changed.
- `on_request(p, o)`: same guard. `id` must match `^[A-Za-z0-9_-]{1,64}$`, else dropped. `scope` is kept if in
  `SCOPES`, otherwise stored as `"unknown"` (the card then has no Allow). `agent` is `str(o.get("agent") or "")` with
  anything outside `[\w .@+-]` removed and cut to 40, and `"An agent"` when that leaves it empty (A4's committed
  broker sends no `agent`). A second request with a known id replaces nothing (no
  duplicate card). The card is keyed by id, so two pending requests (one per scope) are two cards. The reader thread
  only stores the card (`cards[id]`, under `Grants.lock`) and starts a daemon thread that computes `card_hold()` and
  then, if `cards` still holds that id, publishes
  `BUS.pub(t="grant", id, scope, agent, life, allow=scope != "unknown", **card_hold())`, where `life` is
  `"task"` for `foreground` and `"chat"` for `agent-desktop` (the page owns the words). The hold check is off the
  reader because `held_reason()` can query Hyprland through `Desk` (`Desk.locked()`, `Desk.fullscreen_now()`) and a
  blocked query would delay every ack behind it. A `grant_request_end` that lands first pops the card, so the
  thread publishes nothing.
- `card_hold()` is a module function #195 reuses for sign-in (also from a worker thread, never the reader). It returns `{"quiet": True, "hold": reason}` when
  `held_reason()` (`:2310`) is set. `Wake.asleep` is not in `held_reason()` (it is how `agent_say_ready` `:2301`
  gets `hidden`), so `card_hold()` adds `{"quiet": True, "hold": "hidden"}` for it, explicitly. It returns `{}`
  otherwise. Held means: mark only, no pop-up, no speech.
- `on_end(p, o)`: pops the card if present and publishes `BUS.pub(t="grant_done", id, why="end")`. Unknown id: no-op.
- `answer(gid, ans)`: pops the card (so a second click on the same id is refused) and sends
  `ForProc({"type": "grant", "id": gid, "answer": ans})` with `.proc` set to the card's `proc`
  (`Bridge.send` `:8278` then writes only to that live process). It returns `"sent"` when `send` returned True,
  `"lost"` when it returned False or None (the process is retired or the write failed: nothing was granted), and
  `"gone"` for an unknown id. It publishes `grant_done` with `why="answered"` only for `"sent"` and `why="lost"` for
  `"lost"`. The page says "okay!" only for `"sent"`.
- `close_cards(why)`: pops every card and publishes a `grant_done` for each (Stop, EOF).
- `gone(p)` (in `BRIDGE_GONE`): only when `p` is the proc the state belongs to (`self.owner is p`; `owner` is set by
  `on_grants`/`on_request`), reset `state` to all-false/`None`, `close_cards("bridge")`, publish `grants`. A
  retired reader whose `p` is not the owner changes nothing.
- `snapshot()` returns a copy of `state`; the SSE connect (`:13995`, beside `emit(t="mirror", ...)`) also emits
  `t="grants"` and one `t="grant"` per open card (re-evaluating `card_hold()`), so a reloaded or late page sees them.

`Grants` never speaks and never calls `Speaker`. The `grant` event has no `say` field.

### 3. `/api/grant` (O4), in the full-token block of `do_POST` (`:13044` on)

```
if p == "/api/grant":
    b = json.loads(self._body() or b"{}")
    gid, ans = b.get("id"), b.get("answer")
    if not isinstance(gid, str) or ans not in ("allow", "deny"): 400
    if ans == "allow" and not click_ok(self.headers.get("X-Nixi-Click") or ""): 403 {"ok": False}
    r = GRANTS.answer(gid, ans)
    return self._json({"ok": r == "sent", **({"gone": True} if r != "sent" else {})})
```

- The route is **not** in `TOOL_PATHS` (`:99`), so a `TOOL_TOKEN` request gets the existing 403 at `:13044`.
- Allow needs `click_ok` (`:94`), the same real-click key `/api/approve/answer` uses (`:13750`). Deny skips it: a
  Deny is always accepted for a known id. An unknown or old id (or a send that did not reach a live bridge) returns `{"ok": false, "gone": true}` for both
  answers; a missing click key is `403 {"ok": false}` with no `gone`, so the page can tell "needs a click" from "that
  card is already gone".
- `quick.py` gets no grant phrase and the `/api/say` quick dispatch has no branch for it. The page's `voiceAnswer`
  is never reached for a grant card (section 5).
- `answer` is the string `"allow"`/`"deny"`; nothing else is forwarded.

### 4. `stop_all()` (O5), a new function beside `stop_proc` (`:12397`)

`stop_all(announce=True)` returns `{"ok", "say", "failed": [names], "forced": n}` and, when `announce`, also
`BUS.pub(t="stop_all", ok, say, failed)`. Steps (the order of the numbers is not a lock order: there is none):

1. **Cards first, without waiting.** `APPROVALS.cancel_all()`, `GRANTS.close_cards("stop")`, and every `BRIDGE_GONE`-
   style hook #195 registers for Stop (one list, `STOP_HOOKS = []`, run here; #195 appends its sign-in close).
   The page sees the cards close at once.
2. **Revoke in a thread.** `Mirror.revoke()` (`:911`; its `subprocess` timeout is 10 s) runs on a thread started
   before step 3, so the two overlap. It is joined last.
3. **Mark the turn stopped, before anything is sent or killed.** One read `p = BRIDGE.proc` (never
   `BRIDGE.start()`, so a Stop with no session starts nothing, and never `ST.lock`, which a turn or an ack helper may
   hold), and `caps = p.caps["grants"] is True` from that `p` only. Then `stop_proc(cancel=not caps)`, refactored
   from `stop_proc()` (`:12397`): it sets `ST.stopped` and kills the camera process (`:12400` to `:12404`, a camera
   turn before the agent has a picture) exactly as today, and sends `cancel` only when `cancel` is true. It is the
   only place that sets `ST.stopped`; those two effects are companion-side and the bridge's `stop` cannot do them.
   It runs first because the bridge's `stop` cancels the turn (`userStopped` and `connection.cancel`, A4 section 4):
   its `done` can reach `run_bridge` (`:8733`) before a later step sets `ST.stopped`, and a `kill_group` leaves
   `BRIDGE.alive()` false so a later `stop_proc` would never set it; either way the turn would end as an empty
   `result` or "The nixi bridge exited." instead of `stopped`. An old bridge gets its one `cancel` here (not a second
   one later).
4. **The bridge part**, from the same `p`:
   - `p` is `None` or dead: no bridge part; nothing to fail.
   - `caps` is false: old bridge, done (the `cancel` went in step 3).
   - `caps` is true: `sid = secrets.token_hex(4)`; `BRIDGE.ask_ack(p, "stop", ForProc({"type": "stop", "id": sid})
     with .proc = p, timeout=STOP_ACK_TIMEOUT (3), id=sid)`. The 3 s (the bridge's 2 s budget plus a 1 s margin) covers the write as well as the ack (section 1), so a hung bridge
     with a full stdin pipe cannot defeat it. The ack is matched by `of` and `id`, so two back-to-back stops never
     swap acks and a late ack is dropped by the reader.
   - no ack in 3 s: `ask_ack` has already called `kill_group(p)` (section 1: `killpg` SIGKILL of the whole group, then
     `BRIDGE.close(only=p)`, which retires it as `close()` does: `proc=None`, `APPROVALS.cancel_all`, grant state
     cleared). The next prompt starts a fresh bridge. `stop_all` adds the failed part "the Nixi bridge" and does not
     signal again.
   - `ask_ack` refused at once because `p` is already retired (`BRIDGE.proc is not p`: another Stop got there
     first): no bridge part, not failed, no wait.
5. Join the revoke thread, build the report.

**Which routes call it** (reconciled with A4 section 5; the intent's extras included):

| Entry point | Today | After |
|---|---|---|
| mark click, bar button, menu "take control back" | `mirRevoke()` posts `/api/mirror/off` (`index.html:3556`) | same page function; the route calls `stop_all()` |
| `/api/mirror/off` | `Mirror.revoke()` (`:13120`) | `return self._json(stop_all())` (keeps the path; `ok` keeps its meaning; `error` is kept equal to `say` when not ok) |
| voice "take control back" etc. | `/api/say` branch (`:13615`) | `stop_all(announce=False)`; the reply carries `say` (no second spoken line from the event) |
| new Stop button in the ai-mirror Settings row | none | `mirRevoke()` |
| window `cancel` (`window.py:1880`) | page-only `nixiCmd('cancel')` | also server-side, below |
| `/api/stop`, the busy page's `interrupt()`, `stop_proc()` | turn cancel | **unchanged**: a turn cancel must not revoke a conversation-long `agent-desktop` grant. A4 section 5's list does not include it. `stop_all` calls `stop_proc` for the turn part only |

**The window `cancel`, server-side.** No new route: `NixiWindow` (`window.py`) gains `_stop_all()`, a daemon
thread that reads the token with `self._token(tries=1)` (`:1690`, the same `runtime.json` the window already uses)
and POSTs `{}` to `<origin of self.url>/api/mirror/off` with `X-Nixi-Token`. The `"cancel"` entry (`:1880`)
becomes a lambda that runs the existing page JS **and** `self._stop_all()`. A busy page can now drop the JS and the
server still stops. `/api/mirror/off` is full-token only (`TOOL_PATHS` does not list it), so the window token is
the credential. A failure is logged and shown nowhere (the page cannot hear it); the keyboard shortcut is the
last-resort path A4 already documents.

**The report.** "All parts ok" is computed from `parts` and `forced`, never from the top-level `ok`:

- `KNOWN = ("grants", "calls", "browser", "turn")`. For a grants bridge with an ack: each name in `KNOWN` whose value
  is not exactly `True` (missing included) is failed. `parts` not a dict: all four failed.
- Unknown keys (`desk` from #195): reported by name when the value is exactly `False`; any other value is ignored.
  #195's own rule (a missing `parts.desk` counts as true only when `ready.signin` was false) is its own addition
  through `STOP_HOOKS`' companion `PARTS_REQUIRED = {}` dict (name to predicate); this half ships it empty.
- `forced`: an int above 0 adds the failed part "a call that had to be killed" and the Super+Shift+Esc hint.
- No ack (forced kill of the bridge): the failed part is "the Nixi bridge (it did not answer, so I ended it)".
- `Mirror.revoke()` not ok: failed part "ai-mirror" (`error` text is shown capped at 200, as today).
- Old bridge or no bridge: the bridge part is skipped, not failed; `ok` is the revoke's `ok`.
- Names shown in words: `grants` "the agent's permission", `calls` "Omarchy actions", `browser` "the agent's
  browser", `turn` "the running task", `desk` "the agent's desktop window"; an unknown name is shown as is, capped
  at 30 characters and stripped to `[\w .-]`.
- `say` is `"Control is back with you."` only when `failed` is empty; otherwise `"I couldn't stop everything: <names>.
  Press Super, Shift and Escape."` (the hint is present for every failure, not only a forced one).
- The voice branch's shortcut "No agent is controlling ..." stays only when ai-mirror is off or absent **and**
  `GRANTS.state` is all-false with no cards **and** no bridge turn is running; its words change to "No agent is
  controlling your screen through Nixi's tools." (#145: no claim beyond brokered tools).

### 5. The page, `app/static/index.html`

**Control state (O6).** One new object `GR = {agentDesktop:false, foreground:false, pending:null, cards:0}` set by
`grSet(ev)` for `t==='grants'` (beside `if(ev.t==='mirror'){ mirSet(ev); return; }` `:3648`) and by the card events.
The combined state stays a pure function of `MIR` and `GR` so #195's separate sign-in flag layers on top:

```
const mirScreen=()=>MIR.owner==='agent'||GR.foreground;
const mirKind=()=>mirScreen()?'screen':GR.agentDesktop?'agentdesk':(MIR.owner==='pending'||GR.pending||GR.cards)?'pending'
  :MIR.owner==='off'&&MIR.watching?'watch':'';
```

`screen > agentdesk > pending > watch`; with `MIR.owner==='pending'` and `GR.agentDesktop` true the result is
`agentdesk`. `MIR_TXT` (`:2757`) becomes `screen: "An agent is controlling your screen through Nixi's tools: click to
stop"`, `agentdesk: "An agent is working in its own desktop"`, `pending: "An agent is asking to use the desktop"`,
`watch` unchanged. Every `mirKind()` read already tests non-empty (`:2882`, `:3248`, `:3258`, `:3260`, `:3527`),
so `agentdesk` counts as non-empty without edits there; the three places that compare to a kind change: `:3248`
(`k==='agent'` becomes `'screen'`; ring colour and pointer glyph for `screen`, the amber ring-and-dot for `pending`,
and `agentdesk` gets the amber ring with the pointer hidden and a steady dot: same mark, no new animation or filter),
and `:3260` (pointer events `all` for any of `screen`, `agentdesk`, `pending`: the click is Stop for all three).
The `MIR.owner==='agent'` reads at `:2694`, `:3216`, `:6875`, `:6940`, `:6941`, `:6986` become `mirScreen()`; the
`MIR.owner==='pending'` reads at `:2369` and `:6986` become `mirKind()==='pending'`. The menu's `mirror` button
(`layoutMenu` `:5617`) shows for any kind except `watch` and `''`.

Mood (`:2694-2695`): `screen` stays `'worried'`, `agentdesk` is `'working'` (the face the page already has for an
agent at work), `watch` stays `'looking'`. A4 section 5 names the lines but not the faces; this is the decision.

`mirSet`'s pending branch (`:3552`, "answer in ai-mirror's dialog") is wrong for a grant request. It splits by
source: when `MIR.owner==='pending'` and no grant card or `GR.pending` exists, the text stays. When a grant request
is what is pending, `himSet("An agent is asking to use the desktop. Answer on the card.")`. Both go through one
`ctlEdge(was)` (called from `mirSet` and `grSet`) that fires `restore`/`poke` only when `mirKind()` changed.

**The card (O3).** It rides the existing approval card (`pendingAppr`, `nextApproval` `:5019`, `answer` `:5056`),
because that carries the arming delay (`armCard`, `apHeld`) that stops a click landing on a card that just
appeared, and the click-only `trusted` rule. The `grant` event does not go through `queueApproval`'s speech.

- `ev.t==='grant'` handler: build `a = {id, grant:true, scope, tool:'grant', confirm:'click', always:false, say:'',
  agent, life, allow}` and, if `ev.quiet||quietNow()||hiddenNow`, keep it in `grantHeld` and only call `grSet` (the
  mark); otherwise `queueApproval(a)`. A `grantPump()` (called from the SIT update, from `nixiHidden`'s
  counterpart that clears `hiddenNow`, and from the 1 s page tick that already exists for `quietNow`) moves held cards
  to `queueApproval` once `!quietNow()&&!hiddenNow`. A held card whose request ends first is just dropped.
- `nextApproval` gets one branch for `a.grant`: `#apQ` = `"Let the agent use its own desktop?"` or `"Let the agent
  control your screen?"` (by scope; an unknown scope shows `"An agent asked for something Nixi doesn't know."` and the
  Allow button is hidden); `#apWho` = agent name or "An agent" when empty (`textContent`) plus `" · until this task ends"` or `" · this
  conversation"`; `#apCmd` = `"Stop (Super+Shift+Esc) ends it at once."`; the hint is `"click Allow or Deny"`; the
  buttons read Allow and Deny and `always` is hidden. It returns **before** `askAloud`: a grant is never spoken and
  never starts the microphone in `approve` mode. `fitCard()` sizes it as for any card.
- **Who may answer Allow.** The existing card handler (`:5077-5080`) passes `e.isTrusted`, which is also true for
  Enter or Space on a focused button (the `apKey` path, `detail` 0) and for an assistive click with no press at all
  (`:5078`, "time only"); the intent says no key press may answer Allow. So for `a.grant` the click listener passes a
  third value: `viaPointer = e.detail>0 && (the apPointers record for this pointer exists)`, that is, the click
  followed a mouse, pen or touch press on this card; the `apKey` record never counts. `answer(ans, trusted, viaPointer)` sends
  the click-key header on Allow only when `trusted===true && viaPointer===true` for a grant card. An Enter, Space,
  detail-0 or assistive click on Allow posts nothing and shows `"Allow needs a click"` (Deny is not gated: a key may
  Deny). Non-grant approval cards keep today's rule unchanged.
  The existing card model also accepts a synthetic click that is `isTrusted` from ai-mirror input. This spec accepts
  that residual risk as the existing approval-card model does (the click key itself is claimed and spoiled by the
  server, `click_ok` `:94`); whether to also refuse Allow while `MIR.owner==='agent'` is an owner decision (report).
- `answer()` for `a.grant`: posts `/api/grant {id, answer:'allow'|'deny'}`, with the click-key header on Allow only
  as above (a keyboard or voice path never reaches Allow). A 403 (missing key) leaves the card up with the existing
  "That needs a click on yes here" line. A reply with `gone:true` closes the card at once (`approvalGone(id)`,
  "That one had already gone") instead of leaving it for `grant_done` or the 30 s expiry. "okay!" shows only for
  `ok:true`.
- `ev.t==='grant_done'`: `approvalGone(id)` for a shown card, drop from `grantHeld`, `grSet`. `ev.t==='stop_all'`:
  closes any grant card, `mirSet({owner:'off',...})` when `ok`, then `poke('happy')` + `say(...)` or `poke('sad')` +
  `himSet(ev.say, true)`, reusing `mirRevoke`'s two branches (`:3556`).
- All server text reaches the DOM through `textContent` (the existing `#apWho`, `#apQ`, `#apCmd` already do). The
  server cap of 40 for `agent` holds; the page does not trust it and slices again.
- Old bridge (`info.grants` false and no `grants` event): `GR` stays all-false, no card exists, `mirKind()` reduces
  to today's ai-mirror values. The Stop button in Settings stays.

**`mirRevoke` (`:3556`)** posts `/api/mirror/off` as now; it no longer toasts on its own for the `stop_all` event path
(the event reports). It still handles a failed fetch with the existing "Couldn't take control back" line. The marks
and bar button (`:3560`, `:3561`) and the menu keep calling it. **The Settings row** (`:1319`) gains
`<div class="bar"><button class="btn nx" id="mirStopBtn">Stop</button></div>` in the shape of the Memory row below it,
wired to `mirRevoke`, always visible (Stop is never gated by trust or session), with the row text changed to
"Shows when an agent controls your desktop. Stop ends every grant and takes control back. Super+Shift+Esc always
works."

**`window.nixiCmd('cancel')` (`:6846`)** is unchanged (`agentStop()` then `interrupt()`); the server half is the
window process (section 4).

**The trust text (`:3823`, O7).** Drops "a later". New copy, pinned by substring tests: "You decide who controls the
desktop. ai-mirror asks in its own dialog. Nixi's Omarchy tools ask on a Nixi card, and only a click grants.
Switching trust gives neither. Stop ends what Nixi brokered. A shell command you approve can still act as you, and
Stop does not reach it." No sentence says the screen or desktop is safe, and none claims more than brokered tools.
README, SECURITY.md and the `keys.cancel` flake assertions are not edited here (A4 step 8).

### 6. `Bridge.env()` (`:8217`)

`e["NIXI_GRANT_CARD"] = "1"` is set unconditionally after the loop (beside `NIXI_LEAN`), and `NIXI_GRANT_CARD` is
not in `NOT_PASSED` (the bridge must see it; its agent never gets an unfiltered env, A4's concern).

### 7. Hooks this half leaves for #195

Registered-by-#195 entries only, no reader change: `BRIDGE_EVENTS["signin_request" | "signin_end" | "desk_state"]`;
`READY_CAPS += ("signin",)`; `BRIDGE_GONE.append(...)`; `STOP_HOOKS.append(...)`; `PARTS_REQUIRED["desk"]`;
`card_hold()`; `Bridge.ask_ack(p, "desk_show"|"desk_hide", ...)` for the generic ack routed by `of` (and `id`), whose
`ok:false` `message` is shown as given, capped at 200. The `held_reason()`/`quiet`/`hold`
event fields and `grantPump()` are the path #195's sign-in card reuses.

## Alternatives rejected

- **A new Stop route (`/api/stop-all`) for the window.** Two routes for one action doubles the click-key and token
  surface to test. `/api/mirror/off` already is the full-token Stop route A4 names, so the window uses it.
- **`/api/stop` calls `stop_all`.** `/api/stop` is the busy page's turn cancel (Esc, click on the orb): revoking an
  `agent-desktop` grant (conversation-long) on every interrupt would make grants useless. A4's route list omits it.
- **A reader that also starts before `ready`.** It would need `start()`'s fatal and 30 s timeout logic duplicated in
  the reader. `start()` reading until `ready` and then handing over is one handoff, no gap (the pipe is a buffer).
- **Acks on the turn queue, filtered by whoever is reading.** Today's bug: an ack with no active reader is lost, and a
  late `stop` ack would land in the next turn. Keyed waiters fix both.
- **A separate grant card element.** It would lose the arming delay and the click-only handling that
  `pendingAppr` already tests; reusing it needs one branch in `nextApproval` and one in `answer`.
- **Server computes the control kind and sends it.** The kind needs the page's own `MIR` and the sign-in flag from
  #195; a pure page function over two events is smaller and tested in the browser fit test.
- **Locking `stop_all` against concurrent stops.** Two Stops are idempotent (revoke twice, ack by id, `kill_group`
  guards on an un-reaped leader and `close(only=p)`; a second Stop holding a retired `p` is refused at once); a lock would make the second wait up to 10 s behind the first.
- **SIGTERM then SIGKILL for the fallback.** A bridge that did not ack in 2 s is already past graceful; the extra step
  only delays, and `Bridge.close()`'s 2 s waits run under the write lock.

## Risks

- **A4's `answer` values are unpinned.** If the bridge reads a boolean or other words, Allow is silently ignored
  (the bridge ignores unknown input) and the 30 s expiry ends it. Plan step 1 checks against A4's merged
  `bridge.js` before any release; the string table is one constant.
- **Reader bugs hang a turn.** The queue sentinel on EOF and `fatal` and the `finally` are what end a blocked turn
  after a kill; tests kill the fake bridge mid-turn and assert the turn ends (O2 check). Unbounded queue: a stuck
  consumer cannot stop the reader, and one turn's events are small.
- **`killpg` of a process group we do not own.** `kill_group` signals only while `p.returncode is None`, the pid
  being our own un-reaped child, so it cannot reach a reused pid; it deliberately does not wait for `BRIDGE.proc is p`.
  SIGKILL of a `SIGSTOP`ped bridge works.
- **Allow from synthetic input.** A click that is `isTrusted` from ai-mirror input can still press Allow on a card
  (the existing approval-card model). Keyboard and assistive activation are refused for Allow; the rest is an owner
  decision (report).
- **A reload loses card state in the page.** `grants` and the open cards are re-emitted at SSE connect.
- **Page not connected.** The bridge's 30 s expiry ends a card nobody can see (no `BUS.subs`); it is not answered by
  anything. Accepted: no grant is given.
- **Held card never shown.** A meeting longer than 30 s expires it by design (A4 section 5).
- **`Esc`/`cancel` now revokes ai-mirror too.** That is A4's owner decision 6 (`keys.cancel` is Stop); the unchanged
  page `cancel` handler still cancels the turn if the POST fails.
- **Wording.** Every new string is checked against a list of claims it must not make; the trust text is the one most
  likely to drift.
- **Hosts.** No deploy here. p620 desk checks need the owner's OK (A4 plan Post-merge 3 holds them); the fake
  bridge proves `killpg` locally.

## Verification

All tests use a throwaway home with its own `XDG_RUNTIME_DIR` (`tests/nixi_env.py` `server_env`), never the real
HOME or runtime folder; a fake bridge is a Python script run as `NIXI_BRIDGE=["python3", fake.py]` with real pipes
(it can emit idle events, ack by `id`, spawn a grandchild in its group, or hang). Page checks follow
`tests/mirror_fit.mjs` with headless `--disable-gpu` Chromium (`tests/_browser.py`), never a desktop browser.
Run: `nix develop .#ci -c python3 -B .github/ci/run_tests.py`.

- **O1** (`tests/test_grant_reader.py`, new):
  - `Bridge.env()` has `NIXI_GRANT_CARD == "1"`.
  - A fake `ready {grants:true}` makes `state_info()["grants"]` true and `BRIDGE.proc.caps["grants"]` true; a fake
    `ready {grants:"yes"}` or without the field is false (strict bool).
  - An old fake bridge (no `ready.grants`) receives `{"type":"cancel"}` from `stop_all()` and never a `stop` line
    (the fake logs stdin); an emitted `grant_request` from such a bridge opens no card (the table handler is guarded
    by the cap); the SSE state carries no grant fields. Red: drop the `caps` guard, the last assertion fails.
  - `tests/grant_fit.mjs` (new, browser): with no grant events `mirKind()` equals today's value for each
    `MIR`; Stop button present.
- **O2** (`tests/test_grant_reader.py`):
  - Idle: with no turn, the fake emits `grants` and `grant_request`; the bus (a subscriber queue) sees `t="grants"`
    and `t="grant"` within 1 s. Red: against `main` there is no reader and the events never arrive.
  - Mid-turn: during `run_bridge` the same events reach the bus and not the turn's `emit`; turn events (`text`,
    `done`) still reach `emit`.
  - Ack routing: `bridge_trust`, `bridge_desktop_agents` and `bridge_remember` pass against the fake (unchanged
    messages); a fake that never answers ends each within 10 s of a patched clock (bound kept) and retires the proc.
  - Sentinel: killing the fake mid-turn ends `run_bridge` ("The nixi bridge exited."); a `fatal` ends it with the
    message.
  - Per-proc binding: start fake A, start fake B after `BRIDGE.close()`; A's late EOF does not clear B's grant
    state or cards. Red: swap `close(only=p)` for `close()`, B's state is cleared.
  - Two back-to-back `stop` messages with ids S1 and S2 whose acks arrive in reverse order each return their own
    ack; a stop ack with no waiter never reaches `p.q`.
  - Table: a registered extra type is handled and not queued; an unknown type reaches the queue and is ignored.
  - EOF robustness: a `BRIDGE_GONE` callback and a `Grants.gone` that raise do not stop the sentinel: the blocked
    `run_bridge` still ends. Red: run the callbacks before the sentinel without `try/except`, the turn hangs.
  - Retired EOF: A's EOF after B started does not call `APPROVALS.cancel_all()` (a card for B stays). Red: put the
    `only` check after `cancel_all`, B's card is cancelled.
  - Per-proc caps: a `grants:true` process A retired and a `grants:false` B started: `stop_all` reads only B's caps
    and sends `cancel`, never `stop`.
  - Ack waiter: on a timeout the waiter is removed (`p.waiters` empty) and a late ack never reaches `p.q`.
  - Blocked write: a fake bridge that never reads stdin, with its pipe filled by a large write holding `BRIDGE.lock`,
    ends `ask_ack(..., timeout=2)` within about 2.5 s, kills the group and releases the lock. Red: send on the
    calling thread, the call never returns.
  - Logs: with sentinel strings in a `grant_request` `agent`, an `ack` `reason` and `message`, and a raising handler,
    captured stderr contains none of them.
  - EOF, `fatal` and `BRIDGE.close()` each clear `GRANTS.state` and publish `grants` all-false and `grant_done` for
    each open card.
- **O3**:
  - Server (`tests/test_grant_reader.py`): `grant_request {id, scope:"agent-desktop", agent}` publishes one `grant`
    with `life:"chat"`; `foreground` gives `"task"`; two requests (one per scope) give two cards, each ended by its
    own `grant_request_end`; an unknown scope has `allow:false`; a 300-character `agent` with markup is cut to 40
    and stripped; a bad id is dropped; with `held_reason()` patched to `"meeting"` and again with `Wake.asleep`
    true the event has `quiet:true` and `hold`; the event never has `say`.
  - Page (`tests/grant_fit.mjs`): the card names the scope in plain words, the agent and the lifetime; hostile
    `agent` text renders as text (no element); a held card (`quietNow()` true) shows only the mark and the card
    appears when `SIT.meeting` clears; `hiddenNow` the same; `grant_done` closes it; `stop_all` closes it; the
    card is never passed to `askAloud`/`enqueue` (spy), and `voiceAnswer`-style text such as "yes" does not answer
    it; the Allow button with `isTrusted` false posts nothing; the pending text for a grant is not the ai-mirror
    dialog line, while a bare `MIR.owner==='pending'` still shows it.
  - Allow input paths: Enter and Space on the focused Allow button, a click with `detail` 0 and no press, and a
    click with `isTrusted` false each post nothing; a real pointer press and click (with a pointer record) on a
    grant card posts Allow with the key; the same keys on Deny post Deny. A missing `agent` shows "An agent".
  - A `{ok:false, gone:true}` reply closes the card; a 403 leaves it up.
- **O4** (`tests/test_grant_route.py`, new; real server, fake bridge):
  - Green: a real-click key (`/api/click-key`) plus Allow for a known id writes `{"type":"grant","id","answer":"allow"}`
    to the fake's stdin; Deny without the key writes `deny`; the same id twice: the second is refused.
  - Reds, each its own assertion with the route present: a `TOOL_TOKEN` request returns 403 and writes nothing;
    Allow with no or a wrong `X-Nixi-Click` returns 403 and writes nothing; an unknown id and an id from a retired
    process return `ok:false`; `"/api/grant" not in server.TOOL_PATHS`.
  - Voice: every phrase in a list ("yes", "allow it", "grant", "let it", "go ahead", "approve") through
    `quick.handle` and through `/api/say` never reaches `GRANTS.answer` (patched to fail) and `quick.py` has no
    `"grant"` key.
  - Mutant: with `click_ok` patched to always true the unkeyed Allow is accepted; the test asserts that, which proves
    the key check is the only thing refusing it.
  - Lost answer: a card whose process is retired (or whose write fails) returns `{ok:false, gone:true}`, publishes
    `grant_done` with `why:"lost"`, never `"answered"`; a late `grant_request` from a bridge sending no `agent` makes
    a card named "An agent".
- **O5** (`tests/test_stop_all.py`, new):
  - All four parts true and `forced:0`: `say == "Control is back with you."`, `ok`. Each of `grants`, `calls`,
    `browser`, `turn` false or missing in turn: not ok, that part named, hint present, no "back with you".
  - `forced: 1` with every part true: a failed part is named and the hint present. Unknown `parts.desk:false`
    reported by name; `parts.desk:true` and `parts.future:"x"` tolerated; a top-level `ok:true` with a false part
    is still failed (the `ok` is not read).
  - `Mirror.revoke` fails (fake `ai-mirror` exits 1): "ai-mirror" named; revoke and bridge stop overlap (the fake
    ack delayed 1.5 s, revoke delayed 1.5 s: total under 2.5 s).
  - No ack: with a fake bridge that spawns a grandchild in its group (pid written to a file) and never acks,
    `stop_all()` returns in about 3 s, the bridge and the grandchild are dead (`os.kill(pid, 0)` raises), `BRIDGE.proc
    is None`, `GRANTS` cleared, cards closed, "the Nixi bridge" named in `failed`; the next `BRIDGE.start()` makes a
    fresh process. Red: remove `kill_group`, the grandchild survives.
  - Stop with no session: `BRIDGE.proc is None`, `stop_all()` returns, `BRIDGE.start` is patched to fail and is
    never called, no process is spawned.
  - `ST.lock` is held by the test thread; `stop_all()` in another thread still finishes.
  - Stopped result: with a grants fake bridge whose `done` follows the `stop` at once, the running turn's last event
    is `stopped`, never `result`; with a no-ack kill the turn ends `stopped`, not "The nixi bridge exited.". Red:
    set `ST.stopped` after the ack, the first assertion fails.
  - Killed leader: a fake that spawns a grandchild, never acks and whose leader is reaped by a `poll()` and retired by
    its reader before `kill_group` runs still has the grandchild killed. Red: guard on `poll() is None` and
    `BRIDGE.proc is p`, the grandchild survives.
  - Two Stops: a second `stop_all()` holding a retired `p` returns at once, not failed, and writes one `cancel`
    to an old bridge, not two.
  - Turn: with a camera/turn flag set, `ST.stopped` becomes true through `stop_proc(cancel=False)` and no `cancel`
    line is written to a grants bridge; an old bridge gets `cancel`.
  - Entry points: `/api/mirror/off`, the `/api/say` voice branch (`announce=False`, no `stop_all` bus event) and the
    window path each call `stop_all` (patched spy); `/api/stop` does not.
  - Window (`tests/test_cancel_launcher.py` or a new `tests/test_window_cancel.py`): the `cancel` handler with
    `urlopen` mocked POSTs `/api/mirror/off` with `X-Nixi-Token` and still runs the page JS; a failing POST is
    logged and does not raise.
  - Page (`tests/grant_fit.mjs`): mark click, bar button, menu entry and the Settings Stop button each post
    `/api/mirror/off`; the `stop_all` event drives the happy/failed lines.
- **O6** (`tests/grant_fit.mjs`, plus a headless preview):
  - Table over `MIR` x `GR`: `screen` over `agentdesk` over `pending` over `watch`; `MIR.owner==='pending'` with
    `agentDesktop` true is `agentdesk`; `foreground` alone is `screen`; the texts equal the three strings;
    `mirKind()` non-empty for `agentdesk` at each read site (halo `:3216`, `wxAside`, the `!`-mark hide at `:3527`).
  - Events: an idle `grants` event with `agentDesktop:true` changes the mark within one frame and a `grants` all-false
    event clears it; a bridge-exit event clears it (O2); a reload re-emits state.
  - Preview: `--disable-gpu` Chromium screenshots of `screen`, `agentdesk` and `pending` saved under the test's
    temp dir; the test asserts the three ring/pointer/dot attributes differ and the mark is inside the window.
- **O7** (`tests/test_grant_fit.py`/`grant_fit.mjs`): the trust text lacks "a later", contains the brokered-tools
  caveat ("A shell command you approve can still act as you") and none of a forbidden list ("your screen is safe",
  "no agent can", "nothing can", "guaranteed", "always protected"); a source scan of `index.html`, `quick.py` and
  `server.py` strings for `control`/`grant` text finds none of the forbidden claims; `README.md`, `SECURITY.md` and
  `flake.nix` are not in the diff.
- **O8**: the checks above are the O8 evidence; each red is stated in its bullet. Also `python3 tools/test_nixi.py`
  and the existing `tests/test_mirror_http.py`, `test_mirror.py`, `test_bridge.py`, `test_steer_bridge.py`,
  `test_desktop_agents*.py` and `test_cancel_*.py` pass (their changed expectations: the voice reply wording and
  `/api/mirror/off`'s extra fields).
- **Post-merge, with the owner's OK only** (A4 plan Post-merge 3, not run by this spec's tests): p620 desk checks of
  the hung-bridge `killpg` orphan case and the three marks on the live desktop.

## Decisions (owner, 2026-12-23)

- Allow is not refused while ai-mirror controls the screen: the owner accepts the risk that ai-mirror input counts as a trusted click (recorded under Risks).
- `agent` on `grant_request`: A4's approved spec lists it; A4's broker adds it during implementation. Until then this half shows "An agent".
- Stop ack deadline (plan review r1 F9): 3 s, not 2 s, so the companion never kills a bridge that is still inside its own 2 s budget. The ack field is `message`, as in `bridge.js` `ack()` and `server.py:8700`.
