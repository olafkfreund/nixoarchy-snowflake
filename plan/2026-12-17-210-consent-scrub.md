---
status: draft
issue: 210
spec: spec/2026-12-17-210-consent-scrub.md
coders:
  1: codex   # independent (no Deps, own test) and small tricky logic (pattern order) → Codex
  5: agy     # independent: the page and its page tests stub /api/consent, so they pass without steps 2-4
tiers:
  1: "heavy — secrets: a missed shape leaks a key into a pasted report; red run"
  2: "heavy — privacy: the record that decides whether pictures may leave; red run"
  3: "heavy — security: only the page may say yes, once, for what the server computed; red run"
  4: "heavy — privacy: the gate before every path that sends a picture; red run"
  5: "standard — one card and one Settings block on the page, with page tests; the server decides"
  6: "light — documentation"
reviewers:
  - "codex (plan) — agent-team plan reviewer: heavy steps"
  - "claude (diff) — agent-team diff reviewer: Codex and agy both implement, so a fresh Claude reviews"
files:
  - plan/2026-12-17-210-consent-scrub.md
  - app/server.py
  - app/static/index.html
  - docs/GUIDE.md
  - README.md
  - tests/test_diagnostics_scrub.py   # new
  - tests/test_consent.py             # new
  - tests/test_consent_fit.py         # new
  - tests/test_sessions.py            # unchanged, must still pass
  - tests/test_eleven.py              # unchanged, must still pass
  - tests/test_eleven_speaker.py      # unchanged, must still pass
dependencies: []
---

# Plan: Say who receives your pictures, and scrub secrets from diagnostics

Two parts in `app/server.py` and the page. Everything is written fresh; freefall (MIT) gave the ideas only, so
no notice is needed. No new dependency.

`RUN` below means `nix develop .#ci -c python3 -B .github/ci/run_tests.py`.

**Decisions carried from the intent and the spec:**
- **Receivers,** computed fresh on every call by `picture_receivers()`:
  - direct mode (`app/server.py:7437`) → Anthropic;
  - Nixi mode with agent `claude` or unset (`:144`, `:7815`) → Anthropic; `codex` → OpenAI; `opencode` → "the
    provider set in OpenCode"; any other → "the agent '<name>' and its provider";
  - with `ANTHROPIC_BASE_URL`, `CLAUDE_CODE_USE_BEDROCK` or `CLAUDE_CODE_USE_VERTEX` set → "the Claude provider
    set in your environment" in place of Anthropic. A card is always shown, also for a local provider.
- **Record:** `consent.json` in the data folder, mode 0600, written atomically:
  `{"accepted": [names], "at": <time>}`. It is not in `CFG`, and neither the settings API nor the Nix module can
  set it. Missing, unreadable or malformed means not accepted. If it cannot be written, the yes does not count.
  `covered()` is true when every current receiver is in `accepted`.
- **Order at every gate:** the existing refusals first, then consent, then the capture.
- **Gates:** `/api/capture` after the mail, phone and forbidden refusals (`:12456-12466`) and before
  `capture(kind)` (`:12469`), which also covers an agent-started capture (`:12470`); the webcam before
  `capture_camera` (`:12922`) and after the picture checks (`:12916-12918`); before `attach_prompt` (`:12725`)
  when the list is not empty; in `run_bridge` beside the picture check (`:7906`), before the send (`:7959`).
- **Not gated:** the phone path (`:10303`) and ordinary text prompts. `capture()` and `capture_camera()` stay
  as they are.
- **Asking.** An uncovered path takes no capture. It answers `{"consent": {"receivers", "new", "nonce"}}` and
  publishes the same on the event bus. One card at a time. Yes posts `/api/consent` with the nonce. The server
  accepts it only with the page token, never the tool token; the nonce works once, for 60 seconds; the server
  stores the receivers **it** computed and ignores any names in the body. The page then repeats the held
  request. No, or no answer: the request is dropped and Nixi says nothing was sent.
- **Agent-started capture** without consent is refused and told to ask the user; the card still appears. A
  spoken yes never accepts. A webcam turn waits for the card like an approval card.
- **A changed receiver set** brings the card back once, naming what is new.
- **Settings,** "Who receives what": the receivers of pictures, what was accepted and when, and "Take it
  back". That posts `/api/consent` with `withdraw`, deletes `consent.json`, and empties the screenshot folder
  (`:1498`, `:1553`).
