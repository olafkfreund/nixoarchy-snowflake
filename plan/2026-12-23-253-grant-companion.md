---
status: approved
issue: 253
spec: spec/2026-12-23-253-grant-companion.md
# coders: none. Every step is sequential (each needs the reader or the events of the one before) and the manager's team
# implements them in order in one session; no step is independent, none names another provider.
tiers:
  1: "standard — flips NIXI_GRANT_CARD (the bridge's grant gate), adds the multi-mode fake bridge and a new test file; its check is new"
  2: "heavy — concurrency: the one stdout reader, per-process state, the event table, the EOF sentinel and close(only=p)"
  3: "heavy — concurrency and process control: keyed ack waiters, the write-off-thread timeout and killpg of the bridge group"
  4: "heavy — security boundary: Grants state and cards, the caps guard, the card hold and the SSE re-emit"
  5: "heavy — security: /api/grant, where only a real click may Allow, and the proof that no tool or voice path reaches it"
  6: "heavy — concurrency and process control: stop_all, its report, the order against ST.stopped and the entry points"
  7: "standard — the window process posts the cancel to the server, with a mocked-urlopen regression check"
  8: "heavy — security: the grant card on the approval card, who may answer Allow (pointer only) and the held-card path"
  9: "standard — the control indicator as a pure function of MIR and GR, its texts, mood and Settings Stop button"
  10: "standard — trust text plus new wording tests (a new check); two files"
  11: "standard — nine test files with changed expectations and the whole suite; no new logic"
reviewers:
  - codex (plan)   # plan review (agent-team on): another provider reads the draft; not obtained, Codex quota exhausted
  - claude (plan)  # fresh Opus plan reviewer standing in while Codex has no quota (two rounds)
  - codex (diff)   # fresh read-only diff review after step 11, another provider than the implementer
  - claude (diff)  # fresh Opus diff reviewer if Codex still has no quota
files:
  - plan/2026-12-23-253-grant-companion.md
  - app/server.py
  - app/window.py
  - app/quick.py                      # expected unchanged (no grant phrase); listed only so a needed off-phrase edit is covered
  - app/static/index.html
  - tests/fake_grant_bridge.py        # new: the fake bridge with real pipes (not a test_ file)
  - tests/fixtures/old_bridge_transcript.jsonl  # new: a recorded line sequence of a real old bridge, replayed by the fake
  - tests/test_grant_reader.py        # new
  - tests/test_grant_route.py         # new
  - tests/test_stop_all.py            # new
  - tests/test_window_cancel.py       # new
  - tests/grant_fit.mjs               # new
  - tests/test_grant_fit.py           # new
  - tests/test_mirror_http.py         # changed expectations only: /api/mirror/off extra fields, voice reply wording
  - tests/test_mirror.py              # changed expectations only
  - tests/test_bridge.py              # changed expectations only: the reader replaces the stdout loops
  - tests/test_steer_bridge.py        # changed expectations only
  - tests/test_desktop_agents.py      # changed expectations only
  - tests/test_desktop_agents_fit.py  # changed expectations only
  - tests/test_cancel_launcher.py     # changed expectations only
  - tests/test_cancel_fit.py          # changed expectations only
  - tests/cancel_fit.mjs              # changed expectations only
  - tests/mirror_fit.mjs              # changed expectations only: mirKind values 'agent' to 'screen'
  - tests/test_mirror_fit.py          # changed expectations only
dependencies: []
---

# Plan: grant card, one bridge reader and stop_all in the companion (A4 companion half, #253)

Implements the approved intent `intent/2026-12-23-253-grant-companion.md` and spec
`spec/2026-12-23-253-grant-companion.md`. Line numbers are on this branch at `30c4e2a` (docs only on top of
`031c57c`, so the spec's numbers hold). This is the companion half of A4 (issue #251, worktree
`/mnt/code/Source-home/GitHub/nixi-nixarchy-251`, committed `bridge/grant-broker.js`). It works against an old bridge
(no `ready.grants`), is tested against a fake bridge, and merges before #195, which hangs its sign-in work on the
hooks named under Decisions (j).

