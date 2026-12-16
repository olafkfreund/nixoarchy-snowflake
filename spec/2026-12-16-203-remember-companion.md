---
status: approved
issue: 203
intent: intent/2026-12-16-203-remember-companion.md
---

# Spec: "Remember that…" works in Nixi mode (companion half)

Sections 3 and 4 of nixi-nixarchy's approved `spec/2026-12-16-248-remember-in-nixi-mode.md`, plus the
WhatsApp refusal this intent's constraints add. The bridge side is merged (olafkfreund/nixi-nixarchy#252):
`{"type":"remember","text":…}` answers `{"type":"ack","of":"remember","ok":true}`, or `ok:false` with a
`message` ("Nothing to remember", "LEARNED.md is a link, so nothing was saved", or the write error)
(`bridge/bridge.js:1011-1016`). It needs no turn or session and works at any trust level.

## Design

### 1. `app/server.py`: `bridge_remember(text)`, beside `bridge_trust` (`server.py:11088-11111`)

The same shape as `bridge_trust`, which is the existing pattern for a request that talks to the bridge outside a
turn:
- `p = BRIDGE.start()`. An `OSError` returns `(False, "Couldn't start the nixi bridge: <error>")`.
  `BRIDGE.start()` returns at once when the bridge runs. From cold it waits up to 30 s for `ready`
  (`server.py:7600-7611`).
- `BRIDGE.send({"type": "remember", "text": text})`, then read `p.stdout` under `threading.Timer(10, p.kill)`:
  - skip lines that are not JSON;
  - check each message in this order, as `bridge_trust` does (`server.py:11101-11109`): an `ack` with
    `of == "remember"` returns its answer; a `fatal` ends the read; anything else (a `status`, an `ack` for `trust`)
    is skipped. A `fatal` that arrives before the ack wins: the call fails and never reads past it;
  - `ack` for `remember`: cancel the timer; return `(True, "")` when `ok`, else
    `(False, message or "Couldn't save that.")`;
  - `fatal`, or EOF (the timer killed it): cancel the timer, `BRIDGE.close()`, and return
    `(False, "The nixi bridge stopped before it saved that.")`.
- The caller holds `ST.lock` for the whole call. It is never taken inside.

### 2. `app/server.py`: `/api/memory` when `BRIDGED` (`server.py:12478-12489`)

At the top of the existing branch, before today's standalone code:
- `op == "add"`:
  1. `text = " ".join(str(b.get("text", "")).split())`. Empty, or only a pointing word (`that`, `this` or `it`,
     with any trailing `.`/`!`, any case): 400 `{"added": False, "error": "What should I remember?"}`. The page's
     `MEM_ADD` turns a bare "Remember that." into the fact `"that"` (`index.html:4807, 4859`), and the bridge would
     save it. Standalone mode keeps today's behaviour, as O4 requires.
  2. `whatsapp.mentions(text, lang.active)`: 400 `{"added": False, "error": "I don't keep notes about your
     WhatsApp contacts."}`. Same rule as `mem_add` (`server.py:650`). Nothing is sent to the bridge.
  3. `ST.lock.acquire(timeout=0)`, the same call as the `/mechanic` and `/guide` pass-through
     (`server.py:12689-12690`): the turn's reader owns the bridge's stdout. Busy: 409
     `{"added": False, "error": "still working on the last one"}`.
  4. `try: ok, err = bridge_remember(text) finally: ST.lock.release()`. Return `{"added": ok}`, plus `"error": err`
     when not `ok`.
  `memory.json` is never read or written.
- Any other op (`del`, `clear`, `list`): 403 `{"error": "off in nixi mode"}`, like `/api/capture`.
- Not bridged: unchanged.

### 3. `app/static/index.html`: the `MEM_ADD` handler (`index.html:4859-4861`)

- Remove `!info.bridge` from the guard. `!question` stays (line 4855), so text ending in `?`, "remember what…"
  and "do you…" never reach the add.
- After the reply arrives: set `info.memory_count=r.items.length` only when `Array.isArray(r.items)`.
- `r.error` set: `replyLocal(r.error)` and `poke('sad',1300)`. Otherwise today's reply: "Got it — I'll remember
  that." when `r.added`, else "I already had that one!", with `poke('wink',1300)`.
