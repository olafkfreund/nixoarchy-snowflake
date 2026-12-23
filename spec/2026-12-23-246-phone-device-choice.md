---
status: approved
issue: 246
intent: intent/2026-12-23-246-phone-device-choice.md
---

# Spec: choose between several phones and tablets by name

Line numbers are on this branch at `bb87ff3`: the #242 branch with 081c106, plus the approved
intent. The Omarchy references are to the installed library,
`default/phone/omarchy_phone/{device,cli,errors}.py`.

Revision 1 applies the Codex spec review, round 1 (F1-F9). F1 is answered by verifying the
picked device (option A, below), so the intent is unchanged. Revision 2 applies round 2 (F1-F8):
- the grouping wording and the serial check as the guard;
- device-word groups for owner names;
- no stripping at capture;
- an unknown pool for `several` without a list;
- owner-name ambiguity resolved against connected devices;
- falling through to the later quick matchers;
- the app check before the state rows;
- the dry matcher using the name matcher.

## Design

### 1. The runner and the device list (O7, O9, O10)

**The runner.** `phone_screen()` is at `app/server.py:11512-11529`. Its new signature is
`phone_screen(verb, *args, as_json=False, device=None)`, and its argv is built in this order:

```
["omarchy", "phone", verb, *args] + ["--device", s] + ["--no-changes"] + ["--json"]
```

- `--device s` is added only when a device is given.
- `--no-changes` is added for every verb but `read` and `status`, as in #242.
- `--json` is added only with `as_json`.

`device` must pass `_phone_fields`' serial rule (`:1125`): `[\w.:+-]+`, not starting with `-`.
A device that fails returns `("failed", "")` without running. There is no shell, and the timeout
stays 20 s.

**stderr.** stderr stays `subprocess.DEVNULL` for every verb but `status`. For `status`, stderr is
piped. When the exit is not 3, the captured text is dropped unread.

**Exit 3 on `status`.** `_phone_candidates(err, targeted)` returns one of three values:

- `"gone"`: when targeted. Omarchy prints "No phone <serial> is connected" (`device.py:74`), or
  the phone server sent a `gone` reply (`device.py:182-184`). Either way the device is unusable.
  Nothing in `err` is parsed.
- a list of `(serial, model)` pairs: untargeted, when all of these hold:
  - `err` has exactly two non-empty lines;
  - the first is exactly `More than one phone is connected. Pick one with --device`
    (`device.py:88`);
  - the second parses as JSON to a dict whose only key is `candidates`;
  - that is a list of two or more dicts, each with exactly the keys `serial` and `model`, both
    strings;
  - every serial passes the serial rule, and no serial repeats.

  Each model is reduced to `[\w .+-]` and 40 characters. There is no cap (O9). If any entry fails
  a check, the whole list is dropped.
- `None`: otherwise, meaning "several, no list".

Nothing from `err` is printed, logged, stored or returned except the validated pairs. The reason
line is compared, never kept.

**How far the list can be trusted (option A).** Omarchy's `cli.run()` builds `Phone(device)`,
whose first step is `pick()` (`cli.py:141`, `device.py:144`). With two or more distinct devices,
`pick()` raises its own report before any call to a phone server (`device.py:67-89`). The only
other exit-3 source on `status` is a phone server's `gone` reply (`device.py:182-184`), which
needs `pick()` to have returned one device. `pick()` returns one device when one transport is
ready, or when several transports share a non-empty `ro.serialno` and model, which it treats as one
device on USB and Wi-Fi (`device.py:81-87`). So a list that is not `pick()`'s real report can only
appear when there is **one device after Omarchy's transport grouping**, and its text comes from
Omarchy's own server on that device.

The two-line rule is therefore a cheap filter, not proof. The guard is the **serial check** in
the targeted probe of the picked device (section 4, step 7):

- A forged serial for a device that isn't connected exits 3 there, which means gone.
- The probe's stdout `serial` must equal the picked serial. Otherwise the reply is
  `phone.cant_tell` and nothing runs.

