---
status: approved
issue: 196
intent: intent/2026-12-17-196-steer-running-task.md
---

# Spec: Steer the running task instead of "one sec"

## Design

### What the agent side already does

- The bridge (nixi-nixarchy `bridge/bridge.js`):
  - `ready` carries `steeringSupported` (`:672`, `:717`).
  - `{"type":"steer","text":…}` (`:1046-1049`) calls `steer()` (`:801-812`).
    - It refuses when no turn is running or steering is unsupported.
    - It sends `_session/steering` and answers `{"type":"ack","of":"steer","ok":…,"outcome"|"message"}`.
  - At Guide nothing refuses it. Only the Codex-at-Guide refusal does (`:1029`).
- The Claude adapter in p620's closure (`claude-agent-acp` 0.117.0) advertises `_meta.steering.supported: true`.
  - A steer into a running turn returns `outcome: "injected"`: the words join that turn.
  - With no turn running, it starts a new detached turn (`"startedNewTurn"`, `acp-agent.js:2028-2062`). The
    exception is when the request carries `_meta.steering.idleBehavior: "promptRequired"`: then it answers
    `"promptRequired"` and runs nothing.

### Companion server (`app/server.py`)

1. **`Bridge`** (`:7568`).
   - Keep `self.steering` beside `self.images`: `True` only when `ready.steeringSupported is True`.
   - `close()` clears it.
   - `/api/state` gains `"steering": BRIDGED and BRIDGE.steering is True`, beside `"bridge"` (`:11602`).
2. **`POST /api/steer {text}`**, beside `/api/stop` (`:12029`, the same token check as every POST).
   - It sends only when all of these hold:
     - `BRIDGED`;
     - `ST.lock.locked()`, so a turn is running;
     - `not ST.stopped`;
     - `ST.stage_run is None`, so a plugin's stage run is never steered;
     - `BRIDGE.alive()`;
     - `BRIDGE.steering is True`;
     - the text, stripped, is 1 to 2000 characters.
   - Then it calls `BRIDGE.send({"type": "steer", "text": text})` and answers `{"sent": true}`.
   - Otherwise it answers 409 `{"sent": false, "error": …}`.
   - It never takes `ST.lock` and never reads the bridge's stdout. `Bridge.send` already serialises stdin
     under `Bridge.lock`.
   - Only the words are sent: no voice note, attachment, picture or camera frame.
3. **The turn reader** (`run_bridge`, `:7961`) maps `ack` with `of == "steer"` to the event
   `emit(t="steered", ok=…, text=message)`.
   - `ok` is true only when `ok` is true and `outcome == "injected"`.
   - Other acks stay ignored, as today.
   - A steer ack that arrives after the turn's `done` is read by no one this turn. The next turn's reader
     ignores it (an unknown `ack`), as it does today.

### Page (`app/static/index.html`)

4. **In `send()`, at `if(busy)`** (`:4981`).
   - When all of these hold, it calls `steerNow(text)` instead of today's tick:
     - `info.bridge && info.steering`;
     - the request is plain text: no `opts.stage`, `opts.action`, attachments or camera.
   - A stop phrase (`^(stop|cancel|never ?mind|forget it)\b`, alone) calls `stopTurn()` instead and is never
     steered.
   - Speech (`:3585`) already sends two or more words through `send()`, so it takes the same path.
   - Today's checks before `busy` (quick commands, "remember…") are unchanged.
5. **`steerNow(text)`.**
   - It shows your words as said and posts `/api/steer`.
   - On `sent`, it adds one to the turn's pending count and ticks "Got it — adding that."
   - On a refusal it ticks "Couldn't pass that on — say it again when I'm done." with the bad style. Nothing
     is queued (owner decision).
6. **The turn's `handle`** gets `case 'steered'`.
   - It takes one off the pending count.
   - `ok` ticks "✓ added". Otherwise it ticks the refusal line above.
   - When the turn ends with steers still pending, it ticks "I'm not sure that reached me in time — say it
     again if I missed it."
7. **No change** outside Nixi mode, or when `info.steering` is false: the busy line is the same as today.

### The idle race: decided

**Decided by the owner (2026-12-17): the one bridge change below is allowed, as an amendment to the intent's
"no change to the bridge".**

- **The race.** The bridge's `turnRunning` can still be true for a moment after the adapter's turn has
  settled. A steer that lands there makes the adapter start a new turn that no companion reader follows.
  - Its text and its permission requests would go unread, and the next turn would read them as its own.
  - At Mechanic, a remembered approval could let that turn's tools run unseen.
  - The window is small, a few milliseconds at a turn's end, but the result is bad.
- **The fix is in the bridge.** In `steer()`, add `_meta: { steering: { idleBehavior: "promptRequired" } }`,
  and ack `ok: false` on any outcome other than `"injected"`. That is about 3 lines, plus a bridge test with
  the fake agent.
- **The conflict.** The approved intent says "no change to the bridge".
- **Decision:** allow this one bridge change, as a separate nixi-nixarchy PR merged and pinned first.
  - The companion side then treats only `outcome == "injected"` as success, as step 3 above does.
  - Until that pin reaches the host, `/api/steer` stays off: it also requires the bridge's own
    `steeringIdleSafe: true` in `ready`, added in the same bridge PR.

