---
status: approved
issue: 246
spec: spec/2026-12-23-246-phone-device-choice.md
coders:        # the planning team's Claude agent implements, the manager checks and commits each step
  1: claude   # heavy and long across the run: a fresh agent that already holds this plan costs less than the manager's full context (owner asked for a team per issue, 2026-12-23)
  2: claude   # heavy and long across the run: a fresh agent that already holds this plan costs less than the manager's full context (owner asked for a team per issue, 2026-12-23)
  3: claude   # heavy and long across the run: a fresh agent that already holds this plan costs less than the manager's full context (owner asked for a team per issue, 2026-12-23)
  4: claude   # heavy and long across the run: a fresh agent that already holds this plan costs less than the manager's full context (owner asked for a team per issue, 2026-12-23)
  5: claude   # heavy and long across the run: a fresh agent that already holds this plan costs less than the manager's full context (owner asked for a team per issue, 2026-12-23)
tiers:
  1: "standard — phrase templates in three languages, a grouped word map and quick matching (no device selection), with phrase and dry-matcher tests"
  2: "heavy — privacy boundary: the runner starts reading status's stderr; fixed-schema parse with contamination tests"
  3: "heavy — security: which device an action runs on (pick, confirming probe, forged-list guard) and the /api/quick re-dispatch"
  4: "heavy — concurrency: the names merge, uniqueness check and save under _config_lock; plus the Settings rows"
  5: "light — GUIDE paragraph only, with the suite as its check"
reviewers:
  - codex          # plan review (agent-team on)
  - codex (diff)   # fresh diff review after step 5: the manager (Claude) implements every step in order, so another provider reviews
files:
  - plan/2026-12-23-246-phone-device-choice.md
  - app/quick.py
  - app/lang/en.json
  - app/lang/nb.json
  - app/lang/pl.json
  - app/server.py
  - app/static/index.html
  - tests/test_phone_screen.py
  - tests/test_plugins.py           # step 1: the standalone reservation check
  - tests/phone_screen_fit.mjs
  - tests/test_phone_screen_fit.py
  - docs/GUIDE.md
dependencies: []
---

# Plan: choose between several phones and tablets by name

Implements the approved intent `intent/2026-12-23-246-phone-device-choice.md` and spec
`spec/2026-12-23-246-phone-device-choice.md` (revision 2). Line numbers are on this branch at
`71511ce`: the #242 branch with 081c106, plus the approved intent and spec. The Omarchy
references are to the installed library, `default/phone/omarchy_phone/{device,cli,errors}.py`.

The approved decisions, carried over so this plan stands alone:

**Runner** (`app/server.py:11512-11529`):

- Signature `phone_screen(verb, *args, as_json=False, device=None)`.
- argv: `["omarchy","phone",verb,*args] + ["--device",s] + ["--no-changes"] + ["--json"]`, where
  `--no-changes` is for every verb but `read` and `status`, `--json` only with `as_json`, and
  `--device` only when given.
- The serial must match `[\w.:+-]+` and not start with `-` (the `_phone_fields` rule, `:1125`).
  Otherwise the result is `("failed","")` and nothing runs.
- There is no shell, and the timeout stays 20 s.
- stderr is `DEVNULL` for every verb but `status`. For `status` it is piped, and dropped unread
  unless the exit is 3.

**Exit 3 on `status`.** `_phone_candidates(err, targeted)` returns:

- targeted → `"gone"`;
- untargeted → a list of `(serial, model)` only when all of these hold:
  - exactly two non-empty lines;
  - line 1 is exactly `More than one phone is connected. Pick one with --device` (`device.py:88`);
  - line 2 is JSON whose only key is `candidates`;
  - that is a list of two or more dicts, each with exactly the keys `serial` and `model`, whose
    values are both strings;
  - every serial is valid, and none repeats.

  Each model is reduced to `[\w .+-]`, 40 characters. There is no cap.
- otherwise `None`.

Nothing from stderr is printed, logged, stored or returned beyond the validated pairs.

**Status** (`:11532-11547`). `phone_screen_status(device=None)` returns `(state, st)`, with state
in `missing | off | no_phone | several | ready | gone`:

- `ready` requires a valid string `st["serial"]`; otherwise the state is `no_phone`.
- `several` carries `{"candidates": pairs}`, or `None`.
- `gone` occurs only when targeted.

**Trust (option A).** A list that is not `pick()`'s real report needs one device after Omarchy's
transport grouping (`device.py:67-89`, `:144`, `:182-184`). The guard is the single confirming
`status --device <s> --json`, run only on the picked serial and only after `several`:

- its stdout `serial` must equal `s`;
- the model re-match is a consistency check only;
- a timeout, failure, exit 3 or mismatch means nothing runs.

Residual risk, stated in the GUIDE and the PR, in the spec's words:

- the models in `phone.several_which` are unverified;
- a forged list can only come from Omarchy's own on-phone server, with one device connected. It
  can make the one probe reach that only device even when the owner named a model it does not
  have. Then no action follows, because the serial check or the re-match stops it;
- with a forged list, an action runs only on that one connected device, and only when its own
  stdout serial equals the picked serial and its stdout model matches the spoken words.

The serial check proves which connected serial the action addresses. It does not prove that a
lying server's model is true.

**Phrases.**

- Each screen key gains `{device}` templates: `phone_open`, `phone_screen`, `phone_home`,
  `phone_back`, `phone_scroll_down`, `phone_scroll_up`, `phone_locked` and `phone_front`.
