---
status: approved
issue: 265
intent: intent/2026-12-28-265-capture-privacy.md
---

# Spec: private windows stay out of direct-mode screenshots

Line numbers are `app/server.py` on this branch unless another file is named.

## Design

One check, used by both ways of taking a picture, and a gate inside `capture()`.

### 1. One shared check

`capture_screen()` holds its check as two inner functions, `query` and `check` (2386-2408). Move them out to
one module-level function, `_screen_check(rect, by="claude")`. `capture_screen()` calls it with the default, so
Nixi mode's screen look keeps every rule it has today and `tests/test_screen_look.py` passes unchanged.

What it checks depends on who asked:

| Check | Claude asked | You asked |
|---|---|---|
| Screen locked, or lock state unknown | refuse | refuse |
| Meeting, call, calendar unreadable | refuse | allowed (Decision 3) |
| Phone messages on Nixi's card | refuse | refuse |
| Mail on Nixi's card | refuse | refuse |
| A private window inside the area (`privacy.visible`, `privacy.refuse`) | refuse | refuse |
| An unknown notification or overlay over the area (`privacy.visible_layers`) | refuse | not checked |

It returns what it saw (the windows inside the area and, for Claude, the layers), so the caller can compare a
second run with the first. `app/privacy.py` is not changed: no second list.

### 2. Where the gate sits

Inside `capture(kind, by="user")` (2214) and `_capture()` (2228), for `window`, `screen` and `region`.
Clipboard is untouched.

Reason: `capture()` has two callers, `/api/capture` (14520) and `phone_share()` (11829). A gate in the route
would miss the phone. `phone_share()` also runs in Nixi mode, so the phone picture is checked there too. See
"Intent corrections".

### 3. Who is asking

- `/api/capture`: Claude when the request came with the tool token (`not full`, 14511) or says `by: "claude"`;
  otherwise you. The client's `by` can only make the rules stricter. A tool-token request that says
  `by: "user"` still gets Claude's rules.
- `phone_share()`: you. It is reached only from the page (`/api/quick`, `/api/phone/share`, full token).
- The default is `"user"`, and both callers pass the value explicitly.

### 4. What area is checked (Hyprland)

Hyprland means: `HYPRLAND_INSTANCE_SIGNATURE` is set, or `Desk.instance()` (5237) finds a live Hyprland.

- **Window:** the active window's rectangle from `_active_window()` (2167), as today.
- **Window not found** (no window, Nixi itself is the active window, or the query failed): the picture becomes a
  full-screen picture, as today (2231-2232), and is checked as one. Not refused. Reason: when Nixi runs as a
  normal window, Nixi is the active window whenever you click its camera button, so a refusal would break that
  button every time (O5). Nothing private leaks, because the check covers what is really captured.
- **Region:** `slurp` runs first. Its answer is validated with the pattern `capture_screen()` uses (2418).
  Today `_capture()` passes it to `grim` unread (2256).
- **Full screen:** everything visible on any monitor counts. The check uses one rectangle larger than any
  layout. No per-monitor maths, so scale and rotation cannot be got wrong: `grim` without `-g` takes every
  monitor, and `privacy.visible()` already keeps only windows on a visible workspace.

The plan adds one rule, accepted by the owner on 2026-12-28: the signature, the instance `Desk` uses and that
instance's `wl_socket` against `WAYLAND_DISPLAY` must agree, or the picture is refused with "screen capture
unavailable". The lock state is read strictly from `hyprctl monitors`.

### 5. Order

1. Fix the area (`slurp` can wait up to 120 seconds, so nothing is checked before it).
2. Check.
3. `grim`.
4. Check again, straight after `grim` and before `_shrink()`. A new refusal reason is reported as that reason.
   A different set of windows (or layers, for Claude) is reported as "screen contents changed".
5. `_shrink()`, then the phone check that is already there (2278-2280).

