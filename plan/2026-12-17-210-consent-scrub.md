---
status: approved
issue: 210
spec: spec/2026-12-17-210-consent-scrub.md
coders:
  1: codex   # independent (no Deps, own test) and small tricky logic (pattern order) → Codex
  5: agy     # independent: the page and its page tests stub /api/consent, so they pass without steps 2-4
tiers:
  1: "heavy — secrets: a missed shape leaks a key into a pasted report; red run"
  2: "heavy — privacy: the record that decides whether pictures may leave; red run"
  3: "heavy — security and concurrency: only the page may say yes, once, for what the server computed; red run"
  4: "heavy — privacy: the gate before every path that sends a picture; red run"
  5: "heavy — security: the page handles the yes, its expiry and the one repeat of a held request; red run"
  6: "light — documentation"
reviewers:
  - "codex (plan) — agent-team plan reviewer: heavy steps"
  - "claude (diff) — a fresh Claude reviews the steps Codex and agy implement: 1, 5"
  - "codex (diff) — reviews the steps the manager (Claude) implements: 2, 3, 4, 6"
files:
  - plan/2026-12-17-210-consent-scrub.md
  - app/server.py
  - app/static/index.html
  - docs/GUIDE.md
  - README.md
  - tests/test_diagnostics_scrub.py   # new
  - tests/test_consent.py             # new
  - tests/test_consent_fit.py         # new
  - tests/test_camera.py              # set-up gains an accepted record
  - tests/test_capture_nixi.py        # set-up gains an accepted record
  - tests/test_mail.py                # only if its captures reach a gate: see step 4
  - tests/test_phone.py               # only if its captures reach a gate: see step 4
  - tests/test_stage_actions.py       # only if its captures reach a gate: see step 4
  - tests/test_whatsapp.py            # only if its captures reach a gate: see step 4
  - tests/test_sessions.py            # unchanged, must still pass
  - tests/test_eleven.py              # unchanged, must still pass
  - tests/test_eleven_speaker.py      # unchanged, must still pass
  - tests/test_voice_fit.py           # unchanged, must still pass
dependencies: []
---

# Plan: Say who receives your pictures, and scrub secrets from diagnostics

Two parts in `app/server.py` and the page. Everything is written fresh; freefall (MIT) gave the ideas only, so
no notice is needed. No new dependency.

`RUN` below means `nix develop .#ci -c python3 -B .github/ci/run_tests.py`.

**Decisions carried from the intent and the spec:**
- **The receiver is the bridge that will send** (spec revision R2-F1, approved in bf51ec0): the bridge reads
  the agent setting only when its process starts (`app/server.py:7577-7594`), so it remembers the agent its
  live process was started with. In Nixi mode `picture_receivers()` uses the live process's agent, and the
  configured agent only when no bridge is alive. The send check in `run_bridge` runs after `BRIDGE.start()`
  and uses the agent of the process it was handed.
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
- **Before every sender** (spec revision F1, owner 2026-12-17): the turn carries one flag, "holds captured
  material", set when `attach_prompt` added anything or a camera frame was taken. In the dispatch loop
  (`:12943`), before each call to `run_bridge` or `run_claude` and before each retry, a flagged turn with
  `covered()` false is refused: nothing is sent and Nixi says so. A turn without the flag is never checked.
  The check inside `run_bridge` stays.
- **The last check and the write are one step** (spec third revision R3-F1, awaiting the owner): for a
  flagged turn each sender makes one final check and writes the prompt while holding the consent lock.
  `run_claude` does it at its write (`:7457`), after the process was started (`:7449`); refused, it closes
  the input with nothing written, stops the process and says nothing was sent. `run_bridge` does it at its
  prompt send (`:7959`). "Take it back" either finishes first, and nothing is written, or waits for a write
  under way and then runs as usual. A prompt already written is not recalled.
- **The bridge write goes to the checked process** (R3-F1): the prompt is written to the process
  `run_bridge` was handed, and only while it is still the bridge's live process; `BRIDGE.send` today writes
  to whatever `self.proc` is (`:7620-7626`). If the bridge was replaced, nothing is written to either
  process and the existing "the nixi bridge restarted — ask me to look again" line is shown. This holds for
  every prompt send; only a flagged turn is checked for consent. Lock order: the consent lock, then the
  bridge's write lock (`:7621`), never the reverse.
- **Not gated:** the phone path (`:10303`) and ordinary text prompts. `capture()` and `capture_camera()` get
  no gate of their own. The one change to `capture()` (spec fourth revision, owner 2026-12-17): when it
  fails it removes the file its command may have written, before it raises (`:1602-1603`), as
  `capture_camera` already does (`:1755-1758`). A second change (spec fifth revision, owner 2026-12-17):
  the random part of the screenshot's file name grows from `token_hex(2)` to `token_hex(8)` (`:1555`), so
  two captures in the same second cannot share a file.
- **Asking.** An uncovered path takes no capture. It answers `{"consent": {"receivers", "new", "nonce"}}` and
  publishes the same on the event bus. One card; two requests for the same receivers show one card. Yes posts
  `/api/consent` with the nonce. The server accepts it only with the page token, never the tool token; the
  nonce works once, for 60 seconds; the server stores the receivers **it** computed and ignores any names in
  the body. The page then repeats the held request. No, or closing the card: the request is dropped and Nixi
  says nothing was sent.