- In `phone_open`, "open {app} on my phone/tablet", "åpne {app} på telefonen/nettbrettet" and
  "otwórz {app} na telefonie/tablecie" become "open {app} on my {device}", "åpne {app} på
  {device}" and "otwórz {app} na {device}".
- Order per language (the active one, then en): exact phrases first, then `{device}` templates.
- `{app}` → `(?P<app>.+)`; `{device}` → `(?P<device>[\w .'-]{1,30})`, with nothing stripped.
- The earlier matchers still win: WhatsApp (`quick.py:494`) and find/send/status (`:353`).

The template table:

| key | en | nb | pl |
|---|---|---|---|
| open | open {app} on the {device}; open {app} on my {device} | åpne {app} på {device} | otwórz {app} na {device} |
| screen | what's on the {device}'s screen; what's on the {device} screen | hva står på skjermen til {device}; hva står på skjermen på {device} | co jest na ekranie {device} |
| home | go home on the {device} | gå til startskjermen på {device} | przejdź do ekranu głównego na {device} |
| back | go back on the {device} | gå tilbake på {device} | cofnij na {device} |
| scroll down / up | scroll down on the {device} / scroll up on the {device} | rull ned på {device} / rull opp på {device} | przewiń w dół na {device} / przewiń w górę na {device} |
| locked | is the {device} locked | er {device} låst | czy {device} jest zablokowany |
| front | what's open on the {device} | hva er åpent på {device} | co jest otwarte na {device} |

**Device words.** A new `phone_device_generic` map groups words by meaning, and a group spans all
three languages:

- en: `{"phone":["phone","mobile"],"tablet":["tablet"],"device":["device"]}`
- nb: `{"phone":["telefon","telefonen","mobil","mobilen"],"tablet":["nettbrett","nettbrettet"],"device":["enhet","enheten"]}`
- pl: `{"phone":["telefon","telefonie","telefonu"],"tablet":["tablet","tablecie","tabletu"],"device":["urządzenie","urządzeniu"]}`

`phone_generic` and `_phone_phrase` (`:343`) are untouched.

**Matching words.** Spoken text, names and models are casefolded, spaces are collapsed, and each
is split on spaces into words. A spoken word *w* matches a word *m* when *w* == *m*, or when *m*
has at least 3 letters and no digit and *w* == *m* + an ending:

- en: `'s`, `s`
- nb: `en`, `et`, `a`, `ens`, `ets`
- pl: `a`, `u`, `em`, `ie`, `y`, `owi`

All three lists always apply. A word with a digit matches only an equal word.

**`phone_screen_pick(d, pool, names)`** returns one of:

- `("serial", s, how)`, with `how` either `name` or `model`;
- `("away", name)`;
- `("owner", None)`;
- `("generic", None)`;
- `("many", labels)`;
- `("unknown", None)`.

`d` first loses a leading "my", "the", "min", "mitt" or
"mój". Then, in order:

1. owner name, exact;
2. owner name, by endings, with equal word counts;
3. owner name, by device-word group (`d` is one group word, and a name equals a word of the same
   group).

The first of steps 1-3 with any hit decides:

- pool unknown → `owner`;
- one hit connected → `serial`;
- hits, none connected → `away` (first name);
- several connected → `many`, labelled by those devices' models.

Then:

4. a device word with no owner name in its group → `generic`;
5. model words, skipped if the pool is unknown. **Every** word of `d` must match some word of the
   **same** device's model. One device → `serial` (`model`), several → `many` (their models);
6. otherwise → `unknown`.

`pool` by state:

- `several` with a list: the pairs;
- `ready`: `[(st["serial"], model)]`, where `model` is `st["model"]` when it is a string, else
  `""`. A status without `model` (the existing fixture, `tests/test_phone_screen.py:110`) still
  works, with no model words;
- `no_phone`: `[]`;
- `missing`, `off` and `several` without a list: unknown.

**The three uses of the saved names** (`CFG["phone_screen_names"]`; a non-dict counts as `{}`):

- **Voice** (`names` for the pick and the dry matcher): keys must be valid serials, values must
  match `[\w .'-]{1,30}`, and a name shared by two serials (casefolded, spaces collapsed) is
  dropped.
- **Display** (`/api/phone/screen`): every string value with a valid serial key is returned as it
  is, including names that fail the pattern, which get `speakable: false`. Nothing is dropped.
- **Uniqueness** (the POST, under the lock): it compares against every other serial's string
  value, casefolded with spaces collapsed, whether speakable or not.

**`phone_screen_quick` decision table.**

1. A `do` not on the list → `None`.
2. No device in the action → #242 exactly. The one change: `several` with candidates replies
   `phone.several_which` (all models).
3. A device in the action → run `phone_screen_status()`, then pick.
4. `unknown` → `None`.
5. Otherwise run the app check (`:11562`), then apply the first matching row:

| pick | state | reply |
|---|---|---|
| any | `missing` / `off` | #242 answer |
| `owner` / `generic` | `several` without a list | `phone.several` |
| `away` | `no_phone` / `ready` / `several` with a list | `phone.device_away` {name} |
| `many` | `ready` / `several` with a list | `phone.several_which` {models} |
| `generic` | `no_phone` | `phone.no_phone` |
| `generic` | `ready` | act as #242 |
| `generic` | `several` with a list | `phone.several_which` {all models} |
| `serial` | `ready` | act with `device=s` |
| `serial` | `several` with a list | confirming probe |

**The confirming probe** answers:

- `gone` → `phone.device_gone`;
- ready with the same serial → act with `device=s`, using the new `st`. When `how == "model"`,
  `phone_screen_pick(d, [(s, model)], {})` must also give `serial` (the singleton re-match with an
  empty names map, a consistency check). Otherwise → `phone.cant_tell`;