Mail is part of the check, so it is now looked at after the shot as well. Today it is looked at only before, in
the route (14507). That route check, and the phone one (14509), stay where they are: they run before the
consent card.

On Hyprland the gated path uses `grim` only. Spectacle and gnome-screenshot choose their own area, so the
picture would not match what was checked.

### 6. When Nixi cannot tell (O4)

Under Hyprland, any failure to read the desktop refuses with "screen capture unavailable", the words Nixi mode
uses, and `grim` is not run. This covers: `hyprctl` not installed, `hyprctl` failing, a stale signature after a
Hyprland restart, an answer that is not the expected JSON, and an unknown lock state. The same exception list
as `capture_screen()` (2445) is used.

A stale signature therefore refuses every picture until Nixi is restarted. Nixi mode's look already behaves
this way.

### 7. Other desktops (Decision 1)

Not Hyprland (KDE, GNOME, Sway, X11):

- Claude asked: refused with "private windows can't be checked on this desktop".
- You asked: the picture is taken as today, and the answer carries a `note` with the same words.

### 8. How the refusal reaches you

- **Page:** no change needed. The route already answers 400 with the reason (14529-14530) and `shoot()` shows
  it in the chip (`app/static/index.html` 4929, 4934). One line is added at 4931 to show the `note`.
- **Claude's `see`:** no change needed. `--see` prints the error body and exits 1 (15162-15163).
- **Phone:** `phone_share()` turns every capture error into "I couldn't do that." (11843-11844). The check
  raises its own error type, a subclass of `RuntimeError`. `phone_share()` catches it and says "I didn't send
  it: " plus the reason's first clause, for example "a password manager is visible in that area". One new
  line in `app/lang/en.json`, `nb.json` and `pl.json`. The `note` is added to the spoken line the same way.

Reasons name the kind only. `privacy.refuse()` (`app/privacy.py` 106-114) never returns a title or a class.

### 9. Leftover files

`capture()` already deletes the `.png` and the `.jpg` when `_capture()` raises (2222-2225). The gate raises
inside `_capture()`, and the second check runs before `_shrink()`, so a refused picture leaves nothing in the
screenshot folder. No new cleanup code.

A picture that was sent to the phone leaves its original in the screenshot folder today
(the folder keeps the newest 30, 2217-2218). It is now deleted once the phone reports the transfer done; on any failure it stays, and a clipboard picture is never deleted (owner, 2026-12-28).

### 10. Docs

`docs/GUIDE.md`: the screen-look paragraph (178), `nixi-companion see` (208-209) and the phone paragraph
(225-226) say what is refused, that other desktops are not checked, and that the check matches window class and
title, so it misses things.

## Intent corrections

Accepted by the owner on 2026-12-28.

1. The intent says "Nixi mode refuses `/api/capture`, so it is not affected there." That is true for the
   route, but "send a screenshot to my phone" calls `capture()` directly and works in Nixi mode. With Decision
   2 the phone picture is checked in both modes. O1 to O5 say "in direct mode"; read them as "pictures taken by
   `capture()`".
2. Decision 3 names the lock, meetings and calls. It does not name notifications and overlays. The spec treats
   them like meetings: Claude is refused, you are not.
3. The intent lists `app/privacy.py` as affected. This design does not change it.

## Decisions

The owner accepted all three recommendations on 2026-12-28.

1. **A notification or overlay on screen when you ask.** Recommendation: do not refuse. Nixi's allow-list knows
   only the Omarchy shell and waybar (`app/privacy.py` 187-188), so on a Hyprland desktop with another bar every
   full-screen picture would be refused for good.
2. **Phone original left in the screenshot folder.** Recommendation: delete it after the copy, one line in
   `phone_share()`. It is outside the intent, so it needs a yes.
3. **Stale signature.** Recommendation: refuse for now, as written. Passing the live instance to `hyprctl`
   would keep pictures working after a Hyprland restart, but it changes Nixi mode's look as well.