- **Agent-started capture** without consent is refused and told to ask the user; the card still appears.
- **By voice:** a spoken "yes" never accepts. Nixi says he needs your OK on screen.
- **Webcam turn:** it waits for the card as it waits for an approval card; the frame is taken only after yes.
- **A changed receiver set** brings the card back once, naming what is new. After that yes, both are covered.
- **Settings,** "Who receives what": pictures and captured text with the current receivers and the date of the
  yes; spoken replies with ElevenLabs on or off; the phone and WhatsApp switches. The last three are listed
  only. "Take it back" posts `/api/consent` with `withdraw`, which deletes `consent.json` and empties the
  screenshot folder (`:1498`, `:1553`).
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
  **Order** (spec revisions F3, owner 2026-12-17, and R3-F3, awaiting the owner): first every explicit
  credential, always, whatever the value looks like: the signed query fields, the labelled values and
  every known shape above, `Bearer` included (a 64-character hex signature or `Bearer` token is scrubbed
  like any other). Then Nix store paths, 40 to 64 character hex ids (`PLAIN`, `:7662`) and `sha256-...=`
  hashes are set aside. Then only the 40-character rule runs. Then the kept values are put back.
  `redact_session` (`:7747`) follows the same order: the explicit shapes are tested on the line as it is,
  and only the 40-character rule with the ids removed.
- **What consent is:** a disclosure the owner answers, not a wall against a hostile agent. The docs say so.

**How the plan applies those decisions** (mechanics the spec left to the plan; none changes a decision):
- **One pending question.** The server holds at most one: its nonce, its receivers and its 60-second deadline.
  A second uncovered request for the **same** receivers gets the same nonce and deadline, so the card on
  screen stays valid. A request for a **different** receiver set replaces it; the old nonce is dead.
- **One lock.** Issuing a nonce, consuming it, writing the record and `withdraw` all run under one lock. A
  nonce is consumed before the record is written. `withdraw` also clears the pending question.
- **Taking it back wins over a capture in flight.** `withdraw` also raises a counter under that lock. A gated
  capture reads the counter at its gate. After `capture(kind)` or `capture_camera` returns, and before the
  result is given to anyone, the handler takes the lock and checks that the counter is unchanged and
  `covered()` still holds. If not, it deletes the file it just wrote and answers as an uncovered path does.
  So a capture that passed the gate before a withdrawal leaves no file and returns no path.
- **A capture that fails removes its own file.** `capture()` can raise after its command has already
  written the file (`:1602-1603`: the file exists and the command exits non-zero). It now deletes that file
  before it raises, so a capture that fails after a withdrawal leaves nothing behind and touches no other
  request's picture. The handler still makes its counter check when `capture(kind)` raises: after a
  withdrawal the requester gets the consent answer, not the capture error.
- **The bridge's live process changes only under its write lock.** Today `start()` publishes the new
  process (`:7595`) and `close()` clears it (`:7631`) outside `BRIDGE.lock`, so the process can be retired
  between "is it still the live one?" and the write. Publishing in `start()`, retiring in `close()`, the
  identity check and the write of a prompt all take `BRIDGE.lock` (`:7574`, a plain lock: never take it
  twice on one thread). So either the write is complete before the process is retired, or the process is
  retired first and nothing is written. `close()` keeps writing its own close line to the process it
  retired, under the same hold.
- **What a yes stores:** the receivers already accepted plus the receivers the server computed for that
  nonce. So after the second yes in O4 both agents are covered.
- **Who resumes what.** `/api/capture` and a prompt with attachments are held by the page: it repeats that
  request once after a yes. For `/api/ask` the consent answer is JSON with status 409, sent before any event
  stream starts; the page's ask caller (`app/static/index.html:5018-5021`) reads it before it treats the
  answer as an error or as a stream, keeps the ask with its attachments, and after a yes sends the same ask
  again and reads its normal stream. A webcam turn is held by the server: it waits on an event that yes, no,
  expiry, Stop and `withdraw` all set, and the server continues or ends that turn.
- **One card, and each waiting request is resolved by whoever holds it.** Requests of both kinds can wait
  on the same nonce. The page keeps its own list of held requests: one entry each time a request the page
  itself posted (`/api/capture`, or `/api/ask` with attachments) is answered with `consent`. A bus event
  only shows the card, or leaves it as it is when that nonce is already on screen; it never adds to the
  list and never removes from it. So the event carries no `held` field. After Yes the page posts the nonce
  and repeats each entry of its list once; the server continues every turn waiting on it. After No, a
  closed card or the 60 seconds the page drops its whole list, and the server ends every waiting turn.
  The order in which the answer and the event arrive changes nothing.
- **The page remembers a nonce it has answered.** The card can be shown by the bus event and answered
  before the page's own request has its HTTP answer, so the held list is still empty at that moment. The
  page therefore keeps each answered nonce with its outcome. It notes which of its own gated requests
  (`/api/capture`, `/api/ask` with attachments) were posted and still unanswered when the card was
  answered, and forgets the nonce only when every one of them has settled (answered, failed or aborted),
  and never sooner than two minutes after the answer. A slow answer cannot outlive it. A `consent` answer that
  arrives for a nonce already answered Yes is repeated once at once, with no card. One that arrives for a
  nonce already answered No, closed or lapsed is dropped: the action ends as declined and "Nothing was
  sent." is shown, with no card. An answer with any other nonce is a new question and shows its card.
- **No goes back to the action that asked for the capture.** The page's `shoot()`
  (`app/static/index.html:4755-4766`) holds its `/api/capture` request while the card is open and returns
  the attachment after a yes and the one repeat, `false` after No, a closed card or the 60 seconds, and
  `null` for any other failure, as today. Every caller that goes on to send stops on `false`, sends nothing
  and leaves "Nothing was sent." on screen: the screen phrase (`:4986`), the live-view picture (`:4987`), the
  clipboard phrase (`:4989`) and a quick action with an attachment (`:5156`). The other callers already do
  nothing more without an attachment (`:4767-4768`, `:5214`, `:6271-6273`, `:6337`), and `false` keeps them
  so. `null` behaves as today.
- **Pausing a sender in a test,** with no hook in production code: direct mode is paused in a fake
  `subprocess.Popen`, which `run_claude` calls after its entry and before its write (`:7449`); the bridge
  is paused in a patched `location()`, which `run_bridge` calls between its entry check and its send
  (`:7938`). The "inside the write" pause is a fake process whose `stdin.write` waits on a barrier.