- a ready mismatch → `phone.cant_tell`;
- anything else → `phone.failed`.

Every runner call (`:11581`, `:11585`, `:11589`, `:11591`) gets `device=`.

**Re-dispatch.** `quick.handle(text, device_templates=True)`. When a device action gets `None`,
`/api/quick` (the phone dispatch at `:13423-13424`) re-runs `quick.handle(said, device_templates=False)` and dispatches that
result through the same chain. Only if that also gives nothing does it answer `{"handled": false}`
(`:13437`).

**Dry matcher.** Under `_dry`, a `{device}` template matches only when `d` resolves through steps
1-4 without a pool. Owner names come from a `quick.phone_screen_names` hook that the server sets,
like `phone_device_name` (`quick.py:25`). The standalone `plugins.reserved` behaviour is pinned by
a test written first, and a `cfg is None` guard in `quick.projects()` (`:295`) is added only if
that test shows a change.

**Settings.**

- The POST takes `phone_screen_name: {"serial", "name"}`. The serial must be valid. The name is
  stripped: empty removes it, otherwise it must match `[\w .'-]{1,30}`. Anything else → 400
  `{"error": "phone_screen_name needs a serial and a name of letters, digits, spaces, ' . -"}`.
- A valid request sets `upd["phone_screen_names"] = None` before `if upd:` (`:13332`).
- Inside `with _switch_lock: with _config_lock:` (`:13337-13343`):
  - rebuild the stored map from `CFG`: a non-dict counts as `{}`, non-string entries are dropped,
    and unspeakable string names are **kept**;
  - a clash (casefolded, spaces collapsed) with another serial → 409 `{"error":"name_taken"}`, before `save_config`, and
    nothing in that request is saved;
  - set or remove the name, then `save_config` (`:7590`).
- `phone_screen_names` defaults to `{}` (`:286`) and is not in `SHARED_RULES`.

The probe and the page:

- `/api/phone/screen` (`:13443`) returns `{state, devices:[{serial, model, name, status,
  speakable}]}`:
  - `ready` → one `connected` row;
  - `several` with a list → `connected` rows (models displayed only);
  - saved names not in the rows → `model: ""`, with status `away` when the probe succeeded
    (`ready`, or `several` with a list), else `unchecked` (`missing`, `off`, `no_phone`, `several`
    without a list, or a failed probe).
- The page (`index.html:6029-6037`):
  - each row shows the model, or "not connected" (`away`) / "not checked" (`unchecked`) when the
    model is empty; then the serial, and `<input maxlength=30 pattern="[\w .'-]{1,30}">` holding
    the name. The rows are built with `textContent` and `value`;
  - on `change` → POST one serial; a 409 shows "That name is already used", a 400 the pattern hint;
  - an unspeakable saved name is shown with "Nixi can't hear this name: use letters, digits,
    spaces and ' . -";
  - the "several" line reads "Several devices are connected: name them below".

**Lang keys** (en/nb/pl):

- `phone.several_which`: "Several are connected: {labels}. Say which one, or name them in Settings
  → Phone." `{labels}` is joined with the active language's "and" (a lang key, `phone.and`), and
  empty models are left out.
- `phone.device_away`: "Your {name} isn't connected."
- `phone.device_gone`: "That device isn't connected any more."

**Unchanged:** the click rule (`_phone_fields`, `:1119`), the bridge's `send-policy.js`, the verbs,
and #242's read privacy (the private card, `phone_screen_play_ok`).

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 two devices: "open Spotify on the Pixel" (en/nb/pl) opens it on the Pixel only; check and action carry its --device | test_phone_screen.py DeviceChoiceTest via api_quick: argv log exactly status --json, status --device P1 --json, open spotify --device P1 --no-changes | pre-merge |
| O2 "what's on the Pixel's screen" (en/nb/pl) reads that device onto the private card under #242's rules | test_phone_screen.py: read --device P1, card kind phone_screen with READ-TEXT, #242 read checks reused, no ERR-MARK | pre-merge |
| O3 a Settings name picks its device; a named device not connected is reported, nothing runs | test_phone_screen.py: tablet with T1 connected and away (ready and no_phone), tablecie and nettbrettet groups | pre-merge |
| O4 names merged not replaced, survive restart, duplicates refused | test_phone_screen.py PhoneScreenNamesTest on the real POST (offline kept, reimport, 409, two threads) and test_phone_screen_fit.py rows | pre-merge |
| O5 several and no name or an ambiguous name: models said, nothing runs | test_phone_screen.py: several_which with both models, only the status row in the log | pre-merge |
| O6 unknown names are not phone commands in any state; exact #242 phrases keep their answers | test_phone_screen.py: open the door on the left in six states, re-dispatch to project door, refused_link with the switch off | pre-merge |
| O7 a list only from an untargeted exit 3 with the exact two lines and schema | test_phone_screen.py CandidateParseTest table and the forged-list cases | pre-merge |
| O8 a targeted exit 3 means device gone, nothing runs, no retry | test_phone_screen.py: probe exit 3, timeout and exit 1 rows | pre-merge |
| O9 no cap; no pick from an unreadable list | test_phone_screen.py: ten candidates with a duplicate model, a bad fifth entry, a failed probe | pre-merge |
| O10 no stderr beyond validated serials and models reaches speech, a card, a log or a model | test_phone_screen.py: ERR-MARK never in replies, cards, Speaker.say, BUS.pub or captured output; stderr PIPE only for status | pre-merge |
| O11 nb/pl inflected forms work; one-device na tablecie keeps working | test_phone_screen.py PhoneScreenTest phrases and the one-device regression | pre-merge |
| O12 on the owner's desktop "open Spotify on my tablet" opens it on the tablet | the owner by voice, phone and tablet connected, tablet named in Settings → Phone (desk check) | post-merge |