The stdout `model` re-match is a consistency check only, not a security claim. It comes from the
same server, so it adds nothing against a lying server.

**Residual risk, stated plainly.**

- The models spoken in O5's reply (`phone.several_which`) come from the stderr list, sanitized to
  `[\w .+-]` and 40 characters, and are **not verified**.
- With a forged list, the one confirming probe can reach the only connected device even though the
  owner named a model that device does not have. No action follows: the re-match or the serial
  check stops it.
- Both need Omarchy's own on-phone server to lie, with one device connected.

**The confirming probe** (the only extra `omarchy` run this feature adds):

- one read-only `status --device <serial> --json`, for the one picked serial only;
- the serial has already passed the serial rule, and the call is an argv list with no shell;
- it runs only after an untargeted `status` reported `several`, so at most one probe per voice
  command, and at most the number of candidates;
- if it times out, fails, exits 3 or returns anything but a ready status whose `serial` equals the
  picked serial, Nixi treats the list as unreadable (O9). It says why and runs nothing.

It probes the device the owner named, which the action would touch anyway. The other device is
never probed by Nixi.

### 2. The status check (O1, O8)

`phone_screen_status(device=None)` is at `:11532-11547` and still returns `(state, st)`.

- `state` is one of `missing | off | no_phone | several | ready | gone`. `gone` occurs only when
  targeted.
- `ready` now also requires `st["serial"]` to be a string that passes the serial rule. Otherwise
  the state is `no_phone` (F9). `st["model"]` is used only when it is a string.
- For `several`, `st` is `{"candidates": pairs}`, or `None` when there is no list.

`/api/phone/screen` (`:13443`) is covered in section 5.

### 3. Phrases (O1, O2, O6, O11)

**The lists** (`app/lang/en.json:368-395`, `nb.json:369-393`, `pl.json:428-452`). Each phone-screen
key gains `{device}` templates: `phone_open`, `phone_screen`, `phone_home`, `phone_back`,
`phone_scroll_down`, `phone_scroll_up`, `phone_locked` and `phone_front`. In `phone_open`, the
templates that name a device in plain words become `{device}` templates, and the old wording is
removed:

- en: "open {app} on my phone" and "open {app} on my tablet" → "open {app} on my {device}";
- nb: "åpne {app} på telefonen" and "åpne {app} på nettbrettet" → "åpne {app} på {device}";
- pl: "otwórz {app} na telefonie" and "otwórz {app} na tablecie" → "otwórz {app} na {device}".

So "phone" and "tablet" reach the server as spoken device words. With one device and no names
they act as in #242 (section 4, generic).

At least these templates (en / nb / pl):

| key | en | nb | pl |
|---|---|---|---|
| open | open {app} on the {device}; open {app} on my {device} | åpne {app} på {device} | otwórz {app} na {device} |
| screen | what's on the {device}'s screen; what's on the {device} screen | hva står på skjermen til {device}; hva står på skjermen på {device} | co jest na ekranie {device} |
| home | go home on the {device} | gå til startskjermen på {device} | przejdź do ekranu głównego na {device} |
| back | go back on the {device} | gå tilbake på {device} | cofnij na {device} |
| scroll down / up | scroll down on the {device} / scroll up on the {device} | rull ned på {device} / rull opp på {device} | przewiń w dół na {device} / przewiń w górę na {device} |
| locked | is the {device} locked | er {device} låst | czy {device} jest zablokowany |
| front | what's open on the {device} | hva er åpent på {device} | co jest otwarte na {device} |

The other exact #242 phrases ("go back on my phone", "what's on my phone screen" and so on) stay
exact and carry no device. They keep their #242 answers (O6).

**Matching order** (`app/quick.py:361-377`, which today runs the `phone_open` `{app}` loop at
`:363` before the exact phrases at `:376`). For each language, the active one and then English:

1. the exact phrases of every screen key;
2. templates with `{device}` (with `{app}` too, for `phone_open`).

After the conversion above, no `{app}`-only template is left. A helper, `_screen_phrase(t,
phrase)`, builds the regex:

- `{app}` → `(?P<app>.+)`;
- `{device}` → `(?P<device>[\w .'-]{1,30})`. The captured spelling is kept as it is, with nothing
  stripped: "Sam's" stays "sam's", so an owner name "Sam's" matches exactly, and a possessive
  reaches "Sam" only through the en ending `'s` (section 4). A word with a digit ("8's") stays a
  word with a digit and matches only an equal word.

The input `t` is already lowercased by `quick.handle` (`:440`), so `app` and `device` are lowercase.
The action is `{"do": …, "device": d}` (plus `app`). The earlier matchers still win: WhatsApp
before `_phone` (`:494`), and `phone_find` / `send` / `send_shot` / `status` (`:353`).

**Device words** (edit 8). A new map, `phone_device_generic`, per language, groups the device
words by meaning. The groups are the same across languages and only the device logic reads it:

- en: `{"phone": ["phone", "mobile"], "tablet": ["tablet"], "device": ["device"]}`
- nb: `{"phone": ["telefon", "telefonen", "mobil", "mobilen"], "tablet": ["nettbrett",
  "nettbrettet"], "device": ["enhet", "enheten"]}`
- pl: `{"phone": ["telefon", "telefonie", "telefonu"], "tablet": ["tablet", "tablecie",
  "tabletu"], "device": ["urządzenie", "urządzeniu"]}`

The group of a word is the union of that group's words over all three languages. So "tablecie",
"nettbrettet" and "tablet" share the group `tablet`. That is how an inflected device word reaches an
owner name whose stem changes (section 4, step 3). The existing `phone_generic` and `_phone_phrase`
(`:343`) are untouched, so find, send and status matching do not change.

**The dry matcher** (`quick.matches`, `:327`, used by `plugins.py:58` to reserve phrases). Under
`_dry`, a `{device}` template counts as a match only when `d` resolves without a pool, through the
same name matcher as section 4's steps 1-3 (exact name, endings, device-word groups). Owner names
come from a hook, `quick.phone_screen_names`, which the server sets to a function returning the
filtered names, like `phone_device_name` (`quick.py:25`). Standalone, the hook is unset and only the
device words count. Model names cannot be known without running `status`, so "open X on the Y"
with an unknown Y does not reserve a plugin phrase.

**Standalone `plugins.py --check`.** There `quick.cfg` is `None`. A phrase the dry matcher no longer
claims can reach `_find_project` → `projects()` → `cfg.get` (`quick.py:295`), which raises, and
`reserved()` then answers True (`plugins.py:58-60`). The plan writes a standalone-check test first
that pins `reserved("open the door on the left")` before and after. A `cfg is None` guard in
`projects()` is added only if that test shows a change in behaviour.

**Unknown device names fall through to the later matchers** (F6). `quick.handle(text,
device_templates=True)` gains that keyword. With `False`, `_phone` skips the `{device}` templates.
When `phone_screen_quick` answers `None` for a device action (section 4, `unknown`), `/api/quick`
(`:13422`) runs `quick.handle(said, device_templates=False)` once more and sends that result
through the same dispatch as any quick answer. So "open the door on the left" still reaches the
project switch (`_find_project`, `:310`, after `_phone` at `:498`), sessions and the rest. Only if
that also gives nothing does it answer `{"handled": false}` (`:13437`).

### 4. Choosing the device (O1, O3, O5, O6, O8)

**Words and endings** (edit 2). Spoken text and names are casefolded and split on spaces. A
spoken word *w* matches a word *m* (from a model or an owner name) when either holds:

- *w* == *m*;
- *m* is at least 3 letters with no digit, and *w* == *m* + an ending from this list:
  - en: `'s`, `s`
  - nb: `en`, `et`, `a`, `ens`, `ets`
  - pl: `a`, `u`, `em`, `ie`, `y`, `owi`

A word containing a digit ("8", "8a", "s23") matches only an equal word. There is no open suffix,
so "pixelated" does not match "pixel", while "pixelen", "pixela" and "pixelu" do. The endings of
all three languages apply whatever the active language, because device names are spoken across
languages.