- **Writing the record.** A new temp file in the data folder, opened with mode 0600 and exclusive create (as
  `sends.log` is opened, `:1160`), then `os.replace`. The write at `:644` shows the replace only, not the mode.
- **The route.** The POST dispatcher already refuses a tool token on every path outside `TOOL_PATHS`
  (`:98`, `:11809-11812`). `/api/consent` is not added to that set, and a test pins it.
- **O4 is tested through a bridged camera turn,** because `/api/capture` always refuses in Nixi mode before
  any gate (`:12458`).

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 before the first screenshot, camera frame or clipboard picture leaves, a card names each receiving company; nothing is captured until yes | `RUN test_consent.py test_consent_fit.py`: each gated path answers `consent`, calls neither `capture` nor `capture_camera`, and the card shows the names | pre-merge |
| O2 no, or no answer, means nothing is sent and Nixi says so | `RUN test_consent.py test_consent_fit.py`: a refused or lapsed nonce stores nothing, a waiting webcam turn ends with zero sends, and the page says nothing was sent; after No or the lapse on a capture the page started ("look at my screen", a clipboard phrase, live view, a quick action with an attachment) `/api/ask` is posted zero times | pre-merge |
| O3 after yes the same receivers are not asked again, across restarts | `RUN test_consent.py`: a second capture runs with no card, and so does one on a second server on the same data folder | pre-merge |
| O4 when the receiver set grows, the card returns once and names what is new | `RUN test_consent.py`, bridged camera turns: accept for `claude`; switch to `codex`: `new` is `["OpenAI"]`; accept; then turns for `codex` and again for `claude` both run with no card | pre-merge |
| O5 Settings shows who receives what and lets you take the yes back | `RUN test_consent_fit.py`: the block shows the receivers, the date, and the ElevenLabs, phone and WhatsApp lines, and "Take it back" posts `withdraw`. `RUN test_consent.py`: `withdraw` through the handler removes a seeded record, empties a seeded screenshot folder, and the next capture asks | pre-merge |
| O6 "Copy diagnostics" holds no API keys, auth header values, signed URL queries, URL passwords or JWTs | `RUN test_diagnostics_scrub.py`: one sample per shape through `diagnostics()` with a fixture log, replaced in place with the line, the host, the parameter name and the status code kept | pre-merge |
| O7 git commit ids and Nix store paths stay readable | `RUN test_diagnostics_scrub.py`: store paths, 40 and 64 character ids and `sha256-` hashes come through unchanged | pre-merge |
| O8 the ElevenLabs switch and notice keep working | `RUN test_eleven.py test_eleven_speaker.py test_voice_fit.py` unchanged (the last one checks the notice text and the switch in the browser), and `test_consent.py` asserts `eleven_on` still needs `confirm: "cloud"` | pre-merge |

## Steps

A **red run** below always means: the new test file, run against the parent commit's `app/` (keep the test,
stash or revert the production change). The expected failure is named. A missing test file is not a red
run, and a missing function counts only where the step names that exact error.

