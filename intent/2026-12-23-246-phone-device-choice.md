---
status: approved
issue: 246
author: olafkfreund
---

# Intent: choose between several phones and tablets by name

## Problem

#242 (PR #247) lets Nixi look at and move on the phone's screen through `omarchy phone`, with
one connected Android device. With a phone and a tablet both connected, `omarchy phone`
needs `--device <serial>`. Without it, the `status` check Nixi runs before every action exits 3,
and Nixi only says "Several phones are connected: pick one on the phone". Nothing runs. The
owner has no way to say which device he means: "open Spotify on my tablet" or "what's on the
Pixel's screen" do not work.

The device list exists only inside `omarchy phone`'s error report. With several devices, its
`status --json` exits 3 and writes two lines on stderr. The first is the reason, "More than one
phone is connected. Pick one with --device". The last is `{"candidates":[{"serial":…,"model":…}]}`
(Omarchy `default/phone/omarchy_phone/device.py` `pick()`, `cli.py` `main()`). #242
deliberately never reads stderr, because other reasons can quote the screen. So this task
changes a privacy boundary, and it is graded heavy.

Exit 3 also means other things. A `--device` that is no longer connected exits 3 with "No
phone <serial> is connected" and serial-only candidates. A phone server's "gone" reply exits 3
with a reason the device writes and no list.

## Proposed outcome

- **O1.** With two devices connected, "open Spotify on the Pixel" / "åpne Spotify på Pixelen" /
  "otwórz Spotify na Pixelu" opens Spotify on the Pixel only. Both the check and the action
  carry `--device <the Pixel's serial>`, and no action runs on the other device.
- **O2.** "what's on the Pixel's screen" / "hva står på skjermen til Pixelen" / "co jest na ekranie
  Pixela" reads that device's screen onto #242's private card. Every #242 rule for read text
  still holds: Back never brings the card back, speech is local only, and nothing is logged.
- **O3.** A name the owner gives a device in Settings → Phone ("tablet") picks that device by
  voice: "open Spotify on my tablet" acts on its serial. If the named device is not connected,
  Nixi says so ("Your tablet isn't connected") and runs nothing, even when another device is.
- **O4.** Saving a name in Settings → Phone keeps the names of devices that are not connected
  now. Names are merged, not replaced, and a name survives a restart. A name already given to
  another device is refused with a reason.
- **O5.** With several devices connected and no device named, or a name that matches more than
  one device, Nixi says the connected models ("Pixel 8 and SM-X710") and runs nothing.
- **O6.** One rule covers an unknown name. A device phrase whose name matches no connected
  model, no owner name and no generic word ("open the door on the left") is not a phone command.
  It goes on as any unmatched phrase does, whatever the phone-screen state. The exact #242
  phrases keep their #242 answers.
- **O7.** Nixi trusts a device list only from an exit 3 of an untargeted `status`, when stderr
  holds `pick()`'s "More than one phone is connected" reason and the last line has the exact
  schema: a list of serial and model pairs, serials matching `[\w.:+-]+`. Any other exit 3 means
  "several devices, no list", and Nixi gives the #242 answer.
- **O8.** If a targeted check (`status --device <serial>`) exits 3, the device has gone. Nixi
  says so and runs nothing. It never picks another device or retries without `--device`.
- **O9.** The whole list is used, with no cap. If a list cannot be read completely, Nixi does
  not pick from it.
- **O10.** Nothing from stderr, other than the validated serials and models, reaches speech, a
  card, a log or a model. The models are said only in O5's reply, and serials appear only in
  Settings → Phone.
- **O11.** The Norwegian and Polish inflected forms work as device words: "på nettbrettet",
  "na tablecie", "na telefonie", and model names with a case ending ("Pixelen", "Pixelu").
  "otwórz Spotify na tablecie" still works with one device connected and no owner names, as it
  does in #242.
- **O12.** On the owner's desktop, with a phone and a tablet connected and the tablet named
  "tablet" in Settings, "open Spotify on my tablet" opens it on the tablet (post-merge).

## Affected users and systems

- The owner, by voice, on hosts with Omarchy Phone and more than one Android device connected.
- `app/server.py`: the `omarchy phone` runner, the `status` check, the phone-screen quick
  answers, `/api/phone/screen`, the Settings save and the CFG defaults.
- `app/quick.py`: matching of the phone-screen phrases, and `app/lang/{en,nb,pl}.json`.
- `app/static/index.html`: Settings → Phone.
- `tests/test_phone_screen.py`, `tests/phone_screen_fit.mjs` and `tests/test_phone_screen_fit.py`.
- `docs/GUIDE.md`, the phone-screen section.
- Not affected: the click rule for agent phone commands. It already accepts `--device <serial>`
  on read-only forms (`_phone_fields`, `app/server.py:1119`), and the bridge's
  `send-policy.js` is unchanged. Omarchy itself is not changed either.

## Constraints

- Must build on #242 (PR #247, including 081c106, which saves `phone_screen_on`). Nothing here
  merges before #247.
- Only the look-and-move verbs from #242. No new verbs, and never press, type, tap or swipe.
- No shell. The argv stays a list, and a serial is checked with the `_phone_fields` regex before
  it is passed.
- stderr is read for `status` only. Every other verb keeps `DEVNULL`. Nothing from stderr is
  printed or logged, and neither are the model list or a serial.
- State what Nixi cannot prevent. To build its list, `pick()` reads `ro.serialno` and
  `ro.product.model` from every connected device through `adb shell getprop`. So the other
  device is queried, read-only, but no action runs on it. `pick()` also folds one device's USB
  and Wi-Fi links into one entry.
- Tests run under `nixi_env` (`_ServerEnv`) with a fake `omarchy` on `PATH`. No phone, adb or
  real `omarchy phone` runs, and nothing touches the real HOME or `XDG_RUNTIME_DIR`. Page tests
  run in headless Chromium with `--disable-gpu`.
- Settings builds its device rows with `textContent`, never `innerHTML`, because the model comes
  from the device.
- en, nb and pl, in natural wording, avoiding the reserved phrase list (`app/plugins.py:49`).

## Open questions

- **Decided** (owner's pre-approval, on the team lead's recommendation): keep naming devices in
  Settings → Phone (O3), because a model string never says "tablet". Spoken model names alone
  were the smaller option and are rejected.
- With one device connected and a generic word that names no device ("open Spotify on my
  tablet" while only the phone is connected and no names are set), #242 acts on that one device.
  Keep that, or answer "Your tablet isn't connected"? The draft keeps #242's behaviour, and O3
  covers the case once the tablet has a name.

**Decided** (2026-12-23, under the owner's pre-approval, which takes the recommendation): with one device connected and a generic word that names no device, Nixi keeps #242's behaviour and acts on that one device.