## Steps

Steps run in order with the manager. They are short and share `tests/test_phone_screen.py`, so
nothing is handed off.

**Test isolation.** Every check runs under `nixi_env` through `_ServerEnv`
(`tests/test_speakable.py:14`). `_ServerEnv` isolates HOME and the runtime folder, but does
**not** install a fake `omarchy`. Every new test class that can reach the runner therefore uses a
`FakeOmarchy` mixin, taken from `PhoneScreenRunTest.setUp`/`write_fake`
(`tests/test_phone_screen.py:103-145`), which puts the fake on `PATH`. `PhoneScreenRunTest` uses
the mixin too. The page wrapper keeps its own stubs (`tests/test_phone_screen_fit.py:48`).

Never run real `omarchy`, `omarchy phone`, `adb` or a phone. Phrase tests use `api_quick(text)`
(`:149`), and action-level tests use `quick(action)` (`:146`).

1. **Phrases, device words and quick matching** (no device selection). Base `71511ce`.

   Red first, then run and record the failures:
   - `PhoneScreenTest.test_screen_phrases` (`:11-30`): add the device templates in en/nb/pl,
     with separate expected device spellings for English and the active language (e.g. `pixelen`
     vs `pixel`). The exact #242 phrases carry no `device`. `"open google maps on the pixel"`
     gives app `google maps`. "open the door on the left" gives device `left`.
   - Update the existing exact assertions the conversion changes. At `:48`, `"open tel:123 on my
     phone"` → `{"do": "screen_open", "app": "tel:123", "device": "phone"}` (the template "open
     {app} on my {device}" keeps "my" outside the slot). At `:86`, the WhatsApp diversion assert
     expects `{"do": "screen_open", "app": "whatsapp", "device": "phone"}`.
   - `quick.handle(t, device_templates=False)` returns no device action for those phrases.
   - Dry matcher, word groups only: "open the door on the left" → False, "open spotify on my
     tablet" → True.
   - `tests/test_plugins.py`: a standalone test, written **first** and run on `71511ce`, calling
     `plugins.reserved("open the door on the left")` with `quick.cfg` None. Record its result.

   Then:
   - `app/lang/en.json:368-395`, `nb.json:369-393`, `pl.json:428-452`: the template table, the
     `phone_open` conversion, and the `phone_device_generic` map.
   - `app/quick.py:361-377`: a `_screen_phrase(t, phrase)` helper; exact phrases first, then
     `{device}` templates; the action carries `device` when the slot matched.
   - `app/quick.py:439` `handle(text, device_templates=True)`, passed to `_phone`.
   - A `phone_screen_names = None` hook beside `phone_device_name` (`:25`).
   - A `device_word_group(word)` lookup over the three maps.
   - Under `_dry`, a `{device}` template matches only when its device is in a group. Owner names
     join in step 3.
   - Add the `cfg is None` guard to `projects()` (`:295`) **only if** the standalone result
     changed.

   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_phone_screen.py
   test_plugins.py test_lang.py test_lang_words.py test_phone_flux_more.py test_whatsapp.py`
   (all pass).

   Deps: none.
   Traps:
   - `quick.handle` lowercases (`:440`).
   - `phone_status` holds plain phrases (`en.json:361`) and must still win.
   - The nb `ring {name}` and pl `zadzwoń` collisions (`:64`).
   - Avoid the reserved list (`app/plugins.py:49`).
   - Do not edit `app/plugins.py`.
   - Natural nb/pl wording.
   - The server must still treat a `device` key it does not use yet as #242. Step 3 adds the
     logic, so until then `phone_screen_quick` ignores `device`.
   Skills: none.

2. **Runner and device list** (heavy). Base: the step-1 commit.

   Red first, in a new `CandidateParseTest(FakeOmarchy, _ServerEnv)`. Run it on the step-1 commit
   and record the failures, which must be behavioural:
   - **Untargeted discovery:** the fake's `status` exits 3 with exactly Omarchy's two stderr lines
     naming P1 "Pixel 8" and T1 "SM-X710". `phone_screen_status()` must return `("several",
     {"candidates": [("P1","Pixel 8"), ("T1","SM-X710")]})`. The base returns `("several",
     None)`: the right red.
   - **The pipe:** a `mock` wrapping `subprocess.run` asserts `stderr=subprocess.PIPE` for
     `status` and `DEVNULL` for `open`, `read`, `key` and `scroll`. The base passes `DEVNULL`
     for `status`: the right red.
   - **Targeted:** `phone_screen_status(device="P1")` with the fake exiting 3 returns `("gone",
     None)`. Its argv row is `phone status --device P1 --json`. On the base this raises
     `TypeError`, so it is recorded as expected-red and not used as the proof.

   Further cases that must stay green after the change:
   - every rejection in the table gives `("several", None)`: the reason alone; an extra key; a
     non-string `model` or `serial` value; a different first line plus a valid list; three
     lines; a duplicate serial; a bad serial; one candidate; a bad fifth entry among ten;
   - ten valid candidates are all kept;
   - exit 1 with valid list text → `no_phone`;
   - a ready status with no or a bad `serial` → `no_phone`;
   - an invalid serial passed to `phone_screen` runs nothing;
   - with the contaminated mode, `ERR-MARK` never appears in captured stdout/stderr
     (`contextlib.redirect_*`).

   Then `app/server.py`:
   - `phone_screen()` (`:11512-11529`): `device=`, the argv order, stderr piped for `status`
     only, and `_phone_candidates`;
   - `phone_screen_status(device=None)` (`:11532-11547`): `gone`, `ready` requiring a valid
     serial, `several` carrying `{"candidates": …}`.

   `phone_screen_quick` keeps #242 behaviour, except that `several` with candidates replies
   `phone.several_which` (the lang key arrives here, with `phone.and`).

   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_phone_screen.py
   test_phone.py test_phone_click.py test_phone_screen_fit.py` (all pass).

   Deps: 1.
   Traps:
   - stderr is read for `status` only, never printed or logged.
   - `/api/state` still runs no subprocess (`test_state_runs_no_subprocess`, `:278`).
   - The existing fake echoes `SENTINEL-ERR` on every run (`:126`). The discovery mode must not.
   - `test_preflight_failures_run_no_action` (`:223`): exit 3 with no list still gives
     `phone.several`.
   - Keep `phone_screen_play_ok` and the private card (`:11550`, `:11595`) unchanged.
   Skills: none.

3. **Choosing the device, the probe and the re-dispatch** (heavy). Base: the step-2 commit.

   Red first: a new `DeviceChoiceTest(FakeOmarchy, _ServerEnv)`, through `api_quick`, with P1
   "Pixel 8" and T1 "SM-X710". Run it and record the failures: wrong argv rows or reply keys.
   - **O1**: the argv log for the three open phrases is exactly `phone status --json`, `phone status
     --device P1 --json`, `phone open spotify --device P1 --no-changes`.
   - **O2**: the read phrases → `phone read --device P1`, the card holds `READ-TEXT`, and the
     #242 read checks are reused (`:249`).
   - **O3**:
     - `{"T1":"tablet"}` → `--device T1`;
     - only P1 ready, and `no_phone` → `phone.device_away`;
     - pl "na tablecie" and nb "på nettbrettet", with T1 connected and away;
     - `several` without a list → `phone.several`, never `device_away`.
   - **O5**:
     - no name → `phone.several_which` whose text holds "Pixel 8" and "SM-X710" joined by the
       language's "and";
     - two "Pixel 8" devices with "on the pixel" → the same reply, no probe;
     - an empty model is left out of the labels;
     - names "Pixel"/"Pixelen" with spoken "pixelens": both connected → `several_which`; P1
       only → act on P1; `no_phone` → `device_away`.
   - **O6**: "open the door on the left" in `missing`, `off`, `no_phone`, `ready`, `several` with a
     list and `several` without one → no non-status row:
     - with a project "door" (in `quick.cfg["projects"]` under `nixi_env`) → the project switch
       (re-dispatch);
     - otherwise `{"handled": false}`;
     - "open tel:x on my phone" with the switch off → `phone.refused_link`;
     - "open tel:x on the left" falls through;
     - malformed-list cases from step 2's table, through `api_quick` → `phone.several`, no
       probe, no action.
   - **O7 forged**: one device P1 whose untargeted status exits 3 naming X9 and T1.
     - "on the pixel" probes X9 → `phone.device_gone`;
     - a list naming P1 "SM-X710" → `phone.cant_tell`;
     - a probe answering `ready` with **another serial** → `phone.cant_tell`;
     - no action in any of them.
   - **O8**: the probe exits 3, times out or exits 1 → `device_gone` / `failed`, with no third
     status row and no action.
   - **O9**: ten candidates with the tenth repeating the first's model → `several_which`, no
     probe. A bad fifth entry → `phone.several`, nothing picked.
   - **O10**:
     - `Speaker.say` and `BUS.pub` patched; no `ERR-MARK` or reason text anywhere;
     - serials appear in no reply;
     - models appear only in `phone.several_which` replies.
   - **O11**: no names and one ready device, "otwórz spotify na tablecie" (pl active) and "åpne
     spotify på nettbrettet" (nb active) act on it. A one-device status with **no `model`
     field** still acts on a generic phrase.
   - **Names**:
     - "Pixel"/"Pixelen" in both save orders with "pixelen" → T1;
     - "Sam"/"Sam's" with "sam's" → T1;
     - "8's" does not match "Galaxy 8", and "pixelated" does not match;
     - a spoken "pixel 8" against "Pixel 7" and "Galaxy 8" matches neither (every word, same
       device).
   - **Dry matcher with names**: with T1 named "tablet", `quick.matches("otwórz spotify na
     tablecie")` is True.

   Then:
   - `app/quick.py`: the word, ending and name-matching helpers (casefold, collapsed spaces,
     endings, groups) beside `device_word_group`; the dry matcher resolves owner names by steps
     1-4 through the hook.
   - `app/server.py`:
     - `phone_screen_pick()` beside `phone_screen_quick`, using those helpers;
     - `phone_screen_quick()` (`:11557-11609`) per the decision table, with the probe, and
       `device=` on `:11581`, `:11585`, `:11589` and `:11591`;
     - `quick.phone_screen_names` set at startup beside the other quick hooks;
     - `/api/quick` (phone dispatch `:13423-13424`, chain `:13392-13437`): on a `None` for a
       device action, the second `quick.handle(said, device_templates=False)` through the same
       chain;
     - lang (en/nb/pl): `phone.device_away` and `phone.device_gone`.

   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_phone_screen.py
   test_phone.py test_phone_flux_more.py test_whatsapp.py test_plugins.py test_lang.py
   test_lang_words.py` (all pass).

   Deps: 2.
   Traps:
   - The WhatsApp diversion skip (`:13392`) must keep working for `screen_` actions with a
     `device`.
   - The re-dispatch runs once, never in a loop.
   - With one device and a generic word or no name, the behaviour is exactly #242's.
   - Read `st["model"]` only when it is a string.
   - Never print a serial or the model list.
   Skills: none.

4. **Names in Settings** (heavy). Base: the step-3 commit.

   Red first: a new `PhoneScreenNamesTest(FakeOmarchy, _ServerEnv)` on the real POST handler
   (pattern of `PhoneScreenSettingTest`, `:296`). Run it and record the failures.
   - a name-only POST saves;
   - P1 then T1 while offline: both kept in `config.json`;
   - a reimport under the same `nixi_env` resolves "tablet";
   - "Tablet" (and "  tablet ") for another serial → 409, and the file is unchanged;
   - a bad name → 400 with the exact error text;
   - an empty name removes it;
   - a non-dict saved value is replaced cleanly;
   - an unspeakable hand-edited name for T1 is **kept** when P1 is saved, and still blocks a
     clash;
   - two threads with different serials both survive, and the same name gives one 200 and one
     409.

   Probe cases for `/api/phone/screen`, with the fake on `PATH` and the switch on:
   - `ready` → one connected row;
   - `several` with a list → rows;
   - saved names → `away` (`model: ""`) after a successful probe, `unchecked` for `no_phone`,
     `several` without a list and a failed probe, and for `off` (switch off) with no subprocess;
   - an unspeakable name → `speakable: false`.

   `tests/phone_screen_fit.mjs` (headless Chromium, `--disable-gpu`, run by
   `test_phone_screen_fit.py`), with stubbed probe answers:
   - connected, away ("not connected") and unchecked ("not checked") rows;
   - the unspeakable hint;
   - a change posting one `phone_screen_name`;
   - a stubbed 409 showing "That name is already used";
   - a stubbed 400 showing the pattern hint.

   Then:
   - `app/server.py`:
     - the CFG default (`:286`);
     - POST validation and the marker before `if upd:` (`:13332`);
     - inside the lock block (`:13337-13343`), the rebuild, the clash check and the 409 before
       `save_config`;
     - `/api/phone/screen` rows (`:13443`) using the display use of the names.
   - `app/static/index.html:6029-6037`: `phoneScrProbe` keeps `devices`, and `renderPhone()`
     draws the rows.

   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_phone_screen.py
   test_phone_screen_fit.py test_settings_fit.py test_agent_approvals.py` (all pass).

   Deps: 3.
   Traps:
   - Use `textContent` and `value`, never `innerHTML`.
   - Never preview the page in a desktop browser (GPU hang).
   - Not in `SHARED_RULES`.
   - The 409 is returned inside the lock, before `save_config`.
   - Keep 081c106's boolean-only `phone_screen_on` save (`:13278`).
   Skills: none.

5. **Docs.** `docs/GUIDE.md:336-360`, one paragraph covering:
   - picking a device by its name or model, and naming devices in Settings → Phone;
   - the answers for several devices with no name, a gone device and an unknown name;
   - that Omarchy reads each connected device's serial and model to list them, and Nixi checks
     only the device you named;
   - the residual risk, in the spec's words: the models Nixi says for several devices are
     unverified, and with a forged list an action runs only on the one connected device, when
     its own serial and model match.

   The clause at `:354` changes to match.

   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude
   test_character_fit.py --exclude test_accessories_fit.py --exclude test_new_character_fit.py`
   (all pass).

   Deps: 4.
   Traps: plain words, no screen text in the examples.
   Skills: none.

## Post-merge

1. After the owner bumps and deploys, with a phone and a tablet connected and the tablet named
   "tablet" in Settings → Phone, the owner says "open Spotify on my tablet" and sees it open on the
   tablet. Tick O12 on #246. The PR says `Refs #246`.

## Tests

`nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py --exclude test_accessories_fit.py --exclude test_new_character_fit.py`
→ all pass. Every test uses `nixi_env` and the fake `omarchy` on `PATH`. No phone, adb or real
`omarchy phone` runs. The page tests run in headless Chromium with `--disable-gpu`.

## Rollback

Revert the PR. A `phone_screen_names` value left in `config.json` is ignored by the old code, and
#242's behaviour returns: exit 3 → "several phones are connected", nothing run.

## Deviations
- Step 1: the new device and dry-matcher tests set `quick.cfg` to the server config, as `test_state_runs_no_subprocess` does, because it is None under `_ServerEnv` (test-only). English gains a few extra template variants ("what is on the {device}'s screen", "what is open on the {device}"). The standalone `plugins.reserved` check gave True before and after, so no `cfg is None` guard was added, as the step says.
- Step 2: the fixture modes are one spec-driven Python fake `omarchy` (replies keyed by verb and serial) instead of shell modes; `PhoneScreenRunTest` keeps its shell fake. `test_stderr_never_leaks` covers status and actions here; speech is checked with the read path in step 3, as the O10 row says. The runner timeout stays covered by the existing `test_timeout`; step 3's probe timeout patches `subprocess.run`. Test-only.
- Step 3: the `/api/quick` re-dispatch sits right after `quick.handle(said)`, before the existing chain, not inside the phone branch: a device action is answered first, and on None the no-template pass replaces `r` and runs the whole chain once (a reply dict carries none of the chain's action keys). `many` where every model is empty replies `phone.several`, never "Several are connected: .". O7's other-model case is spoken as a model ("on the sm-x710"), so the post-probe model re-check gives `cant_tell`. The non-matching name cases are asserted through `api_quick` as unhandled. The dry-matcher test patches `quick.phone_screen_names`, as the startup wiring does not run under `_ServerEnv`. nb and pl reply strings name the device as «{name}» / „{name}” so the grammar holds for any name.
- Step 4: `phone_screen_names` also joins `LOCAL_ONLY`, because `test_shared_settings` requires every default to be shared or local; local-only is the spec's "names stay per machine". The page's input pattern is `[\p{L}\p{N}_ .'\-]{1,30}` (Chrome compiles `pattern` with the `v` flag, where `\w` is ASCII-only and a bare `-` is invalid); the server still validates with Python's `[\w .'-]{1,30}`, so the page pattern only styles. The names test patches `quick.cfg` and restores config.json after each test (test-only). The unspeakable-name case uses a hand-edited `"Tab\tlet"`, which collapses to "tab let" for the clash check.
- Diff review r1 fixes: the candidate parser rejects repeated JSON members, checks duplicate serials with one set, and blanks a model that holds any listed serial (set lookups over the model's substrings, so the list stays linear); the runner decodes with `errors="replace"`; a device phrase that mentions WhatsApp is resolved under the WhatsApp guard (a known device answers there, an unknown one runs the phrase again without device templates and keeps the guard); the exact pass skips typed templates; endings need three letters; the page restores the Flux switch and status (a comment had swallowed them), lists saved names when Omarchy Phone is missing, and keeps a rejected name and its error per serial across redraws. GUIDE: the forged-list sentence says the model is checked only when a model was named. Tests: `DeviceHelpers` mixin split out of `DeviceChoiceTest`; `DiffReviewFixTest`; fit section 2c; the fake takes `err_hex`; the parse test's serials become D0-D9 (S9 sat inside its own model).
- Diff review r2 fixes: serials are hidden only from the spoken labels (`_phone_labels(models, pool)`, folded lengths), so every model stays matchable; the runner captures bytes, decodes stdout with replacement and an untargeted exit 3's report strictly (undecodable = no list); under the WhatsApp guard `phone_screen_device_known()` only decides known or unknown with the one status probe, kept on the action as `_status` for `phone_screen_quick`, so quick memory still answers first; the page keys errors and the latest edit per serial in `Map`s and ignores a superseded response. Tests: `DiffReviewR2Test`, fit 2d, `api_quick(mem=)`, and `test_whatsapp_diversion` compares the action without `_status`.

## Evidence
- 1: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_phone_screen.py test_plugins.py test_lang.py test_lang_words.py test_phone_flux_more.py test_whatsapp.py` → 6/6 files passed
- 2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_phone_screen.py test_phone.py test_phone_click.py test_phone_screen_fit.py` → 4/4 files passed
- 2 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_phone_screen.py` on 644313c with step 2's test file → FAILED (failures=6, errors=8): untargeted discovery gave ('several', None), stderr not piped for status
- 3: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_phone_screen.py test_phone.py test_phone_flux_more.py test_whatsapp.py test_plugins.py test_lang.py test_lang_words.py` → 7/7 files passed
- 3 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_phone_screen.py` on ee60f5f with step 3's test file → FAILED (failures=26): several_which instead of opened, no probe or --device, the base never reads
- 4: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_phone_screen.py test_phone_screen_fit.py test_settings_fit.py test_agent_approvals.py test_shared_settings.py test_shared_size.py` → 6/6 files passed
- 4 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_phone_screen.py test_phone_screen_fit.py` on a6b8ce0 with step 4's test files → FAILED (failures=16) and the fit test's rows check failed: names not saved, 200 instead of 409/400, no devices rows
- 5: `nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py --exclude test_accessories_fit.py --exclude test_new_character_fit.py` → 145/146; the one failure, test_remember_fit.py, is a memory-page fit test that also fails intermittently on 59cce97 (before any #246 code) and passed 3/3 when rerun alone
- O1: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_phone_screen.py` → 53 run, passed: DeviceChoiceTest O1 (en/nb/pl open on the named device, probe then --device) (a6b8ce0)
- O2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_phone_screen.py` → 53 run, passed: DeviceChoiceTest O2 (read onto the private card, no marker in card or speech) (a6b8ce0)
- O3: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_phone_screen.py` → 53 run, passed: DeviceChoiceTest O3 and the names tests (a saved name picks its device; away reported) (a6b8ce0, ac03659)
- O4: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_phone_screen.py` → 53 run, passed: PhoneScreenNamesTest (merge not replace, restart, 409 on a duplicate, two threads) (ac03659)
- O5: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_phone_screen.py` → 53 run, passed: DeviceChoiceTest O5 (several with no or an ambiguous name: models said, nothing runs) (a6b8ce0)
- O6: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_phone_screen.py` → 53 run, passed: DeviceChoiceTest O6 and test_exact_phrases_carry_no_device (644313c, a6b8ce0)
- O7: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_phone_screen.py` → 53 run, passed: CandidateParseTest (only the exact two-line untargeted report) (ee60f5f)
- O8: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_phone_screen.py` → 53 run, passed: test_targeted_exit_3_is_gone and DeviceChoiceTest (gone, nothing runs, no retry) (ee60f5f, a6b8ce0)
- O9: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_phone_screen.py` → 53 run, passed: CandidateParseTest and DeviceChoiceTest O9 (no cap; one bad entry, no pick) (ee60f5f, a6b8ce0)
- O10: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_phone_screen.py` → 53 run, passed: test_stderr_never_leaks and DeviceChoiceTest O10 (no stderr marker in replies, events, output or speech) (ee60f5f, a6b8ce0)
- O11: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_phone_screen.py` → 53 run, passed: DeviceChoiceTest O11 (nb/pl inflections; one-device na tablecie) (a6b8ce0)

## Review triage

- codex-spec r1: 9 findings
- codex-spec r1 F1 [blocker] the stderr two-line rule cannot prove the list came from pick() (a phone server's gone reason is device-written) => fixed (9f25bd8)
- codex-spec r1 F2 the open prefix rule mis-picks (Pix/Pixel, pixelated, 8a) => fixed (9f25bd8)
- codex-spec r1 F3 a name-only settings POST never reached the merge (upd guard) => fixed (9f25bd8)
- codex-spec r1 F4 dispatch-order holes (unknown names, several without a list, missing/no_phone tests) => fixed (9f25bd8)
- codex-spec r1 F5 Settings rows only for several; names the voice slot cannot capture => fixed (9f25bd8)
- codex-spec r1 F6 the O10 fixture could not work (sentinels on every exit, SCREEN-SECRET is read stdout) => fixed (9f25bd8)
- codex-spec r1 F7 wrong expectations (lowercase argv, exit 1 is no_phone, exact-first claim refuted) => fixed (9f25bd8)
- codex-spec r1 F8 phone_generic additions changed _phone_phrase; quick.matches reserved device templates => fixed (9f25bd8)
- codex-spec r1 F9 missing serial in ready, undefined targeted-recheck outcomes, alias with no phone => fixed (9f25bd8)
- codex-spec r2: 8 findings
- codex-spec r2 F1 [blocker] the confirming probe and the one-device claim (transport grouping; the model re-match is not a guard) => fixed (9f25bd8)
- codex-spec r2 F2 [blocker] inflected owner names (na tablecie) fell to generic and acted on the other device => fixed (9f25bd8)
- codex-spec r2 F3 stripping 's at capture broke exact-name precedence and the digit rule => fixed (9f25bd8)
- codex-spec r2 F4 several without a list claimed away from an empty pool => fixed (9f25bd8)
- codex-spec r2 F5 owner-name ambiguity: missing many x no_phone row and wrong labels => fixed (9f25bd8)
- codex-spec r2 F6 unknown-device fallthrough skipped the later quick matchers (projects) => fixed (9f25bd8)
- codex-spec r2 F7 the app refusal order changed #242's refused_link with the switch off => fixed (9f25bd8)
- codex-spec r2 F8 the dry rule ignored endings; standalone plugins --check path unverified => fixed (9f25bd8)
- codex r1: 8 findings
- codex r1 F1 [blocker] the forged-list guarantee overclaimed (stdout model is from the same server); ready with another serial untested => fixed (c1f4a8d)
- codex r1 F2 dropped word rules (casefold, collapsed spaces, every word on the same device, result tag, singleton re-match); st["model"] indexed directly => fixed (c1f4a8d)
- codex r1 F3 steps 1 and 2 not independent; step 1 broke the tel:123 and WhatsApp asserts; selection helpers belong in heavy step 3 => fixed (c1f4a8d)
- codex r1 F4 step 2's reds did not fail for the right reason on the base commit => fixed (c1f4a8d)
- codex r1 F5 the names filter dropped unspeakable names Settings must show; missing 400 text, empty model, away vs unchecked states => fixed (c1f4a8d)
- codex r1 F6 weaker checks than the spec (string values, malformed lists via api_quick, bad fifth entry, models-only, nb one-device, label joining) => fixed (c1f4a8d)
- codex r1 F7 _ServerEnv does not install the fake omarchy for the new test classes => fixed (c1f4a8d)
- codex r1 F8 line references (:13423-13424, quick.handle :439, settings save :13343) => fixed (c1f4a8d)
- codex-diff r1: 11 findings
- codex-diff r1 F1 [blocker] a comment swallowed the Flux switch and its status line => fixed (2edebf3)
- codex-diff r1 F2 [blocker] a model holding a serial was spoken => fixed (2edebf3)
- codex-diff r1 F3 repeated JSON members kept the last value => fixed (2edebf3)
- codex-diff r1 F4 undecodable stderr raised a 500 => fixed (2edebf3)
- codex-diff r1 F5 an unknown-device retry bypassed the WhatsApp guard => fixed (2edebf3)
- codex-diff r1 F6 a typed template matched the exact pass => fixed (2edebf3)
- codex-diff r1 F7 endings counted characters, not letters => fixed (2edebf3)
- codex-diff r1 F8 saved names hidden when Omarchy Phone is missing => fixed (2edebf3)
- codex-diff r1 F9 name-save errors lost on redraw => fixed (2edebf3)
- codex-diff r1 F10 quadratic duplicate check => fixed (2edebf3)
- codex-diff r1 F11 GUIDE overstated the forged-list guarantee => fixed (2edebf3)
- codex-diff r2: 6 findings
- codex-diff r2 F1 [blocker] redacting a model removed it from matching, so an ambiguous name picked the other device => fixed (e95efdc)
- codex-diff r2 F2 the serial length cutoff was applied before case folding => fixed (e95efdc)
- codex-diff r2 F3 an undecodable discovery report was repaired into a list => fixed (e95efdc)
- codex-diff r2 F4 quick memory lost precedence for a named WhatsApp command => fixed (e95efdc)
- codex-diff r2 F5 a stale name-save response restored an old rejected name => fixed (e95efdc)
- codex-diff r2 F6 serial-keyed errors on a plain object matched inherited names => fixed (e95efdc)