1. `app/server.py:7658-7662` (`SECRET_LINE`, `PLAIN`), `:11383-11396` (`redact`);
   `tests/test_diagnostics_scrub.py` (new): `SECRET_SHAPES`, `scrub_secrets`, `SECRET_LINE` rebuilt from the
   list, and the call in `redact`.
   → verify by `RUN test_diagnostics_scrub.py test_sessions.py`: every shape above, each written into a fixture
   log and read back through `diagnostics()`; the kept values; a line with two secrets; the host, the query
   parameter name and an HTTP status code on the same line survive; one synthetic 64-character hex string
   that appears as the value of `X-Amz-Signature=` is replaced, and the same string alone as a commit id comes
   through unchanged; the same string alone after `Bearer` is replaced through `diagnostics()`, and through
   `redact_session` that `Bearer` line is dropped while the commit-id line is kept; `SECRET_LINE` matches
   every sample;
   `test_sessions.py` passes unchanged. Red: through `diagnostics()` on the parent, the `password=` sample and
   the JWT sample fail "the value is not in the output", and the `Bearer` hex line is kept by
   `redact_session`.
   Deps: none
   Traps: follow the order written above exactly: every explicit credential, set-aside, the 40-character
   rule alone, put back. No explicit shape may run after the set-aside. `redact_session` (`:7746-7748`) is
   in this step's lines too. Write test samples as pieces joined at run time, so no key-shaped
   string sits in the repository and the host's push protection stays quiet. Import `server` only under
   `nixi_env`, never the real HOME (#176). Steps 2-4 edit other regions of `app/server.py` at the same time:
   keep the diff inside the named lines. Never stage, commit or push.
   Skills: none

2. `app/server.py` near `SHOTS` (`:1498`) and `nixi_conf` (`:144`); `tests/test_consent.py` (new, first part):
   `picture_receivers()`, the `consent.json` read and write as "Writing the record" says, `covered()`, and
   `withdraw()`, which deletes the record and empties the screenshot folder.
   → verify by `RUN test_consent.py`: each receiver case; missing, malformed and unreadable records are "not
   accepted"; an unwritable folder makes the write fail loudly; the file mode is 0600 and no temp file is left;
   `withdraw` removes a seeded record and a seeded screenshot. Red: exactly
   `AttributeError: module 'server' has no attribute 'picture_receivers'`; these are new functions with no
   behaviour on the parent, and the first behavioural red is step 3's.
   Deps: none
   Traps: tests use `nixi_env`; never the real data folder. Do not cache the receivers: an environment variable
   or the agent setting can change between calls.
   Skills: none

3. `app/server.py`, the POST dispatcher (`:11809-11812`) and the handlers near `/api/capture` (`:12453`);
   `tests/test_consent.py`: `POST /api/consent` with `nonce` (yes), `deny`, or `withdraw`; `GET /api/consent`
   for Settings (receivers, accepted, when). The pending question, the lock and what a yes stores are as "One
   pending question", "One lock" and "What a yes stores" say.
   → verify by `RUN test_consent.py`:
   - a yes with the page token and a live nonce stores the issued receivers plus those already accepted;
   - regression: the tool token is refused, and `/api/consent` is not in `TOOL_PATHS`;
   - a reused, expired or unknown nonce is refused; names in the body are ignored; a failed write answers an
     error and stores nothing;
   - two requests at the same time for the same receivers get one nonce; a request for other receivers
     replaces it and the old nonce is refused;
   - a yes and a `withdraw` for the **same issued nonce**, in both lock orders, each forced with a barrier
     inside the lock and not left to thread timing. Yes first: the record is written, then `withdraw` deletes
     it. Withdraw first: the yes is refused. In both orders the end state is the same: no record, and the
     nonce is refused when used again;
   - `withdraw` needs the page token and kills a pending nonce.
   Red: the first case fails on the parent "the record holds the issued receivers" (there is no such route).
   Deps: 2
   Traps: compare tokens with `secrets.compare_digest`, as the dispatcher does. Use the monotonic clock for the
   60 seconds. The server answers requests on several threads (`ThreadingHTTPServer`, `:13117`): never read
   and write the pending question outside the lock.
   Skills: none

4. `app/server.py:12456-12470`, `:12720-12725`, `:12906-12950`, `:7570-7600` (`BRIDGE`), `:7896-7960`,
   `:1600-1603` (`capture()`'s failure), `:1555` (`capture()`'s file name),
   `:7449-7460` (`run_claude`'s write), `:7619-7626` (`BRIDGE.send`);
`tests/test_consent.py`,
   `tests/test_camera.py`, `tests/test_capture_nixi.py`: the four gates, the check before every sender, the
   event on the bus, the refusal text
   for an agent-started capture, and the webcam turn waiting on the server as "Who resumes what" says.
   → verify by `RUN test_consent.py test_camera.py test_capture_nixi.py test_mail.py test_phone.py
   test_stage_actions.py test_whatsapp.py`:
   - every gated path asks first and captures nothing; the existing refusals still come first;
   - a yes taken back between capture and send stops the send in `run_bridge`, also on its retry (`:12943`):
     the fake bridge receives no picture;
   - before every sender, with a fake in place of `run_claude` and of `run_bridge`: the yes is taken back
     after the prompt was built and before the send, in direct mode and in Nixi mode, and again between a
     first send that answers `retry_fresh` and the retry; each time the fake receives nothing more and the
     turn ends with the "nothing was sent" line; a text-only turn with no record is still sent;
   - withdrawal against the real write, as "Pausing a sender in a test" says, for `run_claude` and for
     `run_bridge`, each with a fake process: paused before the final check, `withdraw` answered, let go: the
     fake input received nothing, the turn ends with the "nothing was sent" line, and the direct-mode process
     was stopped; paused inside the write, `withdraw` posted: it has not answered while the write is held,
     and after release the record is gone and the input holds the prompt exactly once;
   - the checked process: the bridge is replaced by a second fake process between `run_bridge`'s entry check
     and its send: neither process receives the prompt, and the "bridge restarted" line is shown;
   - retiring against the write, both orders forced with a barrier and not left to thread timing. Write
     first: the fake process's `stdin.write` of the prompt is held, `BRIDGE.close()` is called on another
     thread and has not returned while the write is held; after release the input holds the whole prompt
     and then the close line. Retire first: `close()` is held inside `BRIDGE.lock` just after it cleared the
     live process, the prompt send is started and waits; after release the input holds the close line and
     no prompt, and the send reports that nothing was written. The same pair for `start()` publishing a
     second fake process: the prompt goes whole to the first process or to neither, never to the second;
   - the bridge that will send: a fake bridge started for `codex` is still alive, the setting is changed to
     `claude`, the record covers Anthropic only: a camera turn shows the card naming OpenAI and the fake
     bridge receives no picture; after that yes it is sent; with no live bridge the card names the configured
     agent;
   - a capture in flight: `capture` is paused by a barrier before it writes, `withdraw` is answered, the
     capture is let go: the screenshot folder is empty and the requester gets the consent answer, not a path;
     the same for `capture_camera`;
   - each capture has its own file: with the clock held at one second, two `capture()` calls give two
     different paths, and the random part of each name is 16 hex characters;
   - `capture()` cleans up when it fails: the fake screenshot command writes its file and then exits
     non-zero: `capture()` raises and the file is gone;
   - a capture that fails after a withdrawal, with a newer picture that must survive: the fake screenshot
     command waits on a barrier, `withdraw` is answered and the folder is empty; a new yes is given and a
     second `/api/capture` runs to its end and returns a path; then the old command writes its file and
     exits non-zero: the old requester gets the consent answer, not a path; nothing from the old capture
     is left in the folder; and the new path is still there and readable;
   - two kinds of request on one nonce, in both arrival orders (the webcam turn first, then `/api/capture`;
     and the reverse): both get the same nonce. After yes the webcam turn makes exactly one `capture_camera`
     call and one send, and one repeated `/api/capture` returns a path. After `deny` the turn ends with zero
     captures and zero sends, and a repeated `/api/capture` asks again with a new nonce;
   - `/api/ask` with attachments and no record answers 409 with the consent JSON and starts no stream;
   - a waiting webcam turn: after yes exactly one `capture_camera` call and one send; after no, after 60
     seconds and after Stop the turn ends with zero captures and zero sends; the page-side repeat does not
     start a second turn;
   - O4 as the Done-when row says, through bridged camera turns;
   - the phone path works with no record; text prompts are untouched.
   Red: on the parent the "capture is not called" case fails, because `capture` runs at once, and the
   direct-mode case fails "the sender was not called", because `run_claude` is called. The bridge case fails
   "the fake bridge received no picture". The "paused before the final check" case fails for each sender
   "the fake input received nothing", because the prompt is written after the withdrawal. The "retire
   first" case fails "no prompt after the close line", and the "`capture()` cleans up when it fails" case
   fails "the file is gone", because the parent leaves it in the folder. The "own file" case fails "16 hex
   characters", because the parent's names carry 4.
   Deps: 3
   Traps: read `covered()` again at the send in `run_bridge` and in the dispatch loop, not only at capture
   time. The final check and the write sit under the consent lock together; take the bridge's write lock
   inside it, never the other way round, and hold the consent lock for nothing but the check and that one
   write. A fake sender that stops at the function's entry does not test this: use the fake process.
   Set the flag where the material enters the prompt, not by searching the prompt text. Inventory the
   six test files that reach capture paths (`test_camera.py`,
   `test_capture_nixi.py`, `test_mail.py`, `test_phone.py`, `test_stage_actions.py`, `test_whatsapp.py`): where
   a test reaches a gate, give its `nixi_env` an accepted record in set-up; do not weaken the gate, and list
   each file you changed under Deviations if it is not the first two. Reuse the turn's existing approval wait
   if there is one; otherwise the event described above.
   Skills: none

5. `app/static/index.html`: the capture call (`:4755-4766`) and its callers that send (`:4986-4989`, `:5156`),
   the approval voice path (`voiceAnswer`, `:4861`), the Settings rows near the ElevenLabs block
   (`:1192-1194`); `tests/test_consent_fit.py` (new).
   - `shoot()` and its callers as "No goes back to the action that asked for the capture" says.
   - A card for the `consent` answer and bus event: one line per receiver, what is new, Yes and No. Yes posts
     the nonce and then repeats each request in the page's own held list once, as "One card, and each
     waiting request is resolved by whoever holds it" says. No, closing the card, or 60 seconds drops the
     list and shows "Nothing was sent."
   - Answered nonces are kept until the requests outstanding at that moment have settled, and at least two
     minutes, as "The page remembers a nonce it has answered" says.
   - A second `consent` event or answer with the same nonce changes nothing on screen. An answer to the
     page's own request still adds that request to the held list; a bus event never does.
   - The ask caller (`:5018-5021`): a 409 answer with `consent` is neither an error nor a stream. The ask and
     its attachments are kept; after a yes the same ask is posted again once and its stream is read as usual.
   - By voice: the consent card never goes through `voiceAnswer`. A spoken "yes" while it is open posts
     nothing; Nixi says he needs your OK on screen, and the card stays.
   - Settings, "Who receives what", from `GET /api/consent` and the existing settings: pictures and captured
     text with the receivers and the date of the yes; spoken replies with ElevenLabs on or off; the phone and
     WhatsApp switches as on or off. The last three are text only. "Take it back" posts `withdraw`.
   → verify by `RUN test_consent_fit.py test_browser.py`: the card names the receivers and fits at the small and
   large sizes; Yes posts the nonce and repeats the request exactly once; a card shown by a bus event
   alone repeats nothing; a bus event and the page's own `/api/capture` answer for the same nonce, in both
   arrival orders, show one card, and Yes then posts the nonce once and `/api/capture` exactly once more,
   while No posts `/api/capture` zero more times; the answer held back until **after** the decision: the
   bus event shows the card, Yes is clicked, and only then the stubbed `/api/capture` answers `consent`
   with that nonce: `/api/capture` is posted exactly once more and no second card appears; the same with
   No: zero more posts, no card, and the line is shown; the same pair for `/api/ask` with attachments;
   and the same pair with the answer
   held back for more than two minutes on the page's clock: still one replay after Yes, none after No, and
   no second card; once that answer has settled and two minutes have passed, the nonce is forgotten; No and
   the 60-second lapse post no nonce and show the
   line; a spoken "yes" posts nothing and the
   card is still open; end to end for an ask: the stubbed `/api/ask` answers 409 with the consent JSON, the bus
   event for the same nonce arrives **before** that answer, one card is shown, Yes posts the nonce and the
   same prompt and attachments are posted again exactly once and the streamed reply appears; with No and with
   the 60-second lapse `/api/ask` is posted once only; capture first, with `/api/capture` stubbed to answer
   `consent`: a typed "look at my screen", a clipboard phrase, a prompt with live view on, and a quick action
   with an attachment each post `/api/ask` **zero** times after No and after the 60-second lapse, and show
   the line; after Yes each posts `/api/capture` once more and `/api/ask` exactly once, with the attachment;
   the Settings block shows the date and each of the four
   lines, and "Take it back" posts
   `withdraw`. Red: on the parent page the case "Yes posts the nonce and repeats the held request once" fails,
   because the `consent` answer shows no card. And the quick-action case fails "`/api/ask` was not posted",
   because the page sends the prompt after a capture that gave nothing (`:5156-5157`).
   Deps: none
   Traps: page tests run headless Chromium with `--disable-gpu` only, through `start_browser`
   (`test_browser.py` enforces it); never open a real browser window. Stub `/api/consent`, `/api/capture`
   and `/api/ask` with the shapes in this plan; do not edit `app/server.py`. Receiver names are text, never
   HTML. The card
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
2. Set the agent to `codex` and repeat with a camera turn: the card returns once and names OpenAI.
3. "Take it back" in Settings, then repeat step 1. Run "Copy diagnostics" and read it for anything key-shaped.
4. razer through p620. p510 only with the owner's OK. Refresh folder plugins after the deploy.

## Tests

- `RUN test_diagnostics_scrub.py test_consent.py test_consent_fit.py test_sessions.py test_eleven.py
  test_eleven_speaker.py test_voice_fit.py test_capture_nixi.py test_camera.py test_mail.py test_phone.py
  test_stage_actions.py
  test_whatsapp.py test_browser.py` → all pass.
- CI's main job → passes.

## Rollback

Revert the merge commit. `consent.json` is then ignored and can stay or be deleted by hand. The scrub has no
stored state.

## Deviations
- Step 2: `picture_receivers` reads the live bridge's agent from a `nixi_agent` attribute on its process, which step 4 sets in `Bridge.start()`; until then a live bridge falls back to the configured agent.
- Step 2: `picture_receivers` and `covered` take an optional process, for step 4's `run_bridge`.
- Step 2: the read and write are named `consent_record()` and `consent_store(names)`; `at` is whole epoch seconds, `accepted` is sorted and unique, and the union with names already accepted is left to step 3 under its lock.
- Step 2: a provider variable counts as set when it is non-empty.
- Step 2: `withdraw()` deletes files and symlinks in the screenshot folder and leaves subfolders; its lock, counter and pending question come in step 3.
- Step 3: the plan's first red case (the record holds the issued receivers) cannot fail behaviourally before step 3, because only the new `consent_ask()` issues a nonce; the behavioural red is carried by the withdraw, GET and status-code cases.
- Step 3: `POST /api/consent` takes `{"withdraw": true}`, `{"deny": true}` (drops the open question) or `{"deny": "<nonce>"}` (only if that nonce is open), or `{"nonce": "<nonce>"}`, in that order of precedence. Answers: `{"ok": true}`; 403 for a dead, used, lapsed or unknown nonce; 500 for a failed write or delete; 400 for a body that is not an object. `GET /api/consent` gives `receivers`, `accepted` and `when` (epoch seconds or null).
- Step 3: a lapsed nonce is used up when tried. `withdraw()`'s delete part is `consent_forget()`, so the withdraw-first test can hold it inside the lock. The tool token is refused by the dispatcher's existing check only.
- Step 3: `consent_ask()` returns the question without publishing it; the bus event is step 4.
- Step 5: a No posts `{"deny": <nonce>}` rather than `{"deny": true}`, so a late No for an old card cannot drop a newer question (step 3's server accepts both).
- Step 4: `/api/capture` and `/api/ask` answer 409 with `{"consent": {"nonce", "receivers", "new"}}`, `new` the list of receivers added since the last yes; the bus event carries the same object.
- Step 4: the checked process travels inside the message (`ForProc`), and the turn's flag is `ST.holds`, so the existing one-argument `send` and `run_claude` fakes in other test files keep working.
- Step 4: the retire-first red fails on "the process is retired inside the write lock", because on the parent a retired bridge already could not receive a prompt.
- Step 4: a capture overtaken by a take-back asks again even when a newer yes covers it (`consent_ask(force=True)`); an agent-started capture gets 403 and never sees the nonce.
- Step 4: the webcam wait is woken by yes, no, take-back and a replaced question; Stop and the 60 seconds are polled four times a second.
- Step 4: the attachment gate in `/api/ask` runs before the "still working" refusal, for any non-empty attachment list.
- Step 4: the "bridge restarted" line also appears for a text prompt whose bridge was replaced before the send; after a refusal `run_claude` stops the process with SIGTERM to its group.
- Step 4: `tests/test_mail.py` stores an accepted record because its capture test reaches the gate; `test_capture_nixi.py` needed no change.
- Step 6: the guide says screenshots and clipboard captures are asked about in a build without nixi's bridge, since in Nixi mode they are off and the webcam is the only gated path; it also names the per-command approval card as what stops an agent at Mechanic.
- Steps 1 and 5, after the Claude diff review: a label or Authorization header closed by a quote (JSON, a printed dict) is scrubbed; the page's Yes POST gives up after 10 seconds and counts as No; a Yes that returns after a newer question replaced its card leaves the new card open.
- Step 4, after the Codex diff review (owner away; owner said to approve and run what is needed): "Take it back" never waits on a write. No sender holds the consent lock across a write: `run_claude` checks, releases, then writes; `run_bridge` attaches its check to the message (`ForProc.ok`), and `Bridge.send` runs it inside the bridge's write lock just before the write. A write that has started counts as sent before the take-back; a check that runs after the take-back is refused. The lock order is the bridge's write lock, then the consent lock briefly; nothing takes them the other way.
- Step 4, after the review: the turn carries the withdrawal counter read when its material was gathered (`ST.holds`), and every send and retry check refuses when it moved, even if a newer yes covers the receivers again.
- Step 4, after the review: every sender refusal says "Nothing was sent" and asks again (`consent_refuse`), so the card names the receiver that would have got the picture.
- Step 2, after the review: a record without a numeric `at` is no record.
- Step 1, after Codex's PR review: an Authorization value that is itself quoted (a JSON or Python string) is scrubbed through to its closing quote, escaped quotes and spaces included.
- Step 5, after Codex's PR review: a turn stopped while its consent card is open is not replayed after a Yes; the page says Nothing was sent.
- Step 5, after Codex's PR review: a successful Take it back also drops the attachments waiting in the page, so clipboard text captured before it cannot leave after a later yes.

## Evidence
- 2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_consent.py` → 1/1 files passed (22 tests)
- 2 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_consent.py` against 7d593bb's server.py → 0/1 files passed, FAILED (errors=22): module 'server' has no attribute 'picture_receivers'
- 3: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_consent.py` → 1/1 files passed (50 tests)
- 3 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_consent.py` against 6e86d49's server.py → 0/1 files passed, FAILED (failures=9, errors=19): withdraw removes the record; GET /api/consent 404 != 200
- 1: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_diagnostics_scrub.py test_sessions.py test_inbox.py test_consent.py` → 4/4 files passed
- 1 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_diagnostics_scrub.py` against 6e86d49's server.py → 0/1 files passed, FAILED (failures=46)
- 5: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_consent_fit.py test_browser.py test_voice_fit.py` → 3/3 files passed
- 5 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_consent_fit.py` against 6a846b1's page → 0/1 files passed, 33 cases fail: bus event alone shows card; Settings shows 'Who receives what'
- 4: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_consent.py test_diagnostics_scrub.py test_camera.py test_capture_nixi.py test_mail.py test_phone.py test_stage_actions.py test_whatsapp.py test_consent_fit.py test_browser.py` → 10/10 files passed
- 4 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_consent.py` against 1426b85's server.py → FAILED (failures=33, errors=13), including: Regex didn't match nixi-\d{8}-\d{6}-[0-9a-f]{16}\.png in nixi-20261217-101500-1035.png
- 6: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_consent.py test_docs_names.py` → 2/2 files passed; docs/GUIDE.md and README.md read
- 1: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_diagnostics_scrub.py test_sessions.py test_consent.py test_consent_fit.py test_browser.py` → 5/5 files passed (after the review fixes)
- 1 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_diagnostics_scrub.py` without the quoted-label fix → AssertionError: 'Fkx9Qmademademade' unexpectedly found in '{"api_key": "Fkx9Qmademademade"}...'
- 4: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_consent.py test_camera.py test_capture_nixi.py test_mail.py test_phone.py test_stage_actions.py test_whatsapp.py test_consent_fit.py test_browser.py test_diagnostics_scrub.py` → 10/10 files passed (after the Codex review fixes)
- 4 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_consent.py` with the new tests against b33b13b → FAILED (failures=15), including: withdraw answered while the write is stalled
- 4: `nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py --exclude test_accessories_fit.py --exclude test_new_character_fit.py` at c8356df → 131/131 files passed
- O1: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_consent.py test_consent_fit.py` → 2/2 files passed (in the 10-file run after c8356df)
- O2: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_consent.py test_consent_fit.py` → 2/2 files passed
- O3: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_consent.py` → ok, run=105
- O4: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_consent.py` → ok, run=105
- O5: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_consent_fit.py` → ok
- O6: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_diagnostics_scrub.py test_sessions.py` → 2/2 files passed
- O7: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_diagnostics_scrub.py` → ok, run=4
- O8: `nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py --exclude test_accessories_fit.py --exclude test_new_character_fit.py` at c8356df → 131/131 files passed, test_eleven.py, test_eleven_speaker.py and test_voice_fit.py among them
- 1: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_diagnostics_scrub.py test_sessions.py test_consent.py` → 3/3 files passed (after the PR review fix)
- 1 red: the same scrub test without the fix → AssertionError: 'Fkx9Qrespresprespresp' unexpectedly found in '{"Authorization": <secret> Doe\\", realm=...'
- 5: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_consent_fit.py test_browser.py test_consent.py test_voice_fit.py` → 4/4 files passed (after the PR review fix)
- 5 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_consent_fit.py` without the fix → FAIL e2e /api/ask 409: Stop, then Yes, does not replay the stopped turn {"asks":2}
- 5: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_consent_fit.py test_browser.py test_consent.py` → 3/3 files passed (after the second PR review fix)
- 5 red: `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_consent_fit.py` without the fix → FAIL 'Take it back' drops attachments waiting to be sent 1

## Review triage

- codex-plan r1: 8 findings
- codex-plan r1 F1 [blocker] withdrawal can miss a send: direct mode calls `run_claude` without passing
  `run_bridge`, and the prompt already holds the captured paths and clipboard text => fixed (owner decision
  2026-12-17, spec revision F1: "Before every sender" in the decisions; step 4 adds the dispatch-loop check
  and tests direct mode, Nixi mode and the retry)
- codex-plan r1 F2 [blocker] concurrent consent requests had conflicting rules => fixed ("One pending
  question", "One lock", "Who resumes what"; simultaneous requests, yes against withdraw, and the waiting
  webcam turn with yes, no, expiry and Stop are tested in steps 3 and 4)
- codex-plan r1 F3 [blocker] a signed query value can be a 64-character hex string, which the set-aside rule
  would keep => fixed (owner decision 2026-12-17, spec revision F3: named credential fields are scrubbed
  first; the "Order" paragraph and a same-string-twice case in step 1)
- codex-plan r1 F4 [blocker] the O4 check stopped at `new` and used `/api/capture`, which refuses in Nixi mode
  => fixed (O4 runs through bridged camera turns, accepts the second receiver and checks both agents after;
  "What a yes stores")
- codex-plan r1 F5 [blocker] the page test could not see the record deleted, and the Settings block lacked
  captured text, ElevenLabs, phone and WhatsApp => fixed (a server test for `withdraw` in steps 2 and 4 and the
  O5 row; step 5 lists and asserts the date and each line)
- codex-plan r1 F6 [blocker] step 3's red case already passes, because the dispatcher refuses tool tokens off
  `TOOL_PATHS` => fixed (the red is now a page-token yes that must store the issued receivers; the tool-token
  refusal stays as a regression check)
- codex-plan r1 F7 [blocker] Claude was the only diff reviewer while also implementing steps 2 to 4 and 6, and
  step 5 was standard => fixed (a Codex diff review for the manager's steps; step 5 is heavy with a red run)
- codex-plan r1 F8 `files:` missed `tests/test_camera.py`; the `:644` write shows no 0600 mode; the token
  check is at `:11811` => fixed (six test files inventoried and listed; "Writing the record"; step 3 cites the
  dispatcher)
- codex-plan r1 note: the spoken-yes feedback had no step or check => fixed (step 5: the consent card bypasses
  `voiceAnswer`, Nixi points to the screen, and a test keeps the card open)
- codex r2: 5 findings
- codex r2 F1 [blocker] the card could name a receiver other than the one in the running bridge, because the
  bridge process outlives a change of the agent setting => fixed (spec/2026-12-17-210-consent-scrub.md, second
  revision R2-F1, awaiting the owner; plan/2026-12-17-210-consent-scrub.md: "The receiver is the bridge that
  will send" and the live-bridge case in step 4)
- codex r2 F2 [blocker] withdrawal was not ordered against a capture already past its gate, which could still
  write into the screenshot folder and return its path => fixed (plan/2026-12-17-210-consent-scrub.md: "Taking
  it back wins over a capture in flight" and the barrier case in step 4)
- codex r2 F3 [blocker] the yes-against-withdraw test allowed a surviving record => fixed
  (plan/2026-12-17-210-consent-scrub.md, step 3: both lock orders forced, each ending with no record and a
  dead nonce)
- codex r2 F4 [blocker] replaying an ask with attachments had no end-to-end page check, and the consent
  answer is JSON where the page expects a stream => fixed (plan/2026-12-17-210-consent-scrub.md: 409 JSON
  before any stream in "Who resumes what"; the ask caller and its end-to-end case in step 5; the server case
  in step 4)
- codex r2 F5 the O8 row did not check the visible ElevenLabs notice => fixed
  (plan/2026-12-17-210-consent-scrub.md: `test_voice_fit.py` in the O8 row, Tests and `files:`)
- codex r3: 3 findings
- codex r3 F1 [blocker] a withdrawal can finish after the consent check and before the write: direct mode
  starts its process first, and `BRIDGE.send` writes to `self.proc`, not to the process that was checked =>
  fixed (spec/2026-12-17-210-consent-scrub.md, third revision R3-F1, awaiting the owner;
  plan/2026-12-17-210-consent-scrub.md: "The last check and the write are one step", "The bridge write goes
  to the checked process", and the fake-process cases in step 4)
- codex r3 F2 [blocker] declining a capture can still send the prompt: the screen, clipboard and quick-action
  callers carry on after `shoot()` => fixed (plan/2026-12-17-210-consent-scrub.md: "No goes back to the
  action that asked for the capture", step 5 and its zero-`/api/ask` cases, the O2 row)
- codex r3 F3 [blocker] a standalone `Bearer` token of 64 hex characters is set aside as an id before the
  `Bearer` rule runs => fixed (spec/2026-12-17-210-consent-scrub.md, third revision R3-F3, awaiting the
  owner; plan/2026-12-17-210-consent-scrub.md: the "Order" paragraph and the `Bearer` cases in step 1)
- codex r4: 3 findings
- codex r4 F1 [blocker] the bridge's live process is published (`:7595`) and cleared (`:7631`) outside the
  write lock, so it can be retired between the identity check and the write => fixed
  (plan/2026-12-17-210-consent-scrub.md: "The bridge's live process changes only under its write lock" and
  the two forced orders in step 4)
- codex r4 F2 [blocker] a capture command can write its file and then fail (`:1602`), which leaves a
  screenshot after a withdrawal => fixed (plan/2026-12-17-210-consent-scrub.md: "A capture that fails
  counts too" and the failed-capture case in step 4)
- codex r4 F3 [blocker] one nonce shared by a server-held webcam turn and a page-held capture gave the page
  conflicting replay instructions => fixed (plan/2026-12-17-210-consent-scrub.md: "One card, and each
  waiting request is resolved by whoever holds it", the `held` field removed; both arrival orders tested in
  steps 4 and 5)
- codex r5: 2 findings
- codex r5 F1 [blocker] a Yes or No given on a card the bus event showed, before the request's own HTTP
  answer arrives, lost the request: the held list was still empty and the late answer carried a used nonce
  => fixed (plan/2026-12-17-210-consent-scrub.md: "The page remembers a nonce it has answered" and the
  held-back-answer cases in step 5)
- codex r5 F2 [blocker] cleaning up after an old failed capture emptied the whole folder and could delete
  another request's newer picture => fixed (spec/2026-12-17-210-consent-scrub.md, fourth revision,
  owner decision 2026-12-17: `capture()` removes its own file when it fails;
  plan/2026-12-17-210-consent-scrub.md: "A capture that fails removes its own file", and step 4's red test
  and barrier test with a newer picture that must survive)
- codex r6: 2 findings
- codex r6 F1 two captures started in the same second could pick the same 16-bit file suffix
  (`app/server.py:1555`), so a failing old capture could delete a newer picture => fixed (step 4: the suffix
  is `token_hex(8)`, spec fifth revision, owner decision 2026-12-17; a same-second test pins two different
  names and 16 hex characters)
- codex r6 F2 the page forgot an answered nonce after two minutes even while the request it belonged to
  was still unanswered => fixed (plan/2026-12-17-210-consent-scrub.md: the nonce is kept until the requests
  outstanding at the answer have settled, and at least two minutes; a held-back case past two minutes in
  step 5)
- claude-diff r1: 6 findings
- claude-diff r1 F1 [blocker] a credential label or Authorization header closed by a quote (JSON, a Python dict) is not scrubbed => fixed (tests/test_diagnostics_scrub.py)
- claude-diff r1 F2 [blocker] a Yes POST that returns after a newer question replaced the card closes the new card => fixed (app/static/index.html)
- claude-diff r1 F3 [blocker] a stalled Yes POST leaves the card open with every button disabled => fixed (app/static/index.html)
- claude-diff r1 F4 the 40-character rule includes / and scrubs long dotless paths in the report => rejected: the approved spec's rule; a path lost from a pasted report costs readability, a key leaked costs the key
- claude-diff r1 F5 the shared SECRET_LINE now drops "Bearer of bad news" from summaries => rejected: errs toward hiding, and the spec asks for one list of shapes
- claude-diff r1 F6 a raw @ or / inside a URL password leaks the rest => rejected: both are invalid unencoded in a URL's userinfo
- codex-diff r1: 5 findings
- codex-diff r1 F1 [blocker] "Take it back" can wait forever on an agent that stopped reading its stdin => fixed (tests/test_consent.py)
- codex-diff r1 F2 [blocker] a record with names but no valid date authorizes a picture => fixed (tests/test_consent.py)
- codex-diff r1 F3 [blocker] a fresh yes after a take-back revives material gathered before it => fixed (tests/test_consent.py)
- codex-diff r1 F4 a receiver change ends the turn without showing the card => fixed (tests/test_consent.py)
- codex-diff r1 F5 a failed capture unlinks files by a random 64-bit name it did not reserve => rejected: the approved spec's suffix decision; a collision needs 2^64 luck and only hits Nixi's own folder
