---
status: approved
issue: 215
intent: intent/2026-12-18-215-meeting-quiet.md
---

# Spec: quiet in meetings, calls and MeetingAI recordings

Two read-only inventories of `origin/main` c58f53c were made on 2026-12-18:

- **Server:** a Claude explorer. Codex could not read the files: one run found no graph, and another got empty
  output from its file reads.
- **Page:** agy.

Their findings were checked against the code before this spec used them.

## Design

### 1. One quiet state, one reason

The existing gates all key on `Ambient.meeting` or `Ambient.phone_call` (readers at `app/server.py:2061`, `:3539`,
`:3556`, `:5365`, `:5616`, `:8652`, `:9124`, `:9325`, `:9853`, `:10384`, `:12339`; the page's `quietNow()` at
`index.html:3865`). So the fix widens **what sets** `Ambient.meeting`. Every gate that exists today then covers the
new signals with no edit of its own.

`Ambient.sense()` (`:2817-2825`) computes `meeting` from four sources, with **no `proactive` gate** (O5):

| Source | Read | Counts when |
|---|---|---|
| Meeting mode | `$XDG_RUNTIME_DIR/meeting-mode.json`, a small JSON file. The legacy `~/.local/state/meeting-mode/active` is still honoured | `"active": true` |
| MeetingAI | a cached flag that a background poller refreshes (below) | `"recording": true` |
| Calendar | `calendar_meeting_now(now)` (`:10473`). It already spans one minute before the start to the end, and it already requires `ambient_calendar` | an event in progress (O3) |
| Phone | `Ambient.phone_call`, unchanged (`phone_call_sync`, `:10368`) | a call is active |

- **`Ambient.quiet`.** A new attribute holds the reason: `"call"`, then `"recording"`, then `"meeting"`, or `None`,
  in that order of precedence. It joins `situation()` (`:2814`), so the page knows why he is quiet (O7).
  `Ambient.meeting` stays a plain bool, so its readers are unchanged.
- **Fail quiet** (intent constraint). Each source that can't be read counts as false for that source only: a
  missing file, bad JSON, a daemon that is down, a timeout.
- **The look layer.** `Ambient.meeting` also drives the meeting look and the agent digest. Dropping the `proactive`
  gate means the tie can now show for someone who never opted in. That is acceptable, because the look has its own
  switch, `look_meeting`. The digest keeps its own `meetingai_on` check (`:2827`).
- **`phone_meeting_now()`** (`:10478-10480`), used by the phone's own silence, reads the same meeting-mode JSON
  instead of the legacy path alone.

### 2. MeetingAI recording, cheaply

- **The reader.** `app/meetingai.py` gets `recording()`. It runs `nixarchy-meetingai ctl --agent state.get` through
  the existing `_read` path, whose 3 s budget is at `:10` and `:25-43`; `state.get` is added to `_read`'s allow-list
  (`:19-21`). It returns `True` only for `data.recording is True` and `False` for anything else, an error included.
- **The poller.** A daemon thread, started beside `Ambient.start` (`:13569`) and only when `shutil.which(
  "nixarchy-meetingai")`, calls it every 3 s and stores the result in `Ambient.recording`. `sense()` reads that
  cached flag and never runs the subprocess itself, so the 2 s Ambient loop never stalls. The worst case is 3 s of
  poll plus 2 s of `sense`, which meets O1 and O2's 5 s.
- **Why `ctl`, not the socket.** `_read` already handles the CLI, its timeout and its errors. Speaking the daemon's
  socket protocol directly would duplicate that for a 3 s poll.

### 3. The edge into quiet stops everything at once (O6)

- When `sense()` sees `Ambient.quiet` go from `None` to a reason, it runs the same three calls `phone_call_sync`
  runs on a call edge (`:10375-10379`), factored into one `quiet_edge()`: `Speaker.stop()`,
  `Wake.end_follow("cancel")`, and stopping a live `Listen`.
- The page, on a `situation` event whose `quiet` turns non-null, calls `shush()`, as it already does for
  `phone_call` (`index.html:3658-3660`).
- **The wake word** stops through `Wake.should_run()` (`:5616`), which already checks `Ambient.meeting or
  Ambient.phone_call`, and resumes by itself after the quiet ends (intent Q2). Push-to-talk keeps working; the reply
  comes as text (Q1).

### 4. Every sound path gated, server and page (O1-O4, O7)

**Server** (`quiet()` = `Ambient.meeting or Ambient.phone_call`):

- **`Speaker.say`** (`:6764`): one central check. When quiet, it publishes `spk_skip` for the id and returns. This
  covers every caller: `/api/say` with `follow` true **and** false (`:12336-12342`; the old `follow: false`-only
  condition goes), the "Sorry." line (`:5745`), the local speaker check (`:7160`), mail (`:8720`), the ring
  (`:10402`) and SMS read-outs (`:10824`).
- **The playback loop** (`:6964-7023`): before each item, a quiet check drops it. This generalises the mail, SMS and
  ring re-checks at `:7002-7010`, so an item queued just before the edge never plays.
- **`/api/tts`** (`:12296-12335`): when quiet, return `409 {"error":"quiet","reason":...}` with no audio. This is
  a backstop, because the page gates first.