## Alternatives rejected

- **Taking `ST.lock`, or reading stdout, in `/api/steer`.** The turn's reader holds the lock for the whole
  turn, so this would deadlock or steal its events.
- **Stopping the turn and starting a new one with both requests.** That loses the work in progress, and the
  intent asks for the task to carry on.
- **Queueing words that can't be steered.** Declined by the owner.
- **Speaking the acknowledgement.** It would talk over his answer; a chip and a mood are enough.
- **Steering on the companion's own Claude path (not Nixi mode).** That path has no steering; the intent
  leaves it unchanged.

## Risks

- **Late acknowledgement.** The adapter can inject the words and the turn can still end before the ack is
  read. The page then says "not sure that reached me". If you repeat yourself, he may act on it twice. The
  wording says "if I missed it" to limit that.
- **Stop phrase false positives.** "stop using Chrome, use Firefox" is not alone, so it is steered, not a
  stop. Only a bare stop phrase cancels.
- **Older or other adapters** (Codex, OpenCode) say `steeringSupported: false`. Their behaviour is today's.
- **Hosts:** p620 and razer. p510 only with the owner's OK.

## Verification

- **O1.**
  - Server tests with a stubbed `BRIDGE`, as `tests/test_memory_bridge.py` does: with the turn lock held and
    steering on, `/api/steer` sends exactly `{"type":"steer","text":…}`, never takes or releases the lock, and
    answers `sent`.
  - `run_bridge` maps an `injected` ack to `steered ok`.
  - Post-merge: on p620, ask for a long task, then type "use Firefox instead". It carries on in Firefox.
- **O2.** A page test (headless Chromium, `--disable-gpu`): while busy, the words show and the chip says
  "Got it"; a `steered` ok event ticks "✓ added".
- **O3.**
  - Server tests, each giving 409 and sending nothing: no bridge, steering off or unknown, no turn running,
    stopped, a stage run, empty or too-long text.
  - An ack with `ok: false`, or with an outcome other than `injected`, gives `steered` not ok.
  - The page test: a turn that ends with a steer pending ticks the "not sure" line.
  - Bridge test (nixi-nixarchy, if the change above is allowed): a steer with no running turn runs nothing
    and acks `ok: false`.
- **O4.** The page test: a bare "stop" while busy posts `/api/stop` and never `/api/steer`. The Esc and key
  paths are untouched (`:6550`, `nixi-companion cancel`).
- **O5.** The page test: with `info.bridge` false, or `info.steering` false, busy input ticks today's
  "one sec" line and posts nothing.

## Revision after the Codex plan review (2026-12-17)

The plan review found that the design above can't tell one turn or one steer from another. These decisions
replace the matching parts above; the rest stands.

1. **A steer targets one bridge turn, not the lock.** `ST.lock` is also held by `/api/memory`'s remember and
   by `/mechanic`/`/guide` (`app/server.py:12521`, `:12737`), so a held lock doesn't mean a turn is running.
   - `run_bridge` takes the turn's `request_id` (passed from `/api/ask`). After it sends the prompt, it records
     `ST.steer_turn = {rid, proc, ids}` under a small `STEER_LOCK`, and clears it on every way out.
   - `/api/steer {text, request_id}` sends only when `ST.steer_turn` exists, its `rid` matches, and its `proc`
     is `BRIDGE.proc` and alive, plus the earlier conditions (steering on, not stopped, no stage run, 1-2000
     characters). It still never takes `ST.lock` or reads stdout.
2. **Each steer has an id, echoed by the bridge.** `/api/steer` makes a random id and adds it to the turn's
   `ids`. It sends `{"type":"steer","id":…,"text":…}` and answers `{"sent": true, "id": …}`.
   - The bridge's `steer` ack echoes `id` (the one bridge change grows by this field).
   - The turn reader maps only an ack whose `id` is in its own turn's `ids`, and removes it. Any other steer
     ack is ignored, so a late ack never lands in another turn.
   - Success is `ok is True` and `outcome == "injected"`, nothing looser.
3. **The page matches answers by id.** A `steered` event may arrive before or after the HTTP response; each
   is kept by id until both meet.
   - When the turn ends, every steer that is sent but unanswered ticks "not sure that reached me". So does a
     response that arrives after its turn ended.
4. **Input belongs to the turn it was typed during.** `send()` notes the running turn's request id on entry.
   - If the input is steerable, it is steered to that turn, even when the turn ended during the `/api/quick`
     wait. A turn that is gone gives the refusal line; it never becomes a new `/api/ask`.
   - Input that isn't steerable keeps today's path.
5. **The page learns steering at turn start.** `run_bridge` emits `t="steering", on=…` right after the bridge
   starts, and the page sets `info.steering` from it. The state poll runs only while idle, so it can't be the
   only source.
6. **Spoken stop.** While busy, a one-word wake transcript that is a stop phrase calls `stopTurn()`, so spoken
   "stop" cancels as typed "stop" does. Spoken steering is the existing two-or-more-word path into `send()`.