- `MEM_DEL` (line 4862) keeps `!info.bridge`. `MEM_SHOW` (line 4872) is unchanged: "What do you remember?"
  still opens the memory panel, whose `list` now gets the 403 in Nixi mode.

## Alternatives rejected

- **Write `LEARNED.md` from the companion.** The bridge owns that file, its modes, its symlink refusal and its
  write queue. Two writers would race.
- **Send the fact as an agent turn.** Slow, costs tokens, and at Guide the agent's own `LEARNED:` lines are
  blocked by design.
- **Wait for the lock instead of answering 409.** A turn can hold it for minutes; the page would hang with no
  reply. The trust pass-through answers 409 for the same reason.
- **A shared helper for `bridge_trust` and `bridge_remember`.** Two callers of a 20-line pattern; the refactor
  would touch working trust code for no user-visible gain.

## Risks

- **A wrong lock path stalls every turn.** Any return that skips `ST.lock.release()` leaves Nixi stuck at "still
  working" until a restart. The `try`/`finally` and a test that takes the lock again after each outcome cover it.
- **The reader eats a message meant for someone else.** Between turns the bridge may emit a `status`. Like
  `bridge_trust`, the reader drops it. Nothing waits on those between turns.
- **The lock is held up to 40 s** on a cold bridge (30 s start, 10 s ack). A turn started then gets "still working
  on the last one". After a timeout the bridge is killed, and the next turn starts a new one.
- **Deploy order.** p620 needs the bridge (#252, merged) before this change; otherwise the add times out and says
  the bridge stopped. Bump `nixi` with or before `nixi-companion`.
- Hosts: p620 and razer (via p620). p510 only with the owner's OK.

## Verification

- **O1.**
  - `tests/test_memory_bridge.py`, under `_ServerEnv` (throwaway HOME), handler called as in
    `tests/test_media_phrases.py`, `BRIDGE` mocked, `BRIDGED` patched: the add sends exactly
    `{"type":"remember","text":"I use Thunderbird"}`, returns `{"added": true}`, creates no `MEM_PATH`, and leaves
    `ST.lock` free. A `status` line and a `trust` ack before the `remember` ack are skipped. The mocked bridge
    checks that `ST.lock` is held while it is started, sent to and read.
  - `tests/remember_fit.mjs`: in Nixi mode the phrase posts `/api/memory` `{op:"add",text:"I use Thunderbird"}` and
    says "Got it — I'll remember that."
  - Desk check on p620, at Guide and at Mechanic: say it; `~/.local/share/nixi/LEARNED.md` gains the line, and a new
    Nixi chat answers "What mail client do I use?" with Thunderbird.
- **O2.**
  - `tests/test_memory_bridge.py`: empty text, "that", "This." and a WhatsApp-contact text give 400 and send
    nothing; `fatal` followed by an ok `remember` ack still fails; a held
    `ST.lock` gives 409 and sends nothing; a failed ack returns its message; `fatal` and EOF return the "stopped"
    error and call `BRIDGE.close()`; `ST.lock` is free after each; `del`, `clear` and `list` give 403.
  - `tests/remember_fit.mjs`: in Nixi mode "Remember that." posts the add and says the server's "What should I
    remember?"; an `error` reply is said as written with `poke('sad',1300)`, not "I already had that
    one!", and a reply without `items` leaves `info.memory_count` as it was.
- **O3.**
  - `tests/remember_fit.mjs`, in Nixi mode with `/api/quick` stubbed as unhandled: "Remember what I use?" and
    "Remember that I use Thunderbird?" post `/api/ask` and never `/api/memory` with `op:"add"`.
  - Desk check on p620: "Remember what I use?" goes to the agent as a question.
- **O4.**
  - `tests/test_memory_bridge.py`, not bridged: an add writes `MEM_PATH` and returns `items`; the existing
    WhatsApp refusal test (`tests/test_whatsapp.py`) still passes.
  - `tests/remember_fit.mjs`, not bridged: a new fact says the confirmation and sets `info.memory_count`; a
    duplicate says "I already had that one!" with the wink.