- **ElevenLabs** is unchanged (`:224`, `:11522-11525`, `app/static/index.html:1192-1194`).
- **Scrub.** One list, `SECRET_SHAPES`, of (pattern, replacement), beside `SECRET_LINE` (`:7658-7662`).
  `SECRET_LINE` is rebuilt from it, and `redact_session` keeps dropping whole lines (`:7746-7748`).
  `scrub_secrets(text)` replaces in place and is called first in `redact` (`:11383-11396`), where diagnostics
  ends (`:11486`). Everything becomes `<secret>`:
  - the shapes already known (key headers, AWS, GitHub, `sk-`, Slack, Google, `Bearer`);
  - the value after `Authorization:` with any scheme, and after `x-api-key`, `api-key`, `password`, `passwd`,
    `token`, `secret` followed by `=` or `:`. The label stays;
  - `user:password@` in a URL. The host stays;
  - signed query values: `sig`, `signature`, `token`, `key`, `access_token`, and the `X-Amz-` and `X-Goog-`
    signature and credential fields;
  - JWTs (`eyJ`, three parts);
  - last, any run of 40 or more key characters.
  Set aside first and put back after: Nix store paths, 40 to 64 character hex ids (`PLAIN`, `:7662`), and
  `sha256-...=` hashes.
- **What consent is:** a disclosure the owner answers, not a wall against a hostile agent. The docs say so.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 before the first screenshot, camera frame or clipboard picture leaves, a card names each receiving company; nothing is captured until yes | `RUN test_consent.py test_consent_fit.py`: each gated path answers `consent`, calls neither `capture` nor `capture_camera`, and the card shows the names | pre-merge |
| O2 no, or no answer, means nothing is sent and Nixi says so | `RUN test_consent.py test_consent_fit.py`: a refused or lapsed nonce stores nothing; the page says nothing was sent | pre-merge |
| O3 after yes the same receivers are not asked again, across restarts | `RUN test_consent.py`: a second server on the same data folder does not ask | pre-merge |
| O4 when the receiver set grows, the card returns once and names what is new | `RUN test_consent.py`: switching the agent to `codex` gives `new: ["OpenAI"]` | pre-merge |
| O5 Settings shows who receives what and lets you take the yes back | `RUN test_consent_fit.py`: the block lists receivers; "Take it back" removes the record and the next capture asks | pre-merge |
| O6 "Copy diagnostics" holds no API keys, auth header values, signed URL queries, URL passwords or JWTs | `RUN test_diagnostics_scrub.py`: one sample per shape, replaced in place with the line kept | pre-merge |
| O7 git commit ids and Nix store paths stay readable | `RUN test_diagnostics_scrub.py`: store paths, 40 and 64 character ids and `sha256-` hashes come through unchanged | pre-merge |
| O8 the ElevenLabs switch and notice keep working | `RUN test_eleven.py test_eleven_speaker.py` unchanged, and `test_consent.py` asserts `eleven_on` still needs `confirm: "cloud"` | pre-merge |

## Steps

