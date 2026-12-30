---
status: approved
issue: 272
intent: intent/2026-12-30-272-screen-look-checks.md
---

# Spec: Nixi mode's screen look is as strict as screenshots

Line numbers are `app/server.py` at commit aa14549.

## Design

`capture()` got both checks in #265. The screen look, `capture_screen()` (2483), starts using them. No new check is
written.

1. **One session first.** `capture_screen()` calls `_one_session()` (2235) before anything else: before it reads the
   active window and before the area picker opens. It confirms that three things belong to one live Hyprland: the
   window list (`hyprctl`), the lock lookup (`Desk`) and the picture (`grim`). When it says no, or the lookup
   itself fails, the look is refused with the existing words "screen capture unavailable".
2. **The lock is read strictly, always.** `_screen_check()` (2453) has a `strict` switch, which only the screen look
   leaves off. With the look strict too, no caller needs the switch, so it is removed and the strict reading is the
   only one. An empty monitor list, or a monitor without a readable lock field, is refused with "I can't tell if the
   screen is locked". Both the check before the picture and the check after it do this.
3. **Everything else stays.** The rectangle, the consent card, the meeting, call, mail, phone and overlay checks, the
   temporary file and the answer to the bridge are not touched. `Desk.locked()` and its other callers, including the
   camera, are not changed. `privacy_block()` still runs first, so a screen that is known to be locked gives the same
   words as today.
4. **Guide.** The screen look paragraph in `docs/GUIDE.md` (184) gains: he also refuses when he can't tell whether
   the screen is locked, which is always the case on a Hyprland too old to report it; and after Hyprland restarts, or
   with two Hyprland sessions running, restart Nixi from the session you are using.

## What the user notices

| Situation | Today | After |
|---|---|---|
| One Hyprland session, nothing private | picture | picture |
| Nixi's settings point at a Hyprland that has gone | refused | refused, same words |
| Two sessions, and the checks and the picture disagree | may take the picture | refused |
| Hyprland does not report the lock state | takes the picture | refused |

## Alternatives rejected

- **Keep `strict` and pass `strict=True` from the look.** Same behaviour, but it leaves a switch that nothing turns
  off, and a later caller could get the weak reading by default.
- **Make `Desk.locked()` strict.** It would also change the camera, the lock cues and the notifications, which this issue
  does not cover.
- **Merge `capture_screen()` and `_hypr_shot()` into one function.** They differ in the file they leave, the answer
  they give and the handling of Nixi's own window. That is a larger refactor with no gain for this issue.
- **Allow the look on Hyprland versions without the lock field.** Rejected by the owner in the intent.

## Risks

- **A session that works today is refused.** The session check needs `HYPRLAND_INSTANCE_SIGNATURE`, `WAYLAND_DISPLAY`
  and `XDG_RUNTIME_DIR` to be right in Nixi's own environment. p620's running Nixi has all three, checked
  2026-12-30. razer is not checked. Direct-mode screenshots already need the same.
- **Two live sessions.** When `Desk` settles on the other session, every look is refused until Nixi is restarted from
  the right one. That is the safe side, and the guide says so.
- **One more `hyprctl` call per look.** It has the same 3-second limit as the others.
- **What the check still misses** is unchanged: a window that opens and closes again between the two checks.

## Verification

Tests use a fake `hyprctl`, `slurp` and `grim`, never the live desktop. The new refusal tests must fail before the change.

- O1: `tests/test_screen_look.py`: a signature that differs from `Desk`'s, a missing signature, another Wayland socket
  and a failing instance lookup are each refused for a window and a region; `slurp` and `grim` never run, nothing
  reaches the bridge, and no file is left.
- O2: `tests/test_screen_look.py`: an empty monitor list and a monitor without the lock field are refused before the
  picture; a lock field that disappears during `grim` is refused after it, with no file left.
  `tests/test_capture_privacy.py`: `test_nixi_mode_is_not_strict`, which pins the old behaviour, is removed.
- O3: the existing `tests/test_screen_look.py` success cases pass with the fake answering like a real single session, and
  `tests/test_capture_privacy.py`, `tests/test_camera.py` and `tests/test_consent.py` pass. After the deploy: "look at
  this window" works on p620.