- **`phone_may_announce()`** (`:10384`): add `not Ambient.phone_call`, so a second call during a call (call waiting)
  is not announced (O4).
- **`notify()`** (`:1958`, `notify-send`): when quiet, add `-h boolean:suppress-sound:true`, so the notification
  daemon does not chime. The popup still shows.

**Page** (`quietSound()` = `SIT.meeting || SIT.phone_call || !!SIT.quiet`):

- **`sfx()`** (`index.html:3413`): `if(quietSound()) return;`, one line covering all 15+ call sites the inventory
  listed.
- **`enqueue()`** (`:3301`): the same check. The text is already on screen by then, from `send()`, `remind`,
  `attention` and the rest, so the reply stays visible (O7).
- **`previewEleven()`** (`:6276`): the same check, with a short "Quiet during your meeting" status in place of the
  preview.
- **The indicator:** while `SIT.quiet` is set, `#chip` and `#barPill` show "Quiet: call", "Quiet: recording" or
  "Quiet: meeting". It reuses the existing chip; there is no new element.

### 5. No replay afterwards (O8)

- **Nudges.** `Nudge.tick` keeps a nudge pending through a meeting (`:3539`) and delivers it afterwards, spoken
  when its `spoken` flag allows (`:3556`). On the quiet edge, every pending nudge's `spoken` flag is cleared. It may
  still show afterwards as text, but it is never spoken.
- **Everything else** refused while quiet (Speaker items, `/api/say`, agent summaries) is dropped, not queued.
  Nothing else holds sound for later.

## Alternatives rejected

- **A new `Quiet` gate at every call site instead of widening `Ambient.meeting`.** It would touch more than 25 sites
  and miss any added later. Widening the one input reuses gates that are already tested.
- **Reading MeetingAI's socket directly.** It duplicates `_read`'s process, timeout and error handling for no gain at
  a 3 s poll.
- **Detecting another app's mic use through PipeWire** (`pw-dump`) to catch calls. Meeting mode already does call
  detection (Zoom, Teams, Meet windows) and publishes the result. A second detector would disagree with it.
- **Muting the system audio sink.** It would silence the call itself.
- **A manual "quiet now" switch** (Q3): meeting mode's hand-on toggle covers it.

## Risks

- **False quiet:** a stale `meeting-mode.json` that says `active` after meeting mode crashed. The file carries
  `pid`, so `active` is honoured only while that pid is alive (`os.kill(pid, 0)`). Otherwise it counts as false.
- **The tie shows more often** for someone without the opt-in. The look has its own switch (above).
- **`ctl` cost:** one short process every 3 s, only when MeetingAI is installed.
- **Hosts:** p620 and razer, after a deploy with the owner's OK. The desk check needs a real Teams or Zoom call and
  a MeetingAI recording.

## Verification

New `tests/test_meeting_quiet.py`, run under `nixi_env` with a temp HOME and `XDG_RUNTIME_DIR` and fakes on `PATH`,
plus a page fit test `tests/meeting_quiet_fit.mjs` with its runner. The outcomes:

- **O1:** a `meeting-mode.json` with `active: true` and a live pid makes `sense()` set `meeting` and `quiet ==
  "meeting"`. `/api/say` with `follow: true` publishes `spk_skip` and queues nothing. `/api/tts` returns 409.
  `notify()` adds the suppress-sound hint. A dead pid, bad JSON or a missing file counts as not quiet.
- **O2:** a fake `nixarchy-meetingai` on `PATH` prints `recording: true`, and the poller then gives
  `quiet == "recording"`. A fake that exits 1 or hangs past the budget gives not quiet.
- **O3:** a calendar item in progress (from 60 s before its start to its end) with `ambient_calendar` on is quiet.
  With `ambient_calendar` off it is not.
- **O4:** with `phone_call`, `phone_may_announce()` is False and `Speaker.say` drops the item.
- **O5:** O1 to O3 pass with `proactive: false`.
- **O6:** the edge into quiet calls `Speaker.stop`, `Wake.end_follow("cancel")` and the `Listen` stop. A queued item
  never reaches the player. The page's `shush()` runs on the `situation` event (fit test).
- **O7:** in the fit test, with `SIT.quiet` set, `sfx()`, `enqueue()` and `previewEleven()` make no `AudioContext`
  or `Audio` play (stubbed) and no `/api/tts` fetch. The reply text renders, and the chip shows "Quiet: meeting".
- **O8:** a nudge offered with `spoken=True` during quiet is delivered afterwards with `speak: false`.
- **Regression:** the existing `test_quiet_speech.py`, `test_situation.py`, `test_ambient_senses.py`,
  `test_meetingai.py`, `test_beat.py`, `test_call.py`, `test_phone.py`, `test_nudge.py`, `test_agent_voice.py` and
  `test_floor.py` still pass.
- **Desk check on p620** after the deploy: during a real Teams or Zoom call with meeting mode on, and during a
  MeetingAI recording, ask him something by push-to-talk. He answers in text, silently; no chimes; the chip says
  why. After the call he speaks again for new events only.