**Names** (filtered at use). `names` is built from `CFG["phone_screen_names"]`:

- a non-dict value counts as `{}`;
- keys must pass the serial rule;
- values must be strings matching `[\w .'-]{1,30}`;
- a name that two serials share (casefolded, spaces collapsed) is dropped.

**`phone_screen_pick(d, pool, names)`** returns:

- `("serial", s, how)`: this device, with `how` being `name` or `model`;
- `("away", name)`: an owner name, none of whose devices is connected;
- `("owner", None)`: an owner name, when `pool` is unknown (membership not decided);
- `("generic", None)`: no particular device;
- `("many", labels)`: more than one connected match;
- `("unknown", None)`: nothing matches.

It tries, in order:

First, `d` loses a leading "my", "the", "min", "mitt" or "mój".

1. **Owner name, exact:** `d` equals a name, word for word.
2. **Owner name, endings:** every word of `d` matches the corresponding word of a name, and the
   word counts are equal. This step runs only if step 1 found nothing.
3. **Owner name, device-word group:** `d` is one word in a `phone_device_generic` group, and a
   name equals a word of that same group. For example, "tablecie" reaches a name "tablet" or
   "nettbrett". This runs only if steps 1-2 found nothing.

   The first of steps 1-3 that finds anything decides. Its hits are resolved against `pool`:
   - `pool` unknown: `owner`;
   - one hit connected: `serial` (`name`);
   - hits, none connected: `away`, with the first hit's name;
   - two or more connected: `many`, labelled by **those devices' models** (O5).
4. **Device word:** `d` is in a `phone_device_generic` group (any language), and no owner name is
   in that group: `generic`.
5. **Model:** every word of `d` matches some word of a device's model in `pool`. This is skipped
   when `pool` is unknown. One device: `serial` (`model`). Two or more: `many`, labelled by their
   models.
6. Otherwise: `unknown`.

`pool` is set by the state:

- `several` with a list: the candidate pairs;
- `ready`: `[(st["serial"], st["model"])]`;
- `no_phone`: `[]`;
- `missing`, `off` and `several` without a list: **unknown** (`None`).

With an unknown pool, membership is never decided, so nothing is ever reported away without a
readable list (F4).

**`phone_screen_quick(r)`: the decision table** (`:11557-11609`, edit 4).

1. A `do` outside the allowlist → `None`, as today.
2. **No device in the action:** exactly #242. The app check comes first (`:11562`), then the status
   check and its answers. One change: `several` with candidates now replies `phone.several_which`
   with all models; without candidates it is still `phone.several`.
3. **A device in the action:** first run `state, st = phone_screen_status()`. This runs no
   subprocess when the state is `missing` or `off`. Then `phone_screen_pick(d, pool, names)`.
4. If the result is `unknown`: return `None`. `/api/quick` then re-runs the quick matchers without
   device templates (section 3, F6). Only the status check has run.
5. **The app check** (F7): for any other result, the `screen_open` app check (`:11562`) runs now,
   before the state rows. So "open tel:x on my phone" still answers `phone.refused_link` with the
   switch off, as in #242, and "open tel:x on the left" falls through as unknown.
