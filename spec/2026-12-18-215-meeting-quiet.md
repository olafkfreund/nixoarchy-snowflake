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

> **Revision 2** (2026-12-18), after the Codex plan review r1 found four design gaps:
> - **A bounded quiet loop.** A dedicated 1 s `Quiet` loop replaces quiet detection inside `Ambient.sense()`, which
>   a calendar fetch can delay.
> - **Captions survive.** Quiet goes through the page's mute branch, which keeps captions.
> - **The digest is unchanged.** MeetingAI's digest keeps its old trigger, so no notification text is lost.
> - **Nothing held back makes sound later.** The edge stops the preview and scheduled sounds, a nudge offered during
>   quiet is marked silent, and page items that arrive during quiet never make sound later.
>
> Each changed decision below is marked *(r2)*.

### 1. One quiet state, one reason

The existing gates all key on `Ambient.meeting` or `Ambient.phone_call` (readers at `app/server.py:2061`, `:3539`,
`:3556`, `:5365`, `:5616`, `:8652`, `:9124`, `:9325`, `:9853`, `:10384`, `:12339`; the page's `quietNow()` at
`index.html:3865`). So the fix widens **what sets** `Ambient.meeting`. Every gate that exists today then covers the
new signals with no edit of its own.

**A dedicated `Quiet` loop *(r2)*.** A daemon thread, `Quiet.loop`, runs every 1 s and does nothing slow. It reads:

- the meeting-mode file;
- the cached MeetingAI flag;
- the calendar items already in memory (`Ambient.cal_items`);
- `Ambient.phone_call`.

From those it sets `Ambient.meeting` and `Ambient.quiet`, runs the edge, and publishes `situation` on a change.

`Ambient.sense()` no longer computes `meeting`. It is no longer on the quiet path, so a stalled calendar fetch
(10 s timeout, `:2634`) or `playerctl` cannot delay quiet (O1's 5 s). `Quiet.poll_once()` is a plain function the
tests call directly. `Quiet.stop` is an Event the tests set, so no thread outlives a test.

`meeting` comes from four sources, with **no `proactive` gate** (O5):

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
- **Stale meeting-mode file *(r2)*.** `active: true` counts only when all of these hold:
  - `pid` is an int greater than 1 (not a bool);
  - `os.kill(pid, 0)` succeeds;
  - `/proc/<pid>/cmdline` names `quickshell` or `qs`, the producer, which is a Quickshell service
    (nixarchy-meeting-mode `Service.qml:388`).

  This covers a crashed shell and a reused pid. It cannot cover meeting mode stopping while its shell survives;
  meeting mode itself clears `active` then. Accepted.
- **The MeetingAI digest keeps its old trigger *(r2)*.** The digest ("hold ordinary notifications during meetings
  and show counts afterwards", `meetingai_on`, `:2827`, `:2957`, `:4249`) keys on the **old** condition, kept as
  `Ambient.digest_meeting_now`: `proactive` and (the legacy flag or a calendar item a minute away). Widening
  `meeting` therefore never starts a digest that `finish_digest()` could clear with its text unseen.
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
- **The playback loop *(r2)*** (`:6964-7023`, PCM writer `:6924`). Quiet is checked at three points:
  1. when an item is popped;
  2. again after the floor wait and before the player opens;
  3. before every PCM chunk `_write`, so an item already playing stops within one chunk.

  A dropped item releases the floor. This generalises the mail, SMS and ring re-checks at `:7002-7010`.
- **`/api/tts` *(r2)*** (`:12296-12335`): quiet is checked before synthesis **and** after it. Either one returns
  `409 {"error":"quiet","reason":...}` with no audio. This is a backstop, because the page gates first.
- **`phone_may_announce()`** (`:10384`): add `not Ambient.phone_call`, so a second call during a call (call waiting)
  is not announced (O4).
- **`notify()`** (`:1958`, `notify-send`): when quiet, add `-h boolean:suppress-sound:true`, so the notification
  daemon does not chime. The popup still shows.

**Page** (`quietSound()` = `SIT.meeting || SIT.phone_call || !!SIT.quiet`):

- **`sfx()`** (`index.html:3413`): `if(quietSound()) return;`, one line covering all 15+ call sites the inventory
  listed.
- **`enqueue()` *(r2)*** (`:3301`): quiet joins the existing mute branch, `if(muted||quietSound()||...)`. That branch
  still shows the caption through `karaNow(o.cap...)`, so a captioned reply or aside keeps its words (O7). An early
  return would drop them.
- **`previewEleven()` *(r2)*** (`:6276`): the same check, with a short "Quiet during your meeting" status in place
  of the preview. Each preview takes a token, and after its fetch and blob it plays only if the token is still
  current and the page is not quiet.
- **The page edge *(r2)*:** when quiet starts, the page calls `shush()`. It also pauses `prevAudio` and bumps the
  preview token, and stops every `sfx` node still scheduled. `sfx()` tracks its oscillators and buffer sources in a
  set, which is emptied as each one ends.
- **The indicator:** while `SIT.quiet` is set, `#chip` and `#barPill` show "Quiet: call", "Quiet: recording" or
  "Quiet: meeting". It reuses the existing chip; there is no new element.

### 5. No replay afterwards (O8)

- **Nudges *(r2)*.** `Nudge.tick` keeps a nudge pending through a meeting (`:3539`) and delivers it afterwards,
  spoken when its `spoken` flag allows (`:3556`). The flag is cleared in two places:
  - for the nudges already pending, on the quiet edge;
  - for a nudge offered while quiet, in `Nudge.offer` (`:3345`), before it is stored.

  Either way it may still show afterwards as text, but it is never spoken.
- **Page queues *(r2)*.** `agentQ`, `nudgeQ` (`:3832`) and `notifyQ` (`:3875`) items that arrive while quiet are
  stamped `quiet: true` on arrival. Items already queued are stamped on the edge. A stamped item drains later as text
  only: no `enqueue` and no `sfx`.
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
- **Deployed `PATH`.** The package wrapper prefixes its own tools and inherits the rest (`nix/package.nix:105`).
  `nixarchy-meetingai` must be on the companion service's inherited `PATH`; if it isn't, O2 silently does nothing.
  The desk check confirms it, and the poller logs once when the binary is missing.
- **The launcher's startup-failure `notify-send`** (`bin/nixi-companion:415`) runs before the server can know the
  quiet state. It is a rare error popup, so it is out of scope.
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