Rules for every step: tests use `nixi_env.server_env` and a temp HOME with its own `XDG_RUNTIME_DIR`; no test
imports the server under the real HOME or runtime folder (a live `config.json` was overwritten once, #176); page
previews use headless `--disable-gpu` Chromium only (`tests/_browser.py`); nothing is deployed or switched here. Each
check is run through the CI runner, from the repo root:
`nix develop .#ci -c python3 -B .github/ci/run_tests.py <basename>` (the argument is a glob in `tests/`, for example
`test_grant_reader.py`). Fit tests skip without node or chromium: a skip not in `.github/ci/skips.txt` fails the
runner, so run them where chromium exists and add no skip entry.
Where a step names a red as "swap/remove X in the source", the test implements it as an in-test monkeypatch mutant (patch
`Bridge.close`, `kill_group` or the page function with the broken variant and assert the check fails); a red that cannot be
a monkeypatch is run once by hand and recorded in `## Evidence` (command, mutant, failing assertion). The CI runner never
runs source mutants.

## Decisions carried from the spec

These are the approved decisions, copied so the plan stands alone.

(a) **Messages (A4's names; if A4 renames one, this follows).**
- bridge to us: `ready {grants:true}` (strict `is True`), `grant_request {id, scope, agent?}` (`scope` is `foreground` or
  `agent-desktop`; A4's committed broker sends no `agent` today, A4's spec lists it: until the broker adds it the card
  says "An agent"), `grant_request_end {id}`, `grants {agentDesktop, foreground, pending}` (`pending` a scope or null),
  `ack {of, id?, ok, ...}` and for stop `ack {of:"stop", id, ok, parts:{grants,calls,browser,turn,...}, forced}`.
- us to bridge: `{type:"grant", id, answer}` with `answer` the strings `"allow"` or `"deny"` (one constant,
  `GRANT_ANSWERS`), and `{type:"stop", id}`.
- Open pin, step 1: A4's plan names `answer` without its values and the broker's `answer(id, allow)` takes a boolean.
  Step 1 reads A4's merged `bridge.js` stdin handler; if it expects other values, change the one constant and record a
  deviation. Until A4 merges the stdin handler the strings stand; if it is not merged when step 1 runs, step 1 posts the pinned strings and the wire shape on A4's issue (#251) as a contract request, and `test_grant_reader.py` pins `GRANT_ANSWERS` so a change is one visible edit.

(b) **One reader.** `Bridge.start()` (`app/server.py:8233`) keeps its pre-`ready` loop (`:8251`). Right after `Popen` and **before**
`self.proc = p` is published (`:8243`; `desktop_agents_supported` is set early there for the same reason) it creates the
per-process state: `p.caps = {name: False for name in READY_CAPS}` (`READY_CAPS = ("grants",)`), `p.q = queue.Queue()`,
`p.waiters = {}` guarded by `p.wlock`, `p.gone = False` (L3), so a Stop, `state_info()`, a second `start()` or `run_bridge` that reads the proc
during the up to 30 s before `ready` never meets a missing attribute. On `ready` it sets `p.caps` to one strict bool per
name and starts one daemon thread `Bridge._read(p)` that owns `p.stdout` to EOF. No
other code touches `p.stdout` after this change: the loops in `run_bridge` (`:8687`), `bridge_trust` (`:12278`),
`bridge_desktop_agents` (`:12312`) and `bridge_remember` (`:12348`) go. There is no global `Bridge.caps`; every capability
read takes `p` once and reads `p.caps` only.

(c) **What the reader does with a line.** The whole per-line body (parse, the `ack` keys, the table lookup) is inside one `try/except` (class name logged): a parse
failure, a non-dict, or an unhashable `of`, `id` or `type` skips the line and never ends the reader. `fatal`: put on `p.q`, wake every waiter with
it, call `BRIDGE_GONE`, keep reading to EOF. `ack`: look up `p.waiters[(of, id)]` then `p.waiters[(of, None)]`; a hit
queues the dict on that waiter and removes it; a miss on `of == "stop"` is dropped (logged by type only; a late ack must
never reach a turn); any other missed ack goes to `p.q` (the `steer` ack stays a turn event). A type in
`BRIDGE_EVENTS` is called as `fn(p, o)` inside `try/except` and not queued; handlers never block. Anything else goes to
`p.q`.

(d) **EOF.** The `finally` runs each step in its own `try/except`: first wake all waiters with `None` and
`p.q.put(None)` (the sentinel), then each `BRIDGE_GONE` callback (each in its own `try/except`; `Grants.gone` is one),
last `BRIDGE.close(only=p)`. The `BRIDGE_GONE` callbacks fire once per proc through one helper `Bridge._gone(p)` that sets `p.gone` under `p.wlock` and
returns without running them when it was already set (the reader's `finally`, `close()` and `kill_group` all reach it, so a callback is idempotent by that
flag, not by its own state). `close()` (`:8291`) gains `only=None`: an early return when `only` is set and `self.proc is not only` (before
`APPROVALS.cancel_all()`, so a stale reader never cancels a newer bridge's cards), and the same test **again inside
`self.lock`** before `p, self.proc = self.proc, None` (the early check alone is check-then-act: a newer bridge can be
published between the two, and `run_bridge` and the reader's `finally` both call `close(only=p)` concurrently). `APPROVALS.cancel_all()` and `_gone(p)` run
only when this call retired a proc (it took `self.proc` out) or `only` is None (L6: a call that found `only` already retired does nothing), after `BRIDGE.lock` is
released, never under it. Every `close(only=p)` caller that must be sure the proc is gone (the helpers of (e), `kill_group`) returns only after `p` is reaped:
the retiring call waits for `p` (`p.wait(timeout=...)` after the terminate/kill it already does), and a call that found it retired by a concurrent reader
waits for the same reap (`p.wait` is safe from two threads), so no helper returns while the old bridge still runs (F2). `run_bridge`'s own
`BRIDGE.close()` calls (`:8743`, `:8751`) become `BRIDGE.close(only=p)`. `close()` itself also runs the `BRIDGE_GONE`
callbacks and `APPROVALS.cancel_all()` as today.

(e) **Consumers.** `run_bridge` reads `o = p.q.get()` in a loop; right before it sends a new prompt it drains `p.q` of stale non-fatal lines (keeps `None` and `fatal`), so an idle `done` cannot end the next turn (F5); `None` is the old "loop ended" branch (`:8747`: `stopped`
or "The nixi bridge exited." then `BRIDGE.close(only=p)`). `Bridge.ask_ack(p, of, msg, timeout=10, id=None)`: register
the waiter `(of, id)` under `p.wlock` before sending, run `BRIDGE.send(msg)` on a short-lived daemon thread (the write
holds `BRIDGE.lock`, `:8278`, and blocks on a full stdin pipe of about 64 KB), then `w.get(timeout)`; the timeout
starts before the write. Returns the ack dict; on `fatal` the **fatal dict itself** (a waiter woken by a fatal gets the dict, so `bridge_desktop_agents` still puts its
`message` in the 502 and `tests/test_desktop_agents.py:197-208` keeps asserting "fixture fatal"); `None` on EOF, a refused send (`p` retired, no wait) or a
timeout. A caller tells the cases apart by `o.get("type")` (`ack` or `fatal`). On `queue.Empty` it first re-checks its waiter once (L5: an ack that landed after
the timeout fired, before the pop, is returned and nothing is killed), then pops it and calls `Bridge.kill_group(p)`. The three helpers use it with their
existing messages (`bridge_trust` "The nixi bridge stopped before it confirmed the trust level.", `bridge_desktop_agents`
its 502 message with the fatal's `message` when the result is a fatal dict, `bridge_remember` "The nixi bridge stopped before it saved that."); their 10 s `p.kill` timers go.
Where a helper today ends in `BRIDGE.close()` (`:12291`, `:12332`, `:12363`) it becomes `BRIDGE.close(only=p)` and returns only after that call (F2); on a
timeout `ask_ack`'s own `kill_group(p)` has already retired `p`, so the helper does not close again.
`Bridge.kill_group(p)`: `os.killpg(p.pid, signal.SIGKILL)` (the bridge leads its group, `start_new_session=True` `:8239`),
swallowing `ProcessLookupError`, then `BRIDGE.close(only=p)` and a bounded `p.wait` until `p` is reaped before it returns; no `BRIDGE.lock`. It has **no `returncode` guard**: a pgid
cannot be reused while any member lives, and `BRIDGE.alive()` polls and so reaps the leader before an ack times out, so a
guard would skip the kill of a surviving grandchild. A per-proc `p.group_killed` flag stops a second signal. The defaults
are module constants `ACK_TIMEOUT = 10` and `STOP_ACK_TIMEOUT = 3` (a `queue.get` argument: tests patch the constant, a
clock patch does nothing). `Bridge.send_bounded(p, msg, timeout)` is the same off-thread write joined for `timeout`,
returning False when the write has not returned.

(f) **Logging.** Everything this half logs to stderr carries only the event type, the scope or part name and a fixed
string, never `agent`, `reason`, `message`, `text`, a window title or `repr(o)`; an exception is logged by class name.

(g) **`Grants` class** beside `Approvals` (`:1360`): `state = {"agentDesktop": False, "foreground": False, "pending": None}`,
`cards = {}` (id to `{scope, agent, proc}`), `lock`, `owner`. `SCOPES = ("agent-desktop", "foreground")`.
- `on_grants(p, o)`: ignored unless `p.caps["grants"] is True` and `p is BRIDGE.proc`; two bools and a `pending` in
  `SCOPES` or `None`; publishes `BUS.pub(t="grants", **state)` when changed.
- `on_request(p, o)`: same guard; `id` must match `^[A-Za-z0-9_-]{1,64}$` else dropped; `scope` in `SCOPES` else stored
  `"unknown"` (no Allow); `agent` is `str(o.get("agent") or "")` with chars outside `[\w .@+-]` removed, cut to 40,
  `"An agent"` when empty; a repeat of a known id changes nothing; two pending requests (one per scope) are two cards.
  The reader only stores `cards[id]` under `Grants.lock` and starts a daemon thread that computes `card_hold()` and, if
  `cards` still holds the id, publishes `BUS.pub(t="grant", id, scope, agent, life, allow=scope != "unknown", **card_hold())`
  with `life` `"task"` for `foreground` and `"chat"` for `agent-desktop`. The hold check is off the reader because
  `held_reason()` (`:2310`) can query Hyprland. A `grant_request_end` that lands first pops the card, so nothing is
  published.
- `card_hold()` (module function #195 reuses, from a worker thread, never the reader): `{"quiet": True, "hold": reason}`
  when `held_reason()` is set; `Wake.asleep` is not in `held_reason()`, so it adds `{"quiet": True, "hold": "hidden"}`
  explicitly; `{}` otherwise. Held means mark only, no pop-up, no speech.
- `on_end(p, o)`: pops the card, publishes `grant_done` `why="end"`; unknown id is a no-op.
- `answer(gid, ans)`: pops the card (a second click is refused) and sends `ForProc({"type":"grant","id":gid,"answer":ans})`
  with `.proc` the card's proc; returns `"sent"` (send returned True), `"lost"` (False or None: nothing was granted) or
  `"gone"` (unknown id); publishes `grant_done` `why="answered"` only for `"sent"` and `why="lost"` for `"lost"`.
- `close_cards(why)`: pops every card and publishes `grant_done` for each. `gone(p)` (in `BRIDGE_GONE`, called once per proc by `Bridge._gone`): only when
`self.owner is p`, reset `state`, `close_cards("bridge")`, publish `grants`; a retired reader changes nothing.
- `snapshot()` copies `state`; the SSE connect (`:13995`, beside `emit(t="mirror", ...)`) also emits `t="grants"` and one
  `t="grant"` per open card (re-evaluating `card_hold()`).
- **Lock rules.** `Grants.answer` pops the card under `Grants.lock`, releases it, and only then calls `BRIDGE.send` (a
  full-pipe write holds `BRIDGE.lock` and must never be reached while `Grants.lock` is held, or the reader blocks in
  `on_request`/`on_grants` and acks and EOF stall). The card thread's check (`cards` still holds the id) and its
  `BUS.pub` are one critical section under `Grants.lock` (`BUS.pub` does not block), so `grant_request_end` or
  `close_cards` cannot publish `grant_done` between them. `BRIDGE_GONE` callbacks never run under `BRIDGE.lock` (`Grants.gone`
  would otherwise nest `Grants.lock` under it, the reverse of `answer`).
- `Grants` never speaks and never calls `Speaker`; the `grant` event has no `say`.
- `state_info()` (`:12808`) reads `p = BRIDGE.proc` once into a local (L9) and gets `"grants": BRIDGED and p is not None and p.poll() is None and p.caps.get("grants") is True`
(never `BRIDGE.alive()` followed by `BRIDGE.proc.caps`, which can meet a `None` between the two reads). `Bridge.env()` (`:8217`) sets `e["NIXI_GRANT_CARD"] = "1"` unconditionally after the loop,
  beside `NIXI_LEAN`; it is not in `NOT_PASSED`.

(h) **`POST /api/grant`** in the full-token block of `do_POST` (`:13044` on), beside `/api/approve/answer` (`:13750`):
body `{id, answer}`; `id` not a str or `answer` not in `("allow","deny")` is 400; Allow without a valid
`click_ok(X-Nixi-Click)` (`:94`) is `403 {"ok": False}` with no `gone`; then `r = GRANTS.answer(id, answer)` and the
reply is `{"ok": r == "sent"}` plus `{"gone": True}` when not sent (Deny is always accepted for a known id; an unknown or
old id or a send that missed a live bridge is `ok:false, gone:true` for both answers). The route is **not** in `TOOL_PATHS`
(`:99`), so a `TOOL_TOKEN` request gets the existing 403. `quick.py` gets no grant phrase and `/api/say` has no branch
for it; nothing but the string `"allow"`/`"deny"` is forwarded.

(i) **`stop_all(announce=True)`**, beside `stop_proc` (`:12397`), returns `{"ok","say","failed":[names],"forced":n}` and,
when `announce`, also `BUS.pub(t="stop_all", ok, say, failed)`. It never takes `ST.lock` and never calls
`BRIDGE.start()`. Order:
1. Cards, no waiting: `APPROVALS.cancel_all()`, `GRANTS.close_cards("stop")`, each `STOP_HOOKS` entry (`STOP_HOOKS = []`, a list of `fn()` called with no argument, each in its own `try/except`).
2. `Mirror.revoke()` (`:916`, a 10 s subprocess timeout) on a thread started before step 4; joined last. The thread first skips the revoke (it counts as ok, no failed part) when
   `shutil.which("ai-mirror")` is empty or `Mirror.live_owner()` is `"off"` (the voice branch's own guard, `:13617`); a
   `live_owner()` of `None` (it could not say) still revokes.
3. One read `p = BRIDGE.proc`; `caps = p.caps["grants"] is True` from that `p` only; then
   `stop_proc(cancel=False)`: `stop_proc()` is refactored to take `cancel=True` (the default, as `/api/stop` calls it); it sets `ST.stopped` and kills the
   camera process (`:12400` to `:12404`) as today; `cancel=False` suppresses **only** the bridge `cancel` message (L4): a non-bridged `ST.proc` is still
   killed, as today; `stop_all` never asks for the bridge cancel here. It runs **before**
   anything is sent or killed, so a bridge `done` that races ahead, or a killed group, still ends the turn as `stopped`
   and never as an empty `result` or "The nixi bridge exited."; an old bridge's one `cancel` goes in step 4.
4. Bridge part from the same `p`: `None` or dead: nothing to fail; `caps` false (old bridge): one `cancel` through `Bridge.send_bounded(p, msg, STOP_ACK_TIMEOUT)`, never `BRIDGE.send` on the
   calling thread (a hung old bridge with a full stdin pipe would block it forever); on no return `kill_group(p)` and the
   failed part "the Nixi bridge (it did not answer, so I ended it)";
   `caps` true: `sid = secrets.token_hex(4)`, `BRIDGE.ask_ack(p, "stop", ForProc({"type":"stop","id":sid}) with
   .proc = p, timeout=STOP_ACK_TIMEOUT, id=sid)`; no ack in 3 s: `ask_ack` has already run `kill_group(p)` (SIGKILL of the group, then
   `close(only=p)`: `proc=None`, `APPROVALS.cancel_all`, grant state cleared), `stop_all` adds the failed part "the Nixi
   bridge (it did not answer, so I ended it)" and does not signal again; `ask_ack` refused at once because `p` is already
   retired: no bridge part, not failed, no wait.
5. Join the revoke thread and build the report.

**Report.** "All parts ok" is computed from `parts` and `forced`, never from the top-level `ok`. `KNOWN = ("grants","calls",
"browser","turn")`: for a grants bridge with an ack, each name whose value is not exactly `True` (missing included) is
failed; `parts` not a dict fails all four. Unknown keys (`desk`, #195): reported by name only when exactly `False`, any
other value ignored. `PARTS_REQUIRED` is a dict `name -> fn(p) -> bool` (`fn` gets the bridge proc read in step 3): a part whose `fn(p)` is true is required and fails unless its value is exactly `True`
(missing included), where an unrequired unknown key fails only when exactly `False`; it ships empty and #195 adds `"desk": lambda p: p.caps.get("signin")`. `STOP_HOOKS`
is a list of `fn()` (step 1 of the order). `forced` an int (not a bool) above 0 adds the failed part "a
call that had to be killed". `Mirror.revoke()` not ok adds "ai-mirror" (its `error` capped at 200; not when the revoke was skipped). Old bridge or no
bridge: the bridge part is skipped, `ok` is the revoke's `ok`. Names in words: `grants` "the agent's permission",
`calls` "Omarchy actions", `browser` "the agent's browser", `turn` "the running task", `desk` "the agent's desktop
window"; an unknown name shown as is, capped at 30 characters and stripped to `[\w .-]`. `say` is
`"Control is back with you."` only when `failed` is empty, else
`"I couldn't stop everything: <names>. Press Super, Shift and Escape."` (the hint for every failure). The voice branch's
shortcut "No agent is controlling ..." stays only when ai-mirror is off or absent **and** `GRANTS.state` is all-false with
no cards **and** no bridge turn is running; its words become "No agent is controlling your screen through Nixi's tools."

**Entry points.** Mark click, bar button, menu "take control back" and the new Settings Stop button call `mirRevoke()`
(`index.html:3556`), which posts `/api/mirror/off`; that route becomes `return self._json(stop_all())` (`:13120`; `ok`
keeps its meaning; `error` equals `say` when not ok). The `/api/say` voice branch (`:13615`) calls
`stop_all(announce=False)` and the reply carries `say`. The window `cancel` (`app/window.py:1880`) gains `_stop_all()`,
a daemon thread that reads the token with `self._token(tries=1)` (`:1690`) and POSTs `{}` to `<origin of self.url>/api/mirror/off`
with `X-Nixi-Token`; the entry becomes a lambda running the existing page JS **and** `self._stop_all()`; a failure is
logged by class name and shown nowhere. `/api/stop`, the busy page's `interrupt()` and `stop_proc()` stay **unchanged** as
a turn cancel (revoking a conversation-long grant on every interrupt would make grants useless); `stop_all` calls
`stop_proc` only for the turn part. No new route.

(j) **Hooks left for #195, registered by it, no reader change:** `BRIDGE_EVENTS["signin_request"|"signin_end"|"desk_state"]`,
`READY_CAPS += ("signin",)`, `BRIDGE_GONE.append(...)`, `STOP_HOOKS.append(...)`, `PARTS_REQUIRED["desk"] = lambda p: p.caps.get("signin")`, `card_hold()`,
`Bridge.ask_ack(p, "desk_show"|"desk_hide", ...)` (the generic ack by `of` and `id`, whose `ok:false` `reason`, `message`
as a fallback, is shown as given and capped at 200), and the `held_reason()`/`quiet`/`hold` event fields with `grantPump()`.
This half ships `BRIDGE_EVENTS` with `grant_request`, `grant_request_end`, `grants`, and `BRIDGE_GONE = [Grants.gone]`.

(k) **The page** (`app/static/index.html`).
- State: `GR = {agentDesktop:false, foreground:false, pending:null, cards:0}` set by `grSet(ev)` for `t==='grants'` (beside
  `if(ev.t==='mirror'){ mirSet(ev); return; }` `:3648`) and by the card events. Pure functions:
  `mirScreen=()=>MIR.owner==='agent'||GR.foreground` and
  `mirKind=()=>mirScreen()?'screen':GR.agentDesktop?'agentdesk':(MIR.owner==='pending'||GR.pending||GR.cards)?'pending':MIR.owner==='off'&&MIR.watching?'watch':''`
  (replacing `:2756`). Rank `screen` over `agentdesk` over `pending` over `watch`; `MIR.owner==='pending'` with
  `agentDesktop` true is `agentdesk`. `MIR_TXT` (`:2757`): `screen` "An agent is controlling your screen through Nixi's
  tools: click to stop", `agentdesk` "An agent is working in its own desktop", `pending` "An agent is asking to use the
  desktop", `watch` unchanged.
- Read sites: every `mirKind()` read tests non-empty (`:2882`, `:3248`, `:3258`, `:3260`, `:3527`), so `agentdesk` needs no
  edit there; `:3248` `k==='agent'` becomes `'screen'` (also `:3249`, `:3250`) (ring colour and pointer glyph for `screen`, the amber ring-and-dot
  for `pending`, `agentdesk` the amber ring with the pointer hidden and a steady dot: same mark, no new animation or
  filter); the mark's `pointer-events` at `:3250` (not `:3260`, which is the agent-mark's) is `all` for `screen`, `agentdesk` and `pending` (the click is Stop for all three); `:3249` (ring `stroke`
  colour and `display`), `:3254` (ring pulse, `mirLast==='agent'`) and `:3255` (hover opacity, `mirLast==='agent'`) read `'agent'` too and become `screen` (`agentdesk` and `pending` keep the pending pulse rules); `:3553` (`mirSet`'s `MIR.owner==='agent'` scare) becomes `mirScreen()`. The
  `MIR.owner==='agent'` reads at `:2694`, `:3216`, `:6875`, `:6940`, `:6941`, `:6986` become `mirScreen()`; the
  `MIR.owner==='pending'` reads at `:2369` and `:6986` become `mirKind()==='pending'`. The menu `mirror` button
  (`layoutMenu` `:5615`) shows for any kind except `watch` and `''`. Mood (`:2694-2695`): `screen` `'worried'`,
  `agentdesk` `'working'`, `watch` `'looking'`.
- `mirSet`'s pending branch (`:3552`): when `MIR.owner==='pending'` and no grant card or `GR.pending` exists the text
  stays ("answer in ai-mirror's dialog"); when a grant request is pending it is
  `himSet("An agent is asking to use the desktop. Answer on the card.")`. Both go through one `ctlEdge(was)` (called from
  `mirSet` and `grSet`) that fires `restore`/`poke` only when `mirKind()` changed.
- **Classes, regions and text key off `mirKind()`/`mirScreen()`, never `MIR.owner`:** `mirSet`'s body-class toggles `mir-agent` and
  `mir-pending` (`:3549`) and the CSS that keys on them (`:811` pill ring, `:813` `#mirBar`) move into one `mirPaint()` that
  `mirSet` and `grSet` both call (`mir-agent` means `screen` or `agentdesk`, `mir-pending` means `pending`); `calmCheck` (`:6875`)
  uses `mirScreen()`; the input regions (`:6940-6941`) add the mark for every non-empty `mirKind()` except `watch`; the mark's
  title and aria-label (`:3550`) are set in `mirPaint()` because `grSet` can change `mirKind()`.
- The card rides the approval card (`pendingAppr`, `queueApproval`, `nextApproval` `:5020`, `answer` `:5055`), which carries
  the arming delay and the click-only rule. `ev.t==='grant'` builds
  `a = {id, grant:true, scope, tool:'grant', confirm:'click', always:false, say:'', who, life, allow}` (the agent's name is **`who`**, never `agent`: `a.agent` is
  truthy-tested at `:5033`, `:5062`, `:5081` and `:5429` as "an agent's own approval card" and would give the grant card the terminal button and the wrong 403 path); if
  `ev.quiet||quietNow()||hiddenNow` it goes to `grantHeld` and only `grSet` runs (the mark); an id already shown, queued or held is ignored first (the SSE connect re-emits every open card, so a reconnect must not duplicate one); otherwise `queueApproval(a)`.
  `grantPump()` (called from the SIT update, from the call that clears `hiddenNow`, and from the existing 1 s `quietNow`
  tick) moves held cards on once `!quietNow()&&!hiddenNow`; a held card whose request ends first is dropped.
- `nextApproval` branch for `a.grant`, returning **before** `askAloud` (never spoken, never starts the microphone in
  `approve` mode): `#apQ` "Let the agent use its own desktop?" or "Let the agent control your screen?" by scope (unknown
  scope: "An agent asked for something Nixi doesn't know." and Allow hidden); `#apWho` the name from `a.who` (`textContent`,
  sliced to 40 again, "An agent" when empty); `#apTerm` hidden for a grant card (`$('#apTerm').hidden=!a.agent` at `:5033` is true already, and the branch sets it explicitly) plus " · until this task ends" or " · this conversation"; `#apCmd`
  "Stop (Super+Shift+Esc) ends it at once."; hint "click Allow or Deny"; buttons Allow and Deny, `always` hidden;
  `fitCard()` as for any card.
- **Who may answer Allow:** for `a.grant` the click listener (`:5077-5080`) passes a third value
  `viaPointer = e.detail>0 && the apPointers record for this pointer exists` (the click followed a mouse, pen or touch
  press on this card; the `apKey` path never counts). `answer(ans, trusted, viaPointer)` sends the click-key header on
  Allow only when `trusted===true && viaPointer===true`. Enter, Space, a detail-0 click, an assistive click and a
  synthetic untrusted click on Allow post nothing and show "Allow needs a click"; Deny is not gated. Non-grant approval
  cards keep today's rule unchanged. The card's two buttons send `allow`/`deny` (not `yes`/`no`/`always`), and a refused Allow
  (no pointer, no key, a 403) never sets `a.sent`, so the card stays answerable. Owner decision (2026-12-23): Allow is **not** refused while ai-mirror controls the
  screen; a trusted click from ai-mirror input counts, as in the existing approval-card model (risk recorded in the spec).
- `answer()` for `a.grant` branches **first**, before any `a.agent` check (`:5062` is `!a.agent`-gated, which for a grant card must not decide anything): it maps `'no'` (Escape, `n`, the Deny
  button's `deny`) to `deny`, `'allow'` to `allow` only from the click listener, and **never** turns `'yes'`, `'always'` or a voice answer (`:5051`) into Allow (L2: the keyboard `y` path
  at `:7074` already returns before `answer` for `confirm==='click'`; a grant card ignores `'yes'`). It posts `/api/grant {id, answer}`. A 403 leaves the card up (`a.sent=false`) with the existing "That needs a click
  on yes here" line; `{gone:true}` closes it at once with `approvalGone(id)` ("That one had already gone"); "okay!" shows
  only for `ok:true`. `ev.t==='grant_done'`: `approvalGone(id)` for a shown card, drop from `grantHeld`, `grSet`.
  `ev.t==='stop_all'`: close any grant card, `mirSet({owner:'off',...})` when `ok`, then `poke('happy')` + `say(...)` or
  `poke('sad')` + `himSet(ev.say, true)` (the two branches of `mirRevoke`, `:3556`). All server text reaches the DOM through
  `textContent`.
- `mirRevoke` posts `/api/mirror/off` as now, no longer toasts for the `stop_all` event path, and keeps its failed-fetch
  line "Couldn't take control back". The Settings row (`:1319`) gets `<div class="bar"><button class="btn nx"
  id="mirStopBtn">Stop</button></div>` in the shape of the Memory row, wired to `mirRevoke`, always visible, with the text
  "Shows when an agent controls your desktop. Stop ends every grant and takes control back. Super+Shift+Esc always works."
  `window.nixiCmd('cancel')` (`:6846`) is unchanged.
- Old bridge (`info.grants` false and no `grants` event): `GR` stays all-false, no card exists, `mirKind()` reduces to
  today's ai-mirror values, the Stop button stays.
- **Trust text** (`:3823`), pinned by substring tests: "You decide who controls the desktop. ai-mirror asks in its own
  dialog. Nixi's Omarchy tools ask on a Nixi card, and only a click grants. Switching trust gives neither. Stop ends what
  Nixi brokered. A shell command you approve can still act as you, and Stop does not reach it." No sentence claims the
  screen is safe or more than brokered tools. README, SECURITY.md and the `keys.cancel` flake assertions are not edited
  (A4's plan step 8 in nixi-nixarchy owns them).

(l) **Alternatives rejected (do not revisit):** a new `/api/stop-all` route; `/api/stop` calling `stop_all`; a reader that
starts before `ready`; acks on the turn queue; a separate grant card element; the server computing the control kind; a
lock around `stop_all`; SIGTERM then SIGKILL for the fallback.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 The companion starts the bridge with NIXI_GRANT_CARD=1, keeps ready.grants as grants in state_info, stores the other ready capabilities beside it, and against a bridge with no ready.grants Stop sends cancel, the page shows only the ai-mirror mark and the Stop button stays | `test_grant_reader.py` (env, strict-bool caps, old-bridge cancel with no stop line, no card from an old bridge) and `grant_fit.mjs` (mirKind unchanged with no grant events) via `test_grant_fit.py`, steps 1, 4, 6, 9 | pre-merge |
| O2 One reader thread owns the bridge's stdout from ready to exit, handles grant_request, grant_request_end, grants and the stop ack itself, hands turn events and acks to the four callers through a queue, clears grant state on EOF, fatal and close, binds each reader and queue to its own proc, routes acks by of and id, and replaces the 10 s p.kill timers with queue timeouts | `test_grant_reader.py` (idle and mid-turn events, ack routing, sentinel, per-proc binding, retired EOF, per-proc caps, waiter removal, blocked write, logs, back-to-back stop acks), steps 2 and 3 | pre-merge |
| O3 A grant_request opens a card naming the scope in plain words, the agent and the lifetime; grant_request_end and Stop close it; it is a distinct grant event never spoken; a held card is marked only and shows when the hold ends; two requests are two cards by id; an unknown scope has no Allow; agent is capped and written with textContent; the pending line is right for a grant | `test_grant_reader.py` (card events, holds incl. Wake.asleep, scope, agent cap, bad id) and `grant_fit.mjs` via `test_grant_fit.py` (card text, held card, Allow input paths, gone and 403), steps 4 and 8 | pre-merge |
| O4 POST /api/grant sends the grant message to the bridge; Allow needs a real click key; Deny is always accepted; an unknown or old id is refused; the route is not in TOOL_PATHS, no voice route reaches it and quick.py has no grant phrase | `test_grant_route.py` (green keyed Allow, tool-token 403, missing or wrong key 403, unknown and retired id, voice phrases, `click_ok` mutant, lost answer), step 5 | pre-merge |
| O5 One stop_all() serves every Stop entry point, runs Mirror.revoke in parallel with the bridge stop, waits 3 s for the ack, kills the bridge's process group on no ack, cancels approvals, closes the cards, reports failed parts by name with Super+Shift+Esc, and says "Control is back with you." only when all parts are ok | `test_stop_all.py` (parts and forced table, overlap, killpg with a grandchild, no session, ST.lock held, stopped result, two stops, entry-point spies), `test_window_cancel.py`, and the stop entry points in `grant_fit.mjs`, steps 6, 7 and 9 | pre-merge |
| O6 The control indicator shows one state, screen, agentdesk, pending or watch, with the three texts; agentdesk counts as non-empty everywhere mirKind() is read; the ranking holds; the state is a pure function of the grants and mirror events; the mood lines change | `grant_fit.mjs` table over MIR x GR, events, and a headless `--disable-gpu` preview of the three marks, step 9 | pre-merge |
| O7 The trust text drops "a later" and states the brokered-tools caveat; README, SECURITY.md and the flake assertions are not edited here | `test_grant_fit.py` substring and forbidden-claim scan, and a review check of the PR diff (`git diff --stat` against the base shows none of README.md, SECURITY.md, flake.nix; not a unit test), step 10 | pre-merge |
| O8 Tests prove O1 to O7 with the nixi_env pattern, including a fake bridge with real pipes for the idle reader and the no-ack fallback, each with a stated red, the killpg grandchild proof, the wording tests, the headless preview, the old-bridge and exit-clear cases and the back-to-back stop acks | every red in the Evidence section, and the full `nix develop .#ci -c python3 -B .github/ci/run_tests.py` step 11 (`tools/test_nixi.py` belongs to nixi-nixarchy and does not exist here) | pre-merge |

## Steps

1. `app/server.py:8217-8232` (`Bridge.env`), `:8206-8216` (class constants), `:99` neighbourhood: set
   `e["NIXI_GRANT_CARD"] = "1"` after the loop beside `NIXI_LEAN` (not in `NOT_PASSED`); add module constants
   `READY_CAPS = ("grants",)`, `SCOPES = ("agent-desktop", "foreground")`, `GRANT_ANSWERS = {"allow": "allow", "deny": "deny"}`;
   read A4's merged `bridge.js` stdin handler for the `grant` message and its `answer` values in
   `/mnt/code/Source-home/GitHub/nixi-nixarchy-251` (today `bridge/grant-broker.js` `answer(id, allow)` takes a boolean and
   `bridge/bridge.js` has no `grant` stdin handler yet): if the values differ, change `GRANT_ANSWERS` only and record the
   deviation. Start `tests/fake_grant_bridge.py` (a script run as `NIXI_BRIDGE=["python3", fake.py]` with real pipes; modes:
   emit `ready` with `grants` true, `"yes"` or absent, emit idle events, ack by `id` with optional delay, log stdin to a
   file, spawn a grandchild in its group and write its pid, never ack, never read stdin) and the first assertions of
   `tests/test_grant_reader.py`: `Bridge().env()["NIXI_GRANT_CARD"] == "1"` (the red) and `"NIXI_GRANT_CARD" not in Bridge.NOT_PASSED` (a guard).
   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_grant_reader.py`. Red: run the assertions
   before the edit; `env()["NIXI_GRANT_CARD"] == "1"` fails on `main` (no such key); `"NIXI_GRANT_CARD" not in NOT_PASSED` already passes on `main` and only guards against a later edit.
   Deps: none
   Traps: tests use `nixi_env.server_env` and a temp HOME, never the real HOME or live XDG_RUNTIME_DIR; the fake bridge
   lives in `tests/` without a `test_` prefix so the runner does not collect it; do not import the server before the temp
   HOME and runtime folder are set.
   Skills: none

2. `app/server.py:8206-8330` (`Bridge`, `BRIDGE` at `:8322`), `:8596` (`run_bridge`, its stdout loop `:8687`, its closes
   `:8743` and `:8751`): add `BRIDGE_EVENTS = {}` and `BRIDGE_GONE = []` beside `BRIDGE`; in `Bridge.start()` after the
   `ready` line set `p.caps` (strict `is True` per `READY_CAPS`), `p.q`, `p.waiters`, `p.wlock` and start the daemon
   `Bridge._read(p)` implementing decisions (c) and (d) (`fatal`; `ack` by `(of, id)` then `(of, None)`, a stop ack with no
   waiter dropped and logged by type only; table dispatch inside `try/except` by class name; everything else to `p.q`;
   the `finally` in the order sentinel, `BRIDGE_GONE`, `BRIDGE.close(only=p)` with each step in its own `try/except`);
   `Bridge.close(only=None)` with the `only` check as its first statement; rewrite `run_bridge` to `p.q.get()` with `None`
   as the old loop-ended branch and its closes as `close(only=p)`. Logging rules per (f). The bridge-exit grant clearing
   itself lands in step 4 (`Grants.gone`); here `BRIDGE_GONE` is empty and `close()` runs it.
   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_grant_reader.py test_bridge.py test_steer_bridge.py`
   with these new reds in `test_grant_reader.py`: idle `grants` and `grant_request` reach a bus subscriber queue within 1 s
   (red: against `main` there is no reader and they never arrive); mid-turn the same events reach the bus and not the
   turn's `emit` while `text` and `done` still reach `emit`; killing the fake mid-turn ends `run_bridge` with "The nixi
   bridge exited." and a `fatal` ends it with its message; start fake A, close, start fake B: A's late EOF leaves B's state
   and `APPROVALS` cards alone (red: swap `close(only=p)` for `close()`, B's state is cleared; red: put the `only` check
   after `APPROVALS.cancel_all()`, B's card is cancelled); a registered extra type is handled and not queued, an unknown
   type reaches the queue and is ignored; a raising `BRIDGE_GONE` callback does not stop the sentinel (red: run the
   callbacks before the sentinel without `try/except`, the blocked `run_bridge` hangs); `ready {grants:"yes"}` and a
   missing field give `p.caps["grants"] is False`, `{grants:true}` gives True; stderr holds none of the sentinel strings
   put in `agent`, `reason`, `message` and a raising handler; lines with an unhashable `of`, `id` or `type`
   (`{"type":"ack","of":["x"]}`, `{"type":[]}`) are skipped and the reader lives (red: wrap only the handlers, the reader
   dies and the turn ends "The nixi bridge exited."); a fake that delays `ready` by 1 s: while the proc is published and not
   ready, `p.caps == {"grants": False}`, `p.q`, `p.waiters`, `p.wlock` exist and `state_info()` and a second `start()` do not
   raise (red: set them after `ready`, AttributeError); the `close(only=p)` race is forced by a lock wrapper whose
   `__enter__` publishes B before acquiring, and A's close leaves B alone (red: no re-check inside the lock); a trace file
   `tests/fixtures/old_bridge_transcript.jsonl` replays through the reader to the same turn events as the live loop. The fixture is recorded once by hand with `NIXI_SRC` set, a synthetic prompt
   ("say ok") and a temp HOME with its own `XDG_RUNTIME_DIR`, then read and scrubbed (paths, ids, tokens, user text) before it is committed.
   Deps: 1
   Traps: the reader must never call `BRIDGE.start()`, take `ST.lock` or block; `BRIDGE.close(only=p)` takes no lock before
   its check; no global `Bridge.caps`; killing the fake in a test uses its own pid or process group only (never `pkill -f`
   on a path; a pattern kill matches the Bash tool's own command); every thread is a daemon and every test closes the fake
   in `tearDown`.
   Skills: python-development:async-python-patterns (queue and thread handoff), clean-code

3. `app/server.py:8278-8320` (`Bridge.send`, `Bridge.close` neighbourhood: add `ask_ack` and `kill_group`), `:12269-12395`
   (`bridge_trust` `:12278`, `bridge_desktop_agents` `:12312`, `bridge_remember` `:12348`): add `Bridge.ask_ack(p, of, msg,
   timeout=10, id=None)` and `Bridge.kill_group(p)` exactly as decisions (e); replace each helper's `for line in p.stdout`
   loop and its 10 s `p.kill` timer with one `ask_ack` call keeping its messages; each helper keeps holding `ST.lock` for
   its other reasons.
   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_grant_reader.py test_desktop_agents.py test_bridge.py`
   with these reds in `test_grant_reader.py`: `bridge_trust`, `bridge_desktop_agents` and `bridge_remember` pass against the
   fake with unchanged messages, and a `fatal` makes `bridge_desktop_agents` return its `message` in the 502 (`test_desktop_agents.py:197-208` unchanged) while `bridge_trust` and `bridge_remember` return their fixed texts; each helper returns only after the old process is reaped (`p.poll()` is not None at return; red: close without the wait, or `close()` instead of `close(only=p)` racing the reader); a fake that never answers ends each within a patched `ACK_TIMEOUT` (0.5 s) and retires the proc; an ack landing between the timeout and the pop is returned and kills nothing (L5); `BRIDGE_GONE` callbacks run once per proc across the reader's EOF, `close()` and `kill_group` (red: no `p.gone`, a counting callback runs twice); `close(only=p)` of an already retired proc runs no `cancel_all` and no callbacks (L6);
   two back-to-back `stop` messages with ids S1 and S2 whose acks arrive in reverse order each return their own ack, and a
   stop ack with no waiter never reaches `p.q` (red: drop the id key, the acks swap); on a timeout `p.waiters` is empty and
   a late ack never reaches `p.q`; a fake bridge that never reads stdin, its pipe filled by a large write holding
   `BRIDGE.lock`, ends `ask_ack(..., timeout=2)` within about 2.5 s, kills the group and releases the lock (red: send on
   the calling thread, the call never returns); a fake that spawns a grandchild and never acks has the grandchild dead
   (`os.kill(pid, 0)` raises) after `ask_ack` times out (red: replace `kill_group` by `p.kill()`, the grandchild survives);
   a leader reaped by a `poll()` and retired by its reader before `kill_group` runs still has its grandchild killed (red:
   guard on `returncode is None`, the grandchild survives); per-proc caps: a retired `grants:true`
   process A and a `grants:false` B make a stop read only B's caps (also asserted in step 6).
   Deps: 2
   Traps: `os.killpg(p.pid, SIGKILL)` with no `returncode` guard (swallow only `ProcessLookupError`, signal once via `p.group_killed`);
   each new test file stays well under the runner's 300 s per-file deadline (short patched timeouts); tests kill only pids the test spawned and wait for them with a bounded poll; the large-write test uses
   a real pipe and a daemon thread so a regression cannot hang the runner (its deadline still bounds it).
   Skills: python-development:async-python-patterns, python-development:python-resilience

4. `app/server.py:1360` (new `Grants` class beside `Approvals`), `:2310` (new `card_hold()` after `held_reason()`), `:8322`
   neighbourhood (`BRIDGE_EVENTS` entries, `BRIDGE_GONE = [GRANTS.gone]`), `:12808` (`state_info`), `:13995` (SSE connect,
   beside `emit(t="mirror", ...)`): add `Grants`, `GRANTS = Grants()`, `card_hold()` and the dict entries per decision (g);
   set `Grants.owner` in `on_grants`/`on_request`; add `"grants"` to `state_info()`; re-emit `grants` and one `grant` per card at
   SSE connect.
   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_grant_reader.py` with these reds: an old fake
   (no `ready.grants`) that emits `grant_request` opens no card and the SSE state carries no grant fields (red: drop the
   `caps` guard, the last assertion fails); `grant_request {scope:"agent-desktop", agent}` publishes one `grant` with
   `life:"chat"`, `foreground` gives `"task"`; two requests (one per scope) are two cards each ended by its own
   `grant_request_end`; an unknown scope has `allow:false`; a 300-character `agent` with markup is cut to 40 and stripped;
   a bad id is dropped; with `held_reason()` patched to `"meeting"` and again with `Wake.asleep` true the event has
   `quiet:true` and a `hold`; the event never has `say`; a reload (new SSE subscriber) gets `grants` and the open cards;
   EOF, `fatal` and `BRIDGE.close()` each clear `GRANTS.state`, publish all-false `grants` and `grant_done` per open card
   (red: reset only on `close()`, the EOF case fails); a `Grants.gone` that raises does not stop the sentinel; the check-and-publish interleaving is forced (`grant_request_end` lands between the check and the `BUS.pub`): the page never sees `grant` after `grant_done`; `Grants.answer` called while `BRIDGE.lock` is held by a blocked write does not stall the reader's `grants` handling; a card
   `answer` called by a retired reader's EOF changes nothing for a newer proc.
   Deps: 3
   Traps: `card_hold()` and `held_reason()` run on a worker thread, never the reader; the reader holds `Grants.lock` only to
   store the card; `Grants` never calls `Speaker`; the `grant` event never has `say`; tests patch `held_reason` and
   `Wake.asleep` and never query a live Hyprland (no live `XDG_RUNTIME_DIR` or `HYPRLAND_INSTANCE_SIGNATURE`).
   Skills: none

5. `app/server.py:13044` on (the full-token block of `do_POST`, beside `/api/approve/answer` `:13750`), `:99` (`TOOL_PATHS`
   read only): add `POST /api/grant` per decision (h) and `Grants.answer`/`close_cards` publishing `grant_done` with
   `why` `answered`, `lost` or `end`; `tests/test_grant_route.py` (real server in a temp HOME via `nixi_env`, the fake
   bridge).
   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_grant_route.py test_grant_reader.py`. Green: a
   real-click key (`/api/click-key`) plus Allow for a known id writes `{"type":"grant","id","answer":"allow"}` to the fake's
   stdin; Deny without the key writes `deny`; the same id twice: the second is refused. Reds, each its own assertion with
   the route present: a `TOOL_TOKEN` request gets 403 and writes nothing; Allow with no or a wrong `X-Nixi-Click` gets 403
   and writes nothing; an unknown id and an id from a retired process return `ok:false, gone:true`;
   `"/api/grant" not in server.TOOL_PATHS`; voice phrases ("yes", "allow it", "grant", "let it", "go ahead", "approve")
   through `quick.handle` and through `/api/say` never reach `GRANTS.answer` (patched to fail) and `quick.py` has no
   `"grant"` key; mutant: with `click_ok` patched to always true the unkeyed Allow is accepted, the test asserts that,
   proving the key check is the only gate; a card whose process is retired (or whose write fails) returns
   `{ok:false, gone:true}`, publishes `grant_done` `why:"lost"`, never `"answered"`; a `grant_request` with no `agent` makes
   a card named "An agent".
   Deps: 4
   Traps: the click key is claimed and spoiled by the server (`click_ok` `:94`): `CLICK_KEY` is one process-wide secret claimed once: fetch `/api/click-key` once per server and reuse it for every Allow (a
   second claim spoils the key, answers 403 and calls `AGENT_APPROVALS.release_all`; test that on its own server); tests that
   patch `click_ok`, `GRANTS.answer` or `TOOL_PATHS` import the server in-process under `nixi_env.server_env` (temp HOME and
   runtime folder; the `CLICK.update(claimed=True)` / `s.CLICK_KEY` pattern of `test_agent_approvals.py`), the end-to-end
   route tests use the subprocess server and the real key flow, in separate test classes;
   the test server runs with `server_env` (a temp HOME and its own `XDG_RUNTIME_DIR`), never the real runtime folder or
   the live token; do not add `/api/grant` to `TOOL_PATHS`, to `quick.py` or to any voice dispatch.
   Skills: none

6. `app/server.py:12397` (`stop_proc` gains `cancel=True`), new `stop_all` beside it, `:13120` (`/api/mirror/off`), `:13615`
   (the `/api/say` mirror-off branch and its "No agent is controlling ..." shortcut), `STOP_HOOKS = []` and
   `PARTS_REQUIRED = {}` (name to `fn(p)`) near `BRIDGE_EVENTS`; `tests/test_stop_all.py`; update expectations in
   `tests/test_mirror_http.py` and `tests/test_mirror.py` (voice reply wording and `/api/mirror/off`'s extra fields only).
   Implement decision (i) exactly: ST.stopped first, then the stop ack with `ask_ack`, revoke in a thread, the report.
   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_stop_all.py test_mirror_http.py test_mirror.py
   test_cancel_fit.py test_grant_reader.py`. Reds in `test_stop_all.py`: all four parts true and `forced:0` gives `say ==
   "Control is back with you."` and `ok`; each of `grants`, `calls`, `browser`, `turn` false or missing in turn is not ok,
   names that part, carries the hint and not "back with you"; `forced:1` with every part true names a failed part and the
   hint; unknown `parts.desk:false` is named, `parts.desk:true` and `parts.future:"x"` are tolerated, a dummy `PARTS_REQUIRED["dummy"] = lambda p: True` makes a missing, `"x"` or `1` value fail and `True` pass, and `lambda p: False` leaves it optional; a dummy `STOP_HOOKS` entry is called once (and one that raises does not stop the rest), a top-level `ok:true`
   with a false part is still failed (red: read the top-level `ok`, that case fails); `Mirror.revoke` failing (fake
   ai-mirror exits 1) names "ai-mirror", and revoke and the bridge stop overlap (ack delayed 1.5 s and revoke delayed 1.5 s:
   total under 2.5 s); a fake that spawns a grandchild in its group (pid in a file) and never acks makes `stop_all()` return
   in about 3 s with the bridge and the grandchild dead, `BRIDGE.proc is None`, `GRANTS` cleared, cards closed, "the Nixi
   bridge" in `failed`, and the next `BRIDGE.start()` makes a fresh process (red: remove `kill_group`, the grandchild
   survives); with no session `BRIDGE.proc is None`, `stop_all()` returns and a `BRIDGE.start` patched to fail is never
   called and no process is spawned; with `ST.lock` held by the test thread `stop_all()` in another thread still finishes;
   with a grants fake whose `done` follows the `stop` at once the running turn's last event is `stopped`, never `result`,
   and with a no-ack kill the turn ends `stopped`, not "The nixi bridge exited." (red: set `ST.stopped` after the ack, the
   first assertion fails); `run_bridge` drains `p.q` of stale non-fatal lines (keeping `None` and a `fatal`) right before it sends a new prompt, so a stray idle `done` from
   a stopped turn cannot end the next one (test: put a `done` on `p.q` while idle, start a turn, it runs to `result`; red: no drain, the stale `done` ends it empty; a queued `fatal` survives the drain); a second `stop_all()` holding a retired `p` returns at once, not failed, and an old bridge gets one
   `cancel`, not two; with a camera/turn flag set `ST.stopped` becomes true through `stop_proc(cancel=False)` and no `cancel`
   line reaches a grants bridge while an old bridge gets `cancel`; spies show `/api/mirror/off` and the `/api/say` voice
   branch (`announce=False`, no `stop_all` bus event) call `stop_all` and `/api/stop` does not; the voice shortcut says
   "No agent is controlling your screen through Nixi's tools." and appears only when mirror is off, `GRANTS` empty and no
   turn runs; `/api/mirror/off` returns `error == say` when not ok; `parts` not a dict fails all four; an unknown part name is
   capped at 30 characters and stripped; `forced: true` and `forced: "1"` are ignored, only an int above 0 counts; stderr from
   `Grants`, `/api/grant` and `stop_all` carries none of the sentinel strings; an idle Stop followed by a normal next turn
   runs to `result` (`ST.stopped` is reset at turn start, `:14252`) and a stale `done` does not end it; no `ai-mirror` on
   PATH and a fully successful bridge stop says "Control is back with you." with `ok` true, and `live_owner() == "off"`
   skips the revoke; a fake bridge that has not yet emitted `ready` does not break `stop_all`; a hung old bridge (stdin pipe
   full, never reads) makes `stop_all()` return in about 3.5 s (`STOP_ACK_TIMEOUT` 3 plus the kill and reap; the test asserts under 4.5 s) with the group killed and "the Nixi bridge" failed, and
   `/api/mirror/off` returns.
   Deps: 4, 5
   Traps: `stop_all` never takes `ST.lock` and never calls `BRIDGE.start()`; `ST.stopped` is set before anything is sent or
   killed and only in `stop_proc`; `kill_group` uses SIGKILL and signals the group once; tests spawn only their own fake and
   grandchild and kill by recorded pid (no `pkill -f`); the fake `ai-mirror` is a script on a temp `PATH`, never the live
   `ai-mirror`; `Mirror.revoke()` must never reach the real desktop (temp HOME, temp runtime folder).
   Skills: python-development:python-resilience, python-development:python-testing-patterns

7. `app/window.py:1880` (the `"cancel"` entry), `:1690` (`_token(tries)` used with `tries=1`), a new `NixiWindow._stop_all()`;
   `tests/test_window_cancel.py` (new), expectations of `tests/test_cancel_launcher.py` only if they change: `_stop_all()`
   is a daemon thread that reads the token, POSTs `{}` to `<origin of self.url>/api/mirror/off` with `X-Nixi-Token` and
   logs a failure by class name; the `cancel` entry becomes a lambda that runs the existing page JS **and**
   `self._stop_all()`.
   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_window_cancel.py test_cancel_launcher.py
   test_cancel_fit.py`. Reds: with `urlopen` mocked the `cancel` handler POSTs `/api/mirror/off` with `X-Nixi-Token` and still
   runs the page JS (red: against `main` no POST is made); a failing POST (mock raises) is logged by class name and does
   not raise or block the page JS; a token read that returns nothing posts nothing.
   Deps: 6
   Traps: `urlopen` is mocked in every test (no socket to the live companion) and `_token` is patched or `XDG_DATA_HOME` points at a temp
   dir (`_token` reads `$XDG_DATA_HOME/nixi-companion/runtime.json`, the live token otherwise); the `cancel` lambda returns `None`
   (a truthy return makes `GLib.idle_add` repeat and post Stop again);
   `self._token(tries=1)` is the non-waiting read, never the retrying one on the main thread.
   Skills: none

8. `app/static/index.html:5009-5090` (`queueApproval`, `nextApproval` `:5020`, `answer` `:5055`, `approvalGone` `:5067`, the card
   click listener `:5077-5080`), `:3648` neighbourhood (SSE event dispatch: `grant`, `grant_done`, `grants`, `stop_all`), the
   page tick that already runs `quietNow` and the call that clears `hiddenNow` (add `grantPump()`); `tests/grant_fit.mjs`
   (new, modelled on `tests/mirror_fit.mjs`) and `tests/test_grant_fit.py` (new, modelled on `tests/test_mirror_fit.py`:
   server in a throwaway home plus headless `--disable-gpu` Chromium): implement the card, `grantHeld`/`grantPump`, the
   `a.grant` branch of `nextApproval`, `viaPointer` in the listener and `answer`, the `/api/grant` post, the `gone`/403
   handling and the `grant_done`/`stop_all` handlers per decision (k).
   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_grant_fit.py test_approve_e2e_fit.py
   test_agent_approve_fit.py`. Reds in `grant_fit.mjs`: the card names the scope in plain words, the agent and the lifetime;
   hostile `agent` text renders as text (no element); a held card (`quietNow()` true) shows only the mark and the card appears
   when `SIT.meeting` clears, `hiddenNow` the same; `grant_done` closes it; `stop_all` closes it; the card is never passed to
   `askAloud`/`enqueue` (spy) and voice-style text such as "yes" does not answer it; Allow with `isTrusted` false posts
   nothing; Enter and Space on the focused Allow button, a click with `detail` 0 and no press, and an untrusted click each
   post nothing and show "Allow needs a click" (red: drop the `viaPointer` test, the key cases post Allow); a real pointer
   press and click with a pointer record posts Allow with the click key; the same keys on Deny post Deny; a missing `agent`
   shows "An agent"; a `{ok:false, gone:true}` reply closes the card and a 403 leaves it up; a re-emitted `grant` for a shown, a queued and a held id adds no second card (red: no id dedupe, the extra card shows after the first is answered); a non-grant approval card keeps
   today's rule (existing tests pass unchanged); the grant card has no `#apTerm` button (hidden) and its 403 keeps the card up with `a.sent` false (red: name the field `agent`, the terminal button shows and a 403 closes the card); Escape and `n` post `deny`, and `answer('yes')`, `answer('always')` and a voice-style answer post nothing on a grant card.
   Deps: 4, 5
   Traps: headless `--disable-gpu` Chromium only (a GPU Chrome preview hung the AMD GPU and crashed Hyprland twice); the
   fit test starts its own server with `server_env` and never the live companion; all server text goes through
   `textContent`; a grant is never passed to `askAloud` or the microphone; do not touch non-grant approval behaviour; the
   browser tests skip without chromium, so run them where it exists and add no skip-list entry.
   Skills: frontend-design, ui-design:accessibility-compliance

9. `app/static/index.html:2756-2757` (`mirKind`, `MIR_TXT`), `:2694-2695` (mood), `:2369`, `:2694`, `:3216`, `:3248-3250`, `:3254-3255`, `:3258-3260`, `:3553`,
   `:3527`, `:3548-3562` (`mirSet`, `mirRevoke`, mark and bar clicks), `:5615-5640` (`layoutMenu`), `:6875`, `:6940-6941`,
   `:6986` (the `MIR.owner` reads), `:1319` (the ai-mirror Settings row); `tests/grant_fit.mjs`, `tests/mirror_fit.mjs` and
   `tests/test_mirror_fit.py` (expectations `'agent'` to `'screen'` only): add `GR`, `grSet`, `ctlEdge`, `mirScreen`, the new
   `mirKind`, `MIR_TXT`, the mood mapping, the mark rendering for `screen`/`agentdesk`/`pending`, the grant-pending line
   in `mirSet`, the menu rule, the `#mirStopBtn` Stop button wired to `mirRevoke`, and `mirRevoke` no longer toasting for the
   `stop_all` event path.
   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_grant_fit.py test_mirror_fit.py test_cancel_fit.py
   test_desktop_agents_fit.py`. Reds in `grant_fit.mjs`: with no grant events `mirKind()` equals today's value for each
   `MIR` and the Stop button is present (red: against `main` there is no Stop button); a table over `MIR` x `GR` gives
   `screen` over `agentdesk` over `pending` over `watch`, `MIR.owner==='pending'` with `agentDesktop` true is `agentdesk`,
   `foreground` alone is `screen`, and the texts equal the three strings; `mirKind()` is non-empty for `agentdesk` at the
   halo, `wxAside` and the `!`-mark hide read sites; an idle `grants` event with `agentDesktop:true` changes the mark within
   one frame and an all-false `grants` clears it; a bridge-exit event clears it; a reload re-emits state; the mark, bar
   button, menu entry and Settings Stop button each post `/api/mirror/off` and the `stop_all` event drives the happy and
   failed lines; the pending text for a grant is not the ai-mirror dialog line while a bare `MIR.owner==='pending'` still shows
   it; preview: headless `--disable-gpu` Chromium screenshots of `screen`, `agentdesk` and `pending` saved under the test's
   temp dir, asserting the ring, pointer and dot attributes differ and the mark is inside the window; with only `GR.foreground` true (no
   ai-mirror owner) the body class, the `#mirBar` ring, `calmCheck`, the input region and the mark's title and aria-label
   all show the `screen` state, and with `GR.agentDesktop` or `GR.pending` the mark is clickable (red: against the
   `MIR.owner` reads they stay empty or unclickable).
   Deps: 8
   Traps: no new animation or filter on the marks (the amber ring-and-dot is reused); headless `--disable-gpu` only; every
   `mirKind()` comparison to `'agent'` must be found by search before the edit (`:3248` is the known one) and the page
   `nixiCmd('cancel')` handler (`:6846`) stays as is; screenshots go to the test's temp dir, not the repo.
   Skills: frontend-design, ui-design:accessibility-compliance

10. `app/static/index.html:3823` (the trust text), `tests/test_grant_fit.py` (the wording tests): replace the text with the
    copy in decision (k) (drop "a later"). Wording tests: the trust text lacks "a later", contains "A shell command you approve
    can still act as you", and none of the forbidden list ("your screen is safe", "no agent can", "nothing can",
    "guaranteed", "always protected"); a source scan of `index.html`, `quick.py` and `server.py` strings that mention
    `control` or `grant` finds none of the forbidden claims. README.md, SECURITY.md and flake.nix staying untouched is a review check of the PR
    diff, not a unit test (a unit test errors without a local `main` ref and would fail every later PR that edits them).
    → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_grant_fit.py`. Red: run the wording tests before
    the edit; the "a later" and caveat assertions fail on `main`.
    Deps: 8
    Traps: README, SECURITY.md and the `keys.cancel` flake assertions belong to A4's plan step 8 in nixi-nixarchy and are not
    edited here; no sentence may claim more than brokered tools.
    Skills: humanizer (wording only)

11. Whole suite and leftovers (`tests/test_bridge.py`, `tests/test_steer_bridge.py`, `tests/test_desktop_agents.py`,
    `tests/test_desktop_agents_fit.py`, `tests/test_cancel_launcher.py`, `tests/test_cancel_fit.py`, `tests/cancel_fit.mjs`,
    `tests/test_mirror_http.py`, `tests/test_mirror.py`): update only expectations that the reader, the voice reply wording
    and `/api/mirror/off`'s extra fields change; no new logic. Run `graphify update .` after the code steps if a graph
    exists in the checkout.
    → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py` (the whole runner), green with no new skip-list entries; also run the four
    `test_bridge.py` cases that CI skips (they need `NIXI_SRC`, a nixi-nixarchy checkout) once by hand against the real old
    bridge and record the result in `## Evidence`.
    Deps: 1, 2, 3, 4, 5, 6, 7, 8, 9, 10
    Traps: the whole runner starts many servers: it runs only with the per-test temp HOME the runner sets, never with the
    real HOME or live `XDG_RUNTIME_DIR`; if a test needs a changed expectation for a reason outside this list, record a
    deviation in the same commit.
    Skills: none

## Post-merge

Not run by the tests and needs the owner's OK before any build or deploy (A4 plan Post-merge 3 holds them): on p620, the
hung-bridge `killpg` orphan case (a hung bridge that holds a child, then Stop) the escaped-grandchild case (a `setsid` child that keeps the bridge's stdin read end open, so the write never gets EPIPE and
holds `BRIDGE.lock`; a pre-existing weakness that `kill_group` cannot reach, recorded as a known gap, not tested) and the
three marks on the live desktop.
Nothing here is deployed by this plan. Folder plugins copied into `~/.local/share/nixi-companion/plugins` are not touched
by this change. This half merges before #195; #195 registers its hooks (decision (j)) on top.

## Tests

From the repo root, each through the CI runner (a glob argument is matched in `tests/`):

- `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_grant_reader.py test_grant_route.py test_stop_all.py test_window_cancel.py test_grant_fit.py`: all green, each red from the steps shown to fail first.
- The existing tests whose expectations change: `test_mirror_http.py`, `test_mirror.py`, `test_bridge.py`, `test_steer_bridge.py`, `test_desktop_agents*.py`, `test_cancel_*.py`, `test_mirror_fit.py`, `test_approve_e2e_fit.py`, `test_agent_approve_fit.py`.
- `nix develop .#ci -c python3 -B .github/ci/run_tests.py` (everything): green.
- Stated gap: `test_bridge.py` cases 1 to 4 need `NIXI_SRC` and are on `.github/ci/skips.txt`, so CI never runs the reader against
  a real bridge. Step 2 adds `tests/fixtures/old_bridge_transcript.jsonl` (a real old bridge's `ready`, `text`, `done` and
  `ack` lines, recorded once by hand with `NIXI_SRC` set) replayed through the fake, and step 11 runs the four skipped cases by hand.
- A headless `--disable-gpu` preview of the three marks (inside `test_grant_fit.py`), never a GPU browser.
- Against the real A4 bridge once its stdin `grant` handler merges: one manual check that a click on Allow reaches the broker (step 1's pin), run in a temp HOME with its own `XDG_RUNTIME_DIR`.

## Rollback

Revert the commits of this branch (docs commits aside); every change is in `app/server.py`, `app/window.py` and
`app/static/index.html` plus new test files, with no data migration and no config or state-file format change. An old
bridge keeps working: without `ready.grants` the companion behaves as today, so the companion half can be reverted while
A4's bridge half stays merged, and the reverse also holds (the bridge ignores a companion that never sends `grant` or
`stop`). If only `GRANT_ANSWERS` is wrong, change that one constant.

## Deviations

- Step 2: `tests/test_consent.py` (not in `files:`) needed changed expectations only. Its `FakeProc` models a bridge by
  `stdout`; it now also carries `q` (its lines, then `None`) because `run_bridge` reads `p.q`, and `BridgeWriteTest.setUp`
  patches `Bridge._read` because its fakes are live bridges whose `stdout` ends after one line, and the reader retires a bridge at
  that end. No assertion changed.
- Step 2 (manager's miss): the step-2 commit c878c4d ran only the plan's listed check and broke `tests/test_desktop_agents.py`
  and `tests/test_offer_mechanic.py` (the latter hung). Step 3 repairs both; from step 3 on, every step runs the files its
  change touches, not only the listed check.
- Step 3: both group kills (`Bridge.kill_group`, and `close()`'s fallback) send one `killpg` SIGKILL, per the A4 diff
  review's F6 directive; `close()`'s fallback was SIGTERM then SIGKILL. `tests/test_desktop_agents.py` expects `-SIGKILL`.
- Step 3: `tests/test_memory_bridge.py` and `tests/test_offer_mechanic.py` (not in `files:`) get changed expectations only:
  their helpers now answer through `Bridge.ask_ack`. `send_bounded` and `STOP_ACK_TIMEOUT` stay for step 6.
- Step 4: `tests/test_call.py` (not in `files:`), changed expectation only: the SSE connect list gains `grants` after `mirror`
  (decision (g)'s re-emit).
- Step 4: `Grants.answer` and `close_cards` land in step 4, not step 5: they are in decision (g) and step 4's tests (answer
  while `BRIDGE.lock` is held; `gone` closing cards) need them. Step 5 adds only the route and its tests.
- Step 4: `Grants.on_end` pops a card only when it belongs to the ending process, and `Grants.gone` closes only the gone
  process's cards (`close_cards(proc=p)`), so a retired bridge cannot close a newer bridge's card with the same id. Same
  effect as the plan's wording while one bridge runs.
- Step 4: "a raising `Grants.gone` does not stop the sentinel" has no separate test: `BRIDGE_GONE` holds the bound method, and
  step 2's `test_raising_gone_callback_does_not_stop_the_sentinel` covers any raising callback.
- Step 5: the end-to-end route tests run a real `ThreadingHTTPServer` on the in-process `Handler` (temp HOME via
  `nixi_env`, real HTTP, the real `/api/click-key` flow), not the subprocess server: the subprocess takes its bridge from
  the build-time `NIXI_BRIDGE` constant, so it cannot run the fake bridge.
- Step 5: the voice-phrase test posts to `/api/quick` as well as `/api/say`: the voice "mirror off" branch lives in
  `/api/quick` (`/api/say` is text to speech). Step 6's `/api/say` mention means `/api/quick`.
- Steps 2 to 5 (manager's miss, repaired in step 6): since step 2, `tests/test_show_agent.py`, `test_stage_actions.py` and
  `test_timing_desktop.py` hung on `run_bridge`'s `p.q` (their fake procs are bare `mock.Mock(stdout=...)`), and step 6's
  drain made `test_lang.py`, `test_location.py` and `test_plugin_stage.py` hang too. The step checks did not run them.
  Step 6 adds `nixi_env.TurnLines` (a fake one-turn reader queue) and moves all six to `mock.Mock(q=TurnLines(...))`.
- Step 6: "no bridge turn is running" (the voice shortcut) is read as `ST.lock.locked()` being false.
- Step 6: `Bridge.send_bounded` returns the send's own result (True, or False when refused or failed) and None while the
  write is still blocked; the plan says "False when the write has not returned". `stop_all` needs the three apart, so a
  refused write to a retired old bridge is neither failed nor killed.
- Step 6: a `fatal` in place of the stop ack gets `kill_group` and names the bridge part; the plan does not cover it.
- Step 6: a `PARTS_REQUIRED` predicate that raises counts as required (fail closed), logged by class name only.
- Step 6: tests outside `files:`, changed expectations only: `test_consent.py`, `test_offer_mechanic.py`,
  `test_steer_bridge.py`, the six files above, and `tests/nixi_env.py` (`TurnLines`). All model the reader queue that
  `run_bridge` now drains.
- Step 6: the plan's "per-process caps" red (a retired grants:true bridge and a grants:false successor) has no separate test:
  `stop_all` reads `p = BRIDGE.proc` once and uses only that `p.caps`.
- Step 7 (incident during the worker's first run): the first draft of `tests/test_window_cancel.py` patched a stale
  `urllib.request` (test_window_token's `sys.modules` patch leaves another module object behind), so two real POSTs to
  `/api/mirror/off` reached the live companion on 127.0.0.1:47777 with the fake token "tok" and got an HTTPError back (the
  token check refuses an unknown token before routing). The test now patches `window`'s own `urllib.request` and uses
  port 9 (discard), so an unpatched post reaches no companion.
- Step 7: the tests drive the window's real command-socket loop (the cancel entry exists only inside it), the page-JS stub
  returns None as the real one does, and the post waits up to 20 s (`stop_all` can take the 3 s ack plus the 10 s
  revoke); the plan names no limit.
- Step 8: the page handles the `stop_all` event now, while `mirRevoke` keeps its own line until step 9 changes it: between
  steps 8 and 9 a mark click says "Control is back with you." twice. Step 9 removes the second line.
- Step 8: `GR` and `grSet` are added as state only (step 9 draws from them); a turn's end keeps open grant cards; Space and
  Enter on a focused grant-card button press that button and do not start push-to-talk (so "Space on Deny posts deny"
  holds); the 403 line reads "on Allow"; `grantPump` rides the existing 400 ms tick.
- Step 9: the agentdesk ring is steady (no expanding pulse). The plan says both "steady" and "agentdesk and pending keep the
  pending pulse rules"; with the pulse, agentdesk and pending draw identically and the plan's preview diff check cannot
  pass. No new animation was added.
- Step 9: `mirRevoke` speaks only when the request fails, and a reply without `say` counts as failed (a 403 never reaches
  `stop_all`, so no event follows). This removes step 8's doubled "Control is back with you."; a check asserts each of the
  four Stop entries says it once.
- Step 9: `ctlEdge` gives no caption, restore or poke while a held grant (quiet or hidden) is the only reason for pending,
  so a held card stays "the mark only"; `#mirBar`'s region reads the `mir-agent` class (what the CSS shows), not
  `mirScreen()`; the "reload re-emits state" check reads a fresh `/api/events` stream instead of reloading the page;
  test_grant_fit loads `?native=1` so the region can be read.
- Step 9: `tests/voice_fit.mjs` (not in `files:`): its `/api/mirror/off` stub now delivers the `stop_all` event, like
  mirror_fit's, because the spoken line comes from that event.
- Step 10: `tests/offer_mechanic_fit.mjs` (not in `files:`) pinned the old trust words; its expectations now check the new
  copy's parts.
- Diff review fixes (claude-diff r1 F1, F2, F3, F7), beyond the plan's wording:
  - `ask_ack` on a bridge already marked gone by a `fatal`: if it is still `BRIDGE.proc`, its group is killed (it may never
    answer); `Grants._live` also ignores events from a gone bridge.
  - `stop_all` kills the group of a bridge whose leader is dead but not yet retired (decision (e)'s reaped-leader case).
  - `Grants.answer` refuses Allow for an `unknown` scope (route 403, card kept for Deny); decision (g) had it page-only.
  - `NixiWindow._stop_all` posts to `http://127.0.0.1:<port>`, the token's own origin, like `_hand_token`.
- Step 11: no expectation changed beyond steps 1 to 10's; `graphify update .` not run, because the checkout has no
  `graphify-out/` (the plan runs it only if a graph exists).

## Evidence

Filled while implementing: one line per hand-run red and per hand-run `NIXI_SRC` case.

- 1: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_grant_reader.py` → 1/1 files passed (run=3)
- 1 red: the same command before the server.py edit → KeyError 'NIXI_GRANT_CARD', no GRANT_ANSWERS; FAILED (errors=2), 0/1 files passed
- 2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_grant_reader.py test_bridge.py test_steer_bridge.py test_consent.py` → 4/4 files passed (test_grant_reader 17 tests)
- 2 red: the same test_grant_reader.py against c2ffc1e's app/server.py → FAILED (errors=12): no reader, no `p.caps`, no `close(only=)`
- 2: tests/fixtures/old_bridge_transcript.jsonl (6 lines; no path, id, token or user text)
- 1: GRANT_ANSWERS matches A4's stdin handler on feat/251-grant-broker (bridge/bridge.js, committed a98437c): string id, answer "allow" or "deny"; no contract request needed
- 3: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_grant_reader.py test_desktop_agents.py test_bridge.py test_memory_bridge.py test_offer_mechanic.py test_steer_bridge.py test_consent.py` → 7/7 files passed (run with step 4 in the same tree)
- 3 red: test_grant_reader.py against c878c4d's app/server.py (step 3's AckTest only) → FAILED (errors=18): no `ACK_TIMEOUT`, `ask_ack` or `kill_group`
- 4: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_grant_reader.py test_desktop_agents.py test_bridge.py test_memory_bridge.py test_offer_mechanic.py test_steer_bridge.py test_consent.py test_call.py test_meeting_quiet.py` → 9/9 files passed (test_grant_reader run=50)
- 4 red: the same test_grant_reader.py against c878c4d's app/server.py, in a scratch copy → FAILED (errors=33), 0/1 files passed
- 4 red: `Grants._live` without the caps check (scratch copy) → FAILED (failures=1), test_old_bridge_opens_no_card
- 5: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_grant_route.py test_grant_reader.py test_agent_approvals.py test_approvals.py test_consent.py test_mail.py test_phone_flux_more.py` → 7/7 files passed (test_grant_route run=10)
- 5 red: test_grant_route.py against e5258db's app/server.py, in a scratch copy → FAILED (failures=16)
- 5 red: Allow without the `click_ok` check (scratch copy) → FAILED (failures=6)
- 6: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_stop_all.py test_mirror_http.py test_mirror.py test_cancel_fit.py test_grant_reader.py test_grant_route.py test_consent.py test_offer_mechanic.py test_show_agent.py test_timing_desktop.py test_lang.py test_location.py test_plugin_stage.py test_stage_actions.py test_steer_bridge.py test_desktop_agents.py test_memory_bridge.py test_call.py test_bridge.py` → 19/19 files passed (test_stop_all run=32)
- 6 red: ask_ack's timeout closing with `close(only=p)` instead of `kill_group(p)` (scratch copy) → FAILED (failures=2): test_no_ack_kills_the_group_and_clears_the_grants, test_second_stop_with_a_retired_bridge_returns_at_once
- 6 red: `stop_failed` returning no failures when the top-level `ok` is true (scratch copy) → FAILED (failures=10)
- 7: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_window_cancel.py test_cancel_launcher.py test_cancel_fit.py test_window_token.py` → 4/4 files passed
- 7 red: the cancel entry without `and None` (scratch copy) → FAILED (failures=2)
- 8: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_grant_fit.py test_approve_e2e_fit.py test_agent_approve_fit.py test_cancel_fit.py test_mirror_fit.py test_desktop_agents_fit.py` → 6/6 files passed (headless Chromium, its own server on a free port)
- 8 red: grantAnswer's Allow without `viaPointer===true` (scratch copy) → test_grant_fit FAILED (failures=1): "Enter on the focused Allow posts nothing", "Space on the focused Allow posts nothing", "answer('yes') ... post nothing on a grant card", "a real pointer press and click posts Allow" fail
- 9: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_grant_fit.py test_mirror_fit.py test_cancel_fit.py test_desktop_agents_fit.py test_voice_fit.py test_approve_e2e_fit.py test_agent_approve_fit.py` → 7/7 files passed
- 9 red: test_grant_fit.py and test_mirror_fit.py against aa426c1's index.html (scratch copy) → both FAILED: no Stop button (TypeError reading textContent of null); "pending: mark drawn inside the window" and "agent: mark drawn inside the window" fail
- 10: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_grant_fit.py test_mirror_fit.py test_offer_mechanic_fit.py test_offer_mechanic.py` → 4/4 files passed
- 10 red: test_grant_fit.py against b7d561a's index.html (scratch copy) → FAILED (failures=1): test_trust_text, "'a later' unexpectedly found"
- 11: `nix develop .#ci -c python3 -B .github/ci/run_tests.py` at 31d5467 → 151/154 files passed, no new skip-list entries; the three failures are TIMEOUT 300 s in test_accessories_fit.py, test_character_fit.py and test_new_character_fit.py
- 11: the same three files on the branch base fe8c36e (`git archive`, scratch copy) → 0/3 files passed, the same TIMEOUT 300 s: they predate this work
- 11: `NIXI_SRC=<nixi-nixarchy checkout at 8c120ed, the pre-A4 bridge> nix develop .#ci -c python3 -B .github/ci/run_tests.py test_bridge.py` → 1/1 files passed (run=4, skips=0)
- 11: review fixes: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_stop_all.py test_grant_route.py test_grant_reader.py test_window_cancel.py` → 4/4 files passed; the new F1, F2 and F3 tests against cad9be0's app/server.py (scratch copy) → FAILED, 0/2 files passed
- O1: tests/test_grant_reader.py (NIXI_GRANT_CARD=1, ready.grants and caps, old-bridge transcript: no card, Stop sends cancel) and tests/test_stop_all.py `test_old_bridge_gets_one_cancel`; 151/154 full suite at 31d5467 (step 11)
- O2: tests/test_grant_reader.py (one reader, BRIDGE_EVENTS, acks by id, EOF, fatal and close clear the grants) → 50 tests passed (step 4)
- O3: tests/grant_fit.mjs with tests/test_grant_fit.py (card wording, never spoken, held cards, closed by grant_request_end and Stop) → passed (steps 8 and 9)
- O4: tests/test_grant_route.py (click key, Deny, unknown and retired ids, TOOL_PATHS, voice phrases, unknown-scope Allow) → 11 tests passed (step 5 and the review fixes)
- O5: tests/test_stop_all.py (35 tests: report from parts, parallel revoke, 3 s ack, group kill, entry points) → passed (step 6 and the review fixes)
- O6: tests/grant_fit.mjs mark states and screenshots, tests/mirror_fit.mjs → passed (step 9)
- O7: tests/test_grant_fit.py `GrantWording` → passed; `git diff --stat origin/main..HEAD -- README.md SECURITY.md flake.nix` at b035363 → empty (step 10)
- O8: every step's `- n red:` line above, the grandchild proof in `test_no_ack_kills_the_group_and_clears_the_grants`, the wording tests and the headless (--disable-gpu) page fits

## Review triage

- codex-plan r1: not obtained (codex quota exhausted, run c0a5f8da quota_exhausted, 2026-12-23; a fresh Opus reviewer stood in)
- claude-plan r1: 20 findings
- claude-plan r1 F1 crash window while the bridge starts (caps, q, waiters, wlock set only after ready) => fixed (dc006b7): state created before `self.proc` is published, decision (b); step 2 test
- claude-plan r1 F2 kill_group returncode guard contradicts its own red test => fixed (dc006b7): guard dropped, `p.group_killed` flag, decision (e) and step 3
- claude-plan r1 F3 Stop can hang on an old bridge (cancel sent on the calling thread) => fixed (dc006b7): `Bridge.send_bounded` plus `kill_group`, decision (i) steps 3 and 4, hung-old-bridge test in step 6
- claude-plan r1 F4 close(only=p) check is not atomic => fixed (dc006b7): the check is repeated inside `self.lock`, decision (d), forced-interleaving test in step 2
- claude-plan r1 F5 false failure when ai-mirror is absent => fixed (dc006b7): revoke skipped when not installed or `live_owner()` is off, decision (i) step 2, tests in step 6
- claude-plan r1 F6 `tools/test_nixi.py` does not exist in this repo (checked: no `tools/` directory) => fixed (dc006b7): removed from O8, step 11 and Tests
- claude-plan r1 F7 permanent git-diff test fails future PRs => fixed (dc006b7): now a review check of the PR diff, not a unit test (O7, step 10)
- claude-plan r1 F8 lock discipline unstated, check-then-publish race => fixed (dc006b7): lock rules bullet in decision (g), `BRIDGE_GONE` outside `BRIDGE.lock` in (d), interleaving tests in step 4
- claude-plan r1 F9 stop 2 s timeout equals the bridge's own 2 s budget => fixed (dc006b7): intent and spec amended to 3 s (685a44b), STOP_ACK_TIMEOUT = 3
- claude-plan r1 F10 O6 not carried everywhere (body classes, CSS, calmCheck, regions, title) => fixed (dc006b7): new `mirPaint()` bullet in decision (k) and step 9 tests
- claude-plan r1 F11 wrong test traps in steps 5 and 7 => fixed (dc006b7): one process-wide click key, in-process import for patched tests, `_token` and `XDG_DATA_HOME`, lambda returns None
- claude-plan r1 F12 one malformed line can kill the reader => fixed (dc006b7): whole per-line body in `try/except`, decision (c), unhashable-line test in step 2
- claude-plan r1 F13 duplicate cards on SSE re-emit => fixed (dc006b7): dedupe by id in the `grant` handler, decision (k), step 8 test
- claude-plan r1 F14 tiers of steps 1 and 11 (and 10) graded light => fixed (dc006b7): all three are standard
- claude-plan r1 F15 patched clock cannot shorten a queue timeout => fixed (dc006b7): `ACK_TIMEOUT` and `STOP_ACK_TIMEOUT` constants, step 3 test and per-file deadline note
- claude-plan r1 F16 reds are source mutants the runner cannot run, Evidence empty => fixed (dc006b7): in-test monkeypatch mutants, hand-run reds recorded in `## Evidence` (rule added)
- claude-plan r1 F17 missing tests for carried spec bullets => fixed (dc006b7): added to step 6 (error == say, parts not a dict, name cap, bool forced, logging, idle Stop then next turn)
- claude-plan r1 F18 old-bridge compatibility only against the plan's own fake => fixed (dc006b7): recorded transcript fixture replayed in step 2, the four `NIXI_SRC` cases run by hand in step 11, gap stated in Tests
- claude-plan r1 F19 the `answer` pin cannot be closed from this side => fixed (dc006b7): step 1 raises the contract on #251 when A4's handler is unmerged and the strings are pinned by a test; the pin itself stays open until A4 merges
- claude-plan r1 F20 escaped grandchild holding the stdin read end (pre-existing) => fixed (dc006b7): recorded as a known gap in Post-merge for the p620 desk check; no code change (a non-blocking send is out of this issue's scope)
- claude-plan r2: 16 findings
- claude-plan r2 F1 ask_ack drops a fatal's message, so the 502 loses "fixture fatal" => fixed (2b5a08d): `ask_ack` returns the fatal dict, helpers branch on `type`, step 3 test keeps `test_desktop_agents.py:197-208`
- claude-plan r2 F2 helpers race the reader's close and `BRIDGE.close()` is unscoped => fixed (2b5a08d): helpers use `close(only=p)` and return only after `p` is reaped, decision (d) and (e), step 3 test
- claude-plan r2 F3 `a.agent` marks the grant card as an agent card (terminal button, 403 path) => fixed (2b5a08d): field `who`, `#apTerm` hidden, grant branch before any `a.agent` check, step 8 reds (checked: `:5033`, `:5062`, `:5081`, `:5429` test `a.agent`)
- claude-plan r2 F4 `PARTS_REQUIRED` and `STOP_HOOKS` undefined => fixed (2b5a08d): `PARTS_REQUIRED` name to `fn(p)`, exact-`True` rule, `STOP_HOOKS` list of `fn()`, #195's `desk` entry, dummy-entry test in step 6
- claude-plan r2 F5 a stray idle `done` can end the next turn => fixed (2b5a08d): `run_bridge` drains `p.q` before a prompt (keeps `None` and `fatal`), decision (e), step 6 test
- claude-plan r2 F6 (L1) mark pointer-events reference wrong => fixed (2b5a08d): `index.html:3250` (`:3260` is the agent mark), also `:3249`, `:3254`, `:3255`, `:3553` listed in (k) and step 9
- claude-plan r2 F7 (L2) `answer()` for a grant could turn `yes`/voice into Allow => fixed (2b5a08d): Escape and `n` map to deny, `yes`/`always`/voice never Allow, decision (k), step 8 test
- claude-plan r2 F8 (L3) BRIDGE_GONE callbacks not idempotent => fixed (2b5a08d): per-proc `p.gone` flag via `Bridge._gone(p)`, decisions (b) and (d), step 3 test
- claude-plan r2 F9 (L4) `cancel=False` ambiguity => fixed (2b5a08d): suppresses only the bridge cancel, a non-bridged `ST.proc` is still killed, decision (i)
- claude-plan r2 F10 (L5) ask_ack kills on a just-landed ack => fixed (2b5a08d): one re-check of the waiter after `Empty` before `kill_group`, decision (e), step 3 test
- claude-plan r2 F11 (L6) a retired-proc `close(only=p)` still cancelled approvals => fixed (2b5a08d): `cancel_all` and `BRIDGE_GONE` only when the call retired a proc or `only` is None, decision (d), step 3 test
- claude-plan r2 F12 (L7) step 1 red claim wrong => fixed (2b5a08d): `NIXI_GRANT_CARD not in NOT_PASSED` passes on `main` (checked: no test or source mentions it); only the env assertion is the red
- claude-plan r2 F13 (L8) hung-old-bridge timing => fixed (2b5a08d): about 3.5 s with `STOP_ACK_TIMEOUT` 3, test bound 4.5 s, step 6
- claude-plan r2 F14 (L9) `state_info` reads `BRIDGE.proc` twice => fixed (2b5a08d): one local `p`, decision (g)
- claude-plan r2 F15 (L10) `Mirror.revoke` line => fixed (2b5a08d): `server.py:916` (checked)
- claude-plan r2 F16 (L11) old-bridge transcript fixture could leak => fixed (2b5a08d): synthetic prompt, temp HOME, reviewed and scrubbed before commit, step 2
- codex-diff r1: not obtained (codex quota exhausted, run 8da970a7 quota_exhausted, 2026-12-24; a fresh Opus reviewer stood in)
- claude-diff r1: 7 findings
- claude-diff r1 F1 ask_ack returns None at once for a bridge gone by a fatal but still live, so Stop says control is back while its group lives; its later grant events are stored => fixed (31d5467)
- claude-diff r1 F2 stop_all skips a bridge whose leader is dead but not retired, leaving a grandchild acting => fixed (31d5467)
- claude-diff r1 F3 the server forwards Allow for an unknown scope; only the page hides the button => fixed (31d5467)
- claude-diff r1 F4 step 11's whole-suite run and the NIXI_SRC cases are missing from Evidence => fixed (ec5e37e)
- claude-diff r1 F5 no tests for a fatal in place of the stop ack, a Stop after a fatal, or a dead leader with a live grandchild => fixed (31d5467)
- claude-diff r1 F6 a turn started between stop_proc(cancel=False) and the bridge acting on stop is cancelled and may end as an empty result => rejected: decision (i) keeps stop_all off ST.lock on purpose; run_bridge drains stale lines before each prompt, and a turn begun inside Stop's 3 s ack window being stopped is what Stop means; unverified by the reviewer
- claude-diff r1 F7 the window's stop posts the token to self.url's host, not the 127.0.0.1 origin the token code pins => fixed (31d5467)