1. `app/server.py:7658-7662` (`SECRET_LINE`, `PLAIN`), `:11383-11396` (`redact`);
   `tests/test_diagnostics_scrub.py` (new): `SECRET_SHAPES`, `scrub_secrets`, `SECRET_LINE` rebuilt from the
   list, and the call in `redact`.
   → verify by `RUN test_diagnostics_scrub.py test_sessions.py`: every shape above; the kept values; a line with
   two secrets; `SECRET_LINE` matches every sample; `test_sessions.py` passes unchanged. Red: the same new test
   on the parent commit (a `password=` value and a JWT come through).
   Deps: none
   Traps: order matters: set the kept values aside first, run the 40-character rule last. Write test samples as
   pieces joined at run time, so no key-shaped string sits in the repository and the host's push protection
   stays quiet. Import `server` only under `nixi_env`, never the real HOME (#176). Steps 2-4 edit other regions
   of `app/server.py` at the same time: keep the diff inside the named lines. Never stage, commit or push.
   Skills: none

2. `app/server.py` near `SHOTS` (`:1498`) and `nixi_conf` (`:144`); `tests/test_consent.py` (new, first part):
   `picture_receivers()`, the `consent.json` read and atomic 0600 write (as `:644` does), `covered()`, and
   `withdraw()`, which deletes the record and empties the screenshot folder.
   → verify by `RUN test_consent.py`: each receiver case; missing, malformed and unreadable records are "not
   accepted"; an unwritable folder makes the write fail loudly; the file mode is 0600. Red: the test before the
   functions exist.
   Deps: none
   Traps: tests use `nixi_env`; never the real data folder. Do not cache the receivers: an environment variable
   or the agent setting can change between calls.
   Skills: none

3. `app/server.py`, the request handler near `/api/capture` (`:12453`) and the token checks (`:11689-11765`);
   `tests/test_consent.py`: `POST /api/consent` with `nonce` (yes), `deny`, or `withdraw`; `GET /api/consent`
   for Settings (receivers, accepted, when). One pending nonce, single use, 60 seconds, bound to the receivers
   computed when it was issued.
   → verify by `RUN test_consent.py`: the tool token is refused; a reused, expired or unknown nonce is refused;
   names in the body are ignored; a failed write answers an error and stores nothing; `withdraw` needs the page
   token. Red: the tool-token case before the check exists.
   Deps: 2
   Traps: compare tokens with `secrets.compare_digest`, as the handler does. Use the monotonic clock for the
   60 seconds. A new nonce replaces the old one, so an old card cannot accept a newer question.
   Skills: none

4. `app/server.py:12456-12470`, `:12720-12725`, `:12906-12943`, `:7896-7960`; `tests/test_consent.py`: the four
   gates, the event on the bus, the refusal text for an agent-started capture, and the webcam turn waiting on
   the card.
   → verify by `RUN test_consent.py test_capture_nixi.py test_camera.py`: every gated path asks first and
   captures nothing; the existing refusals still come first; a yes taken back between capture and send stops
   the send in `run_bridge`; the phone path works with no record; text prompts are untouched. Red: the
   "capture is not called" case before the gate.
   Deps: 3
   Traps: read `covered()` again at the send in `run_bridge`, not only at capture time. Existing tests that
   capture need an accepted record in their `nixi_env`: add it to their set-up, do not weaken the gate. If the
   companion has no approval wait that the webcam turn can reuse, stop and report instead of inventing one.
   Skills: none

5. `app/static/index.html`: the capture call (`:4759`), the Settings rows near the ElevenLabs block
   (`:1192-1194`); `tests/test_consent_fit.py` (new).
   - A card for the `consent` answer and bus event: one line per receiver, what is new, Yes and No. Yes posts
     the nonce and then repeats the held request once. No, or 60 seconds, drops it and shows "Nothing was
     sent."
   - Settings, "Who receives what": from `GET /api/consent`; "Take it back" posts `withdraw`.
   → verify by `RUN test_consent_fit.py test_browser.py`: the card names the receivers and fits at the small and
   large sizes; Yes repeats the request once; No sends nothing; the Settings block lists the receivers and
   "Take it back" posts `withdraw`.
   Deps: none
   Traps: page tests run headless Chromium with `--disable-gpu` only, through `start_browser`
   (`test_browser.py` enforces it); never open a real browser window. Stub `/api/consent` and `/api/capture`
   with the shapes in this plan; do not edit `app/server.py`. Receiver names are text, never HTML. The card
   must be reachable by keyboard. Never stage, commit or push.
   Skills: none

6. `docs/GUIDE.md`, `README.md` (privacy section): who receives pictures, how to take the yes back, what
   diagnostics scrubs, and that consent is a disclosure, not a wall against a hostile agent.
   → verify by reading the rendered sections; `RUN test_consent.py` still passes.
   Deps: 4, 5
   Traps: plain words; name the phone path as not asked.
   Skills: none

## Post-merge

1. Deploy to p620. Take a screenshot turn: the card appears once and names the receiver. Restart Nixi: it does
   not ask again.
2. Set the agent to `codex` and repeat: the card returns once and names OpenAI.
3. "Take it back" in Settings, then repeat step 1. Run "Copy diagnostics" and read it for anything key-shaped.
4. razer through p620. p510 only with the owner's OK. Refresh folder plugins after the deploy.

## Tests

- `RUN test_diagnostics_scrub.py test_consent.py test_consent_fit.py test_sessions.py test_eleven.py
  test_eleven_speaker.py test_capture_nixi.py test_camera.py test_browser.py` → all pass.
- CI's main job → passes.

## Rollback

Revert the merge commit. `consent.json` is then ignored and can stay or be deleted by hand. The scrub has no
stored state.

## Deviations

## Evidence

## Review triage