6. Apply the first row that matches, top to bottom:

   | pick result | state | reply | runs |
   |---|---|---|---|
   | `owner` / `generic` / `serial` / `many` / `away` | `missing` / `off` | #242's `phone.missing` / `phone.screen_off` | nothing more |
   | `owner` / `generic` | `several` without a list | `phone.several` (#242) | nothing more |
   | `away` | `no_phone` / `ready` / `several` with a list | `phone.device_away` {name} | nothing more |
   | `many` | `ready` / `several` with a list | `phone.several_which` {models of the matches} | nothing more |
   | `generic` | `no_phone` | `phone.no_phone` | nothing more |
   | `generic` | `ready` | continue as in #242 with that device | step 7 is skipped |
   | `generic` | `several` with a list | `phone.several_which` {all models} | nothing more |
   | `serial` | `ready` | continue, `device=s` | step 7 is skipped: `st` is already that device's stdout |
   | `serial` | `several` with a list | step 7 | the confirming probe |

   Reachability:
   - `owner` occurs only with an unknown pool.
   - `serial` and `many` need a known pool with devices in it.
   - With `no_phone` the pool is `[]`, so only `away`, `generic` or `unknown` occur there. An owner
     name gives `away` (O3), and `many` cannot occur.
   - `unknown` gives `None` in every state, so a device phrase that names nothing known never
     answers as a phone command (O6).
7. **The confirming probe** (section 1): `phone_screen_status(device=s)`.
   - `gone` → `phone.device_gone`, nothing runs (O8).
   - `ready` with `st["serial"] == s` → continue with `device=s`. `st` is now that device's own, for
     "locked" and "what's open". This serial check is the guard.
   - When `how == "model"`, `phone_screen_pick(d, [(s, st["model"])], {})` must again give
     `serial`, a consistency check. If it does not, the reply is `phone.cant_tell`.
   - `ready` with another serial → `phone.cant_tell`, nothing runs.
   - `missing`, `off`, `no_phone`, `several`, a timeout or `failed` → `phone.failed`, nothing runs.
8. **Act** as in #242 (`:11570-11609`), passing `device=s` to every runner call (`:11581`, `:11585`,
   `:11589`, `:11591`) when a serial was chosen.