## Alternatives rejected

- **Gate in the `/api/capture` route:** misses the phone share.
- **Call `capture_screen()` from `capture()`:** it has no full-screen area, returns bytes from the private
  folder in place of a file path, and applies Claude's rules to you, against Decision 3.
- **A second copy of the checks in `_capture()`:** two copies drift apart.
- **Refuse when the window is not found:** breaks the camera button when Nixi runs as a normal window.
- **Per-monitor rectangles with scale and rotation:** more code, and a mistake there lets a window through.
- **Ask Hyprland over its socket (`Desk.ask`) in place of `hyprctl`:** changes `capture_screen()` and every
  fake in `tests/test_screen_look.py`.
- **Trust `by` from the request:** a tool-token caller could claim to be you.
- **Default `by="claude"`:** safer for a forgotten caller, but several existing tests call `capture("screen")`
  directly. There are two callers in the app and both pass the value.
- **Black out the private window:** a later item (H9 in #199).

## Risks

- The match is on window class and title. It misses private things, and it refuses harmless ones: a page
  titled "reset your password", or any title with the word "bank".
- A full-screen picture is refused for a private window on any monitor, also one you are not looking at.
- Under Hyprland with a bar Nixi does not know, Claude's `see screen` is always refused. `see` for one window
  works unless the bar overlaps it.
- Something that appears and goes again between the two checks is missed. The gap is the time `grim` takes.
- Live view takes a quiet picture with each message. With a private window open, each message shows the
  refusal and goes out without a picture.
- Each window picture now costs five `hyprctl` calls for you (one today), and seven plus a calendar check for
  Claude.
- `runtime.json` holds both tokens. A process running as you can use the full one and get your rules. This is
  the same limit the consent card documents.
- If a second Hyprland session of yours is alive while you work on another desktop, Nixi checks the wrong one.

## Verification

New `tests/test_capture_privacy.py`, with fake `hyprctl`, `grim` and `slurp` as in `tests/test_screen_look.py`
(patching `_run`), never the live desktop.

- O1: a private window inside the window, the region and the full screen is refused, for you and for Claude.
  A private window on a second monitor refuses a full-screen picture. A window shot whose window is not found
  is checked as full screen. `/api/capture` with the tool token and `by: "user"` gets Claude's rules. The phone
  share is refused too, also with `BRIDGED` on, and nothing is sent.
- O2: a private window that appears during `grim`, a changed window set, and mail that appears during `grim`
  are each refused, and the screenshot folder is empty afterwards.
- O3: every refusal text and the phone's spoken line hold the kind, and never the fake title or class.
- O4: `hyprctl` missing, failing, answering bad JSON, a stale signature, and an unknown lock state are each
  refused, and `grim` is never called.
- O5: with nothing private, the answer has the same fields and labels and `grim` gets the same arguments as
  today. You in a meeting or with an unknown overlay: allowed. Claude in the same: refused. Another desktop:
  you get the picture and the `note`; Claude is refused.

Existing tests that must stay green, unchanged: all of `tests/test_screen_look.py`, `tests/test_privacy.py`,
`tests/test_desk.py`, `tests/test_capture_nixi.py`, `tests/test_mail.py`, the share tests in
`tests/test_phone.py` (566-641), and `CaptureGateTest` and `CaptureFileTest` in `tests/test_consent.py`.

Two notes for the plan:

- Three tests run the real `capture()` without Hyprland: `tests/test_consent.py` 856-880,
  `tests/test_inbox.py` 316-327 and `tests/test_whatsapp.py` 883-897. They stay green under the CI runner
  because it removes `HYPRLAND_INSTANCE_SIGNATURE` (`.github/ci/run_tests.py` 80). Run by hand from a Hyprland
  terminal they would now see Hyprland. The plan pins "no Hyprland" in their setup; no assertion changes.
- The fake `shot(kind)` in `tests/test_consent.py` (698) must accept the new `by` argument.