With one device connected and a generic word or no device named, the behaviour is exactly #242's
(the intent's decided question).

**Lang keys** (en / nb / pl):

- `phone.several_which`: "Several are connected: {labels}. Say which one, or name them in Settings
  → Phone." `{labels}` is joined with the language's "and", and empty models are left out.
- `phone.device_away`: "Your {name} isn't connected."
- `phone.device_gone`: "That device isn't connected any more."

`phone.cant_tell`, `phone.failed`, `phone.several`, `phone.no_phone`, `phone.missing` and
`phone.screen_off` exist already.

### 5. Names in Settings (O3, O4)

**Saving** (edit 3). The settings POST is at `:13202-13345`. It accepts `phone_screen_name:
{"serial": s, "name": n}`, one device per request.

- `s` must pass the serial rule.
- `n` is stripped. An empty `n` removes the name. Otherwise `n` must match `[\w .'-]{1,30}`.
- Anything else → 400 `{"error": "phone_screen_name needs a serial and a name of letters,
  digits, spaces, ' . -"}`.

A valid request sets a marker, `upd["phone_screen_names"] = None`, **before** the `if upd:` guard
(`:13332`), so a request that only saves a name reaches the save block. Inside the existing `with
_switch_lock: with _config_lock:` (`:13337-13342`), beside the `voice_by_lang` merge (`:13340`):

1. Rebuild `names` from `CFG.get("phone_screen_names")`, with a non-dict counting as `{}` and
   non-string entries dropped.
2. Uniqueness: if another serial already holds `n` (casefolded, spaces collapsed), return 409
   `{"error": "name_taken"}` before `save_config`. Nothing in that request is saved.
3. Remove or set `names[s]`, and put the result in `upd["phone_screen_names"]`.
4. `save_config(**upd)` (`:7590`) writes `config.json`.

The same lock covers the read, the check and the write, so two saves of different serials both
survive, and two saves of the same name give one success and one 409. Names survive a restart
through `config.json`. `phone_screen_names` defaults to `{}` (`:286`) and is **not** in
`SHARED_RULES` (`:325-360`): names stay per machine.

**The probe** (edit 5). `/api/phone/screen` (`:13443`) returns `{"state", "devices"}`, and each
device row is `{serial, model, name, status}`:

- `ready`: one row from the stdout `status` (`connected`).
- `several` with a list: one row per pair (`connected`). These models are unverified and only
  displayed.
- Saved names whose serial is not among those rows are added with `model: ""` and status `away`,
  but only when the probe succeeded (`ready` or `several` with a list). Otherwise the state is
  `missing`, `off`, `no_phone`, `several` without a list, or the probe failed, and the saved names
  are listed with status `unchecked`. Absence is never claimed on a failed probe.
- A saved name that fails `[\w .'-]{1,30}` (a hand-edited config) is still returned, with
  `speakable: false`.

**The page** (`app/static/index.html:6029-6037`). `phoneScrProbe` keeps `j.devices`, and
`renderPhone()` draws the rows under `#phoneScrStat`, built with `textContent` and `value`, never
`innerHTML`:

- Each row shows the model (or "not connected" / "not checked"), the serial and an `<input
  maxlength=30 pattern="[\w .'-]{1,30}">` holding the name.
- On `change`, it calls `post('/api/settings', {phone_screen_name: {serial, name}})`. A 409 shows
  "That name is already used" on the row, and a 400 shows the pattern hint.
- A saved name with `speakable: false` is shown as it is, with the hint "Nixi can't hear this name:
  use letters, digits, spaces and ' . -". It is not dropped, and voice ignores it until it is
  changed.

The "several" status line becomes "Several devices are connected: name them below".

### 6. Docs

`docs/GUIDE.md:336-360` gets one paragraph covering:

- picking a device by its name or model, and naming devices in Settings → Phone;
- the answers for several devices with no name, a gone device and an unknown name;
- that Omarchy reads each connected device's serial and model (`getprop`) to list them;
- that Nixi checks only the device you named.

The clause at `:354` changes to match.

## Alternatives rejected

- **Model names only, no Settings names.** Smaller, but a model never says "tablet", so the issue's
  own example could not work. The owner rejected it (intent, Decided).
- **Confirming every candidate with a targeted `status`** (round-1 proposal). Each `status` builds
  `Phone(serial)` and calls `info` and `tree`. Its first call may push and start Omarchy's control
  server on that device (`device.py:187-192`, `:232-256`) and reads its UI tree. On the device
  the owner did not name, that breaks the intent's constraint ("queried, read-only, … no action
  runs on it").
- **Naming no models in O5's reply.** It would avoid the unverified-model risk but change O5's
  wording.
- **Trusting any exit-3 JSON by its shape.** A phone server's `gone` reason is device-written.
- **A cap on candidates.** A cut list can make an ambiguous model look unique (O9).
- **An open prefix rule.** "pixelated" would match "pixel", and two names like "Pix" and "Pixel"
  could both match.
- **Adding the inflected forms to `phone_generic`.** That would change `_phone_phrase`'s
  find/send/status matching.
- **`phone_screen_names` as a shared `dict_str` setting.** Declarative config could feed in
  aliases, and the whole-value replace would drop offline names.
- **Running `adb devices -l` from Nixi,** or mapping Flux/KDE Connect names (`app/phone.py:121`):
  adb back in Nixi, and nothing links those names to adb serials.
- **Asking "which one?" and waiting for an answer.** Needs conversation state for a rare case.
- **Re-checking without `--device` after a targeted exit 3.** It could act on the other device.

## Risks

- **Unverified models in O5's reply.** See section 1. Sanitized, 40 characters, and forgeable only
  by Omarchy's own on-phone server with one device connected.
- **Omarchy wording changes.** The list is then never trusted, and Nixi gives #242's "several"
  answer: safe, but the feature goes quiet. A test pins the text.
- **The other device is queried by Omarchy.** `pick()` runs `getprop ro.serialno` and
  `ro.product.model` on every connected device. These are read-only, and Nixi itself never probes
  a device the owner did not name. Stated in the GUIDE.
- **One device on USB and Wi-Fi.** `pick()` folds it into one entry, as in #242.
- **A device phrase catching unrelated speech.** It acts only when the name resolves; otherwise
  it falls through. It costs one `status` run, and only while `phone_screen_on` is set.
- **A race between the checks.** A device that leaves before the confirming probe → `gone`. One
  that leaves after it → #242's `phone.failed`.
- **Plugins.** A plugin phrase naming a model ("open X on the pixel") is not reserved, because the
  dry matcher cannot know models. The server's quick route still runs first for such phrases.
- **Hand-edited config.** Filtered at use, shown in Settings, and never crashes the handler.
- **The second quick pass** (F6). An unknown device phrase runs the quick matchers twice. The
  first pass only returned the device action, with no side effect, so the second pass, without
  device templates, is the phrase's only real run. With the switch
  off or Omarchy missing, a model name ("open spotify on the pixel") cannot be resolved without
  `status`, so it falls through to the later matchers instead of answering "off". Owner names and
  device words still get #242's state answer.

## Verification

Every test runs under `nixi_env` (`_ServerEnv`, `tests/test_speakable.py:14`), with the fake
`omarchy` on `PATH` from `PhoneScreenRunTest.write_fake` (`tests/test_phone_screen.py:121`). Each
run is recorded in `argv.log`, whose rows start with `phone` (`:125`). No phone, adb or real
`omarchy` runs.

**Fixtures** (edit 6). `write_fake` gains modes, each with its own markers:

- **discovery:** an untargeted `status` exits 3 with exactly Omarchy's two stderr lines and nothing
  else. P1 is "Pixel 8" and T1 is "SM-X710", or as the case sets.
- **targeted:** `status --device <s>` answers per serial, with exit 0 and JSON stdout carrying
  `serial` and `model`, or exit 3, or a timeout.
- **contaminated:** every other run writes `ERR-MARK` lines to stderr, as the current fake's
  `SENTINEL-ERR` line does (`:126`).
- **read:** stdout `READ-TEXT`, which may legitimately reach the private card.

Speech is observed by patching `Speaker.say`, events by patching `BUS.pub`, and Nixi's own output
with `contextlib.redirect_stdout` / `redirect_stderr`. Each phrase goes through
`/api/quick` with the existing `api_quick(text)` helper (`tests/test_phone_screen.py:149`). The
`quick(action)` helper (`:146`) calls `phone_quick` directly and is used only for action-level
cases.

- **O1:** "open spotify on the pixel" / "åpne spotify på pixelen" / "otwórz spotify na pixelu". The
  argv log is exactly `phone status --json`, `phone status --device P1 --json` and `phone open
  spotify --device P1 --no-changes`, with no T1 row.
- **O2:** the three read phrases. The read row is `phone read --device P1`. The card is kind
  `phone_screen` with `READ-TEXT`, and the #242 read checks are reused (`:249`). No `ERR-MARK`
  appears anywhere.
- **O3:** `phone_screen_names = {"T1": "tablet"}`. "open spotify on my tablet" acts with `--device
  T1`, after the T1 probe. With only P1 ready, the reply is `phone.device_away`. With
  `no_phone`, the reply is `phone.device_away` too. In both cases the log holds only status
  rows.
  - Device-word groups (F2): with T1 named "tablet", "otwórz spotify na tablecie" (pl active) and
    "åpne spotify på nettbrettet" (nb active) act with `--device T1` when T1 is connected. With
    only P1 ready, they reply `phone.device_away` and nothing runs on P1.
  - Unknown pool (F4): with `several` and no list, "open spotify on my tablet" replies
    `phone.several` (#242), never `phone.device_away`.
  - Name ambiguity (F5): names "Pixel" (P1) and "Pixelen" (T1), spoken "pixelens", gives:
    - both connected → `phone.several_which` with the two models;
    - only P1 connected (ready) → acts on P1;
    - `no_phone` → `phone.device_away`.
- **O4:** handler tests on the real POST route:
  - a name-only POST saves;
  - a POST for P1 keeps T1's name while T1 is offline;
  - `config.json` holds both, and a reimport under the same `nixi_env` still resolves "tablet";
  - "Tablet" for another serial gets 409, and `config.json` is unchanged;
  - two threads saving different serials both survive, and two saving the same name give one 200
    and one 409;
  - a non-dict saved value is replaced cleanly.

  `phone_screen_fit.mjs` (headless, `--disable-gpu`), with the real probe handler run first in
  `test_phone_screen.py` for `ready`, `several` and a failed probe:
  - the rows and their statuses, including an `away` row and an `unchecked` row;
  - a `speakable: false` row showing its hint;
  - a change posting one serial;
  - a stubbed 409 showing "That name is already used".
- **O5:** two distinct models with no device named → `phone.several_which` with "Pixel 8" and
  "SM-X710", and only the untargeted status row in the log. Two "Pixel 8" devices with "on the
  pixel" → the same reply, with no probe.
- **O6:** "open the door on the left" through `/api/quick` in each state (`missing`, `off`,
  `no_phone`, `ready`, `several` with a list, `several` with no list) → `{"handled": false}`, and
  no row other than a status row. "open tel:x on the left" also falls through. The exact #242
  phrases keep their replies (`test_preflight_failures_run_no_action`, `:223`, plus phrase-level
  cases through `api_quick`).
  - Re-dispatch (F6): with a project "door" configured (`quick.cfg["projects"]` under `nixi_env`),
    "open the door on the left" through `api_quick` switches to that project, as it does without
    the feature.
  - App check (F7): "open tel:x on my phone" with `phone_screen_on` False still answers
    `phone.refused_link`.
  - Dry matcher (F8): with the server's hook set, `quick.matches("open the door on the left")` is
    False, while `quick.matches("open spotify on my tablet")` and, with T1 named "tablet",
    `quick.matches("otwórz spotify na tablecie")` are True.
  - Standalone check (F8): a test written first runs `plugins.reserved("open the door on the
    left")` with `quick.cfg` None, on the base commit and after the change. If the result changes,
    `projects()` gets a `cfg is None` guard; otherwise no guard.
- **O7:** a table of untargeted exit-3 stderr cases. Only the exact two lines give a list. Each of
  these gives `phone.several` with no probe and no action:
  - the reason alone;
  - the reason plus a list with an extra key;
  - a different first line plus a valid list;
  - three lines;
  - a duplicate serial;
  - a bad serial;
  - one candidate.

  **Forged list:** one connected device, P1 "Pixel 8", whose `status` exits 3 with the exact two
  lines naming X9 "Pixel 8" and T1 "SM-X710". "on the pixel" probes X9, gets exit 3, and replies
  `phone.device_gone`, with no action. A forged list naming P1 as "SM-X710" makes the P1 probe
  return model "Pixel 8", so the re-match fails and the reply is `phone.cant_tell`, with no
  action. Exit 1 with valid list text gives `phone.no_phone` (`:11529`, `:11547`).
- **O8:** the P1 probe exits 3 → `phone.device_gone`, and the log has no third status row and no
  action. A probe timeout or exit 1 → `phone.failed`, with no action.
- **O9:** ten candidates, the tenth with the same model as the first, and "on the pixel" →
  `phone.several_which`, with no probe. A list whose fifth entry has a bad serial →
  `phone.several`, and nothing is picked. A probe that fails → nothing runs (O8 rows).
- **O10:** across every case above, no reply, card, `Speaker.say` text, `BUS.pub` event or captured
  output contains `ERR-MARK` or the reason text. A serial appears in no reply, and models appear
  only in `phone.several_which`. A `mock` wrapping `subprocess.run` checks that `stderr` is `PIPE`
  only for `status`.
- **O11:** `PhoneScreenTest.test_screen_phrases` (`:11`) gets the device phrases, with separate
  expected device spellings for English and the active language. With pl active and no names,
  "otwórz spotify na tablecie" acts on the one ready device, and nb "åpne spotify på nettbrettet"
  does the same. "pixelated" does not match "Pixel 8".
  - Exact before endings: names "Pixel" (P1) and "Pixelen" (T1), saved in both orders, with
    spoken "pixelen", pick T1 every time.
  - No stripping (F3): names "Sam" (P1) and "Sam's" (T1), with "open spotify on the sam's", pick
    T1. A model "Galaxy 8" and spoken "8's" do not match.
- **O12:** after the merge, the owner, by voice, on the desktop with a phone and a tablet connected
  and the tablet named "tablet": "open Spotify on my tablet" opens it on the tablet. Manual; the PR
  says `Refs #246`.

Suite: `nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py
--exclude test_accessories_fit.py --exclude test_new_character_fit.py` → all pass.
