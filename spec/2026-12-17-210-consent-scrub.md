---
status: approved
issue: 210
intent: intent/2026-12-17-210-consent-scrub.md
---

# Spec: Consent names who receives your data; diagnostics scrub secrets

## Design

Two independent parts. Nothing is copied from freefall: the consent idea and the list of shapes are written
fresh (decision 9), so no notice is needed.

### Part A. Consent

**1. Who receives a picture.** One function, `picture_receivers()`, computed fresh on every call, never cached:

| Situation | Receiver named on the card |
|---|---|
| Direct mode: the companion runs Claude Code (`app/server.py:7437`) | Anthropic |
| Nixi mode, agent `claude` or unset (`:144`, `:7815`) | Anthropic |
| Nixi mode, agent `codex` | OpenAI |
| Nixi mode, agent `opencode` | "the provider set in OpenCode" (decision 2) |
| Any other agent name | "the agent '<name>' and its provider" |

- *Spec decision, for the owner:* when the companion's own environment points Claude Code somewhere else
  (`ANTHROPIC_BASE_URL`, `CLAUDE_CODE_USE_BEDROCK` or `CLAUDE_CODE_USE_VERTEX` is set), the card says "the Claude
  provider set in your environment" instead of Anthropic. We name only what we know.
- We can never prove that nothing leaves, so there is always a card (decision 2).
- **The receiver is the bridge that will send, not only the setting (revision R2-F1).** The bridge reads the
  agent setting once, when its process starts (`BRIDGE.env`, `:7577-7587`), and a live process is reused
  without reading it again (`:7592-7594`). So after the agent setting changes, the old process can still be the
  sender. The bridge therefore remembers the agent its live process was started with. In Nixi mode
  `picture_receivers()` names the agent of the **live** bridge process when there is one, and the configured
  agent only when none is alive, which is the agent the next process will be started with. The send check in
  `run_bridge` runs after `BRIDGE.start()` and uses the agent of the process it was handed: if that receiver
  is not covered, nothing is sent and the card for the real receiver is shown.

**2. The record.** `consent.json` in the data folder, mode 0600, written atomically:
`{"accepted": [names], "at": <time>}`.
- It is not a setting. It is not in `CFG`, the settings API cannot write it, and the Nix module cannot set it
  (decision 6).
- Missing, unreadable or malformed means "not accepted". If the file cannot be written, the yes does not count
  and nothing is sent.
- `covered()` is true when the file exists and every current receiver is in `accepted`.

**3. Where the gate sits.** Before every path that hands a picture or captured text to an agent. The order at
each point: the existing refusals first, then consent, then the capture.

| Path | Gate placed |
|---|---|
| Screen, window, region and clipboard: `/api/capture` | after the mail, phone and "forbidden" refusals (`:12456-12466`), before `capture(kind)` (`:12469`). This also covers a capture the agent starts (`:12470`). |
| Webcam, inside a turn | before `capture_camera` (`:12922`), after the "can't see pictures" checks (`:12916-12918`) |
| Attachments on a turn | before `attach_prompt` (`:12725`), when the list is not empty |
| Inline pictures to the bridge | in `run_bridge`, beside the existing picture check (`:7906`), before the send (`:7959`) |

| Every send of a turn that holds captured material | in the turn's dispatch loop (`:12943`), before each call to a sender, `run_bridge` or `run_claude`, and again before each retry |

- The last three are a second check at the moment of sending. They catch a yes taken back between the capture
  and the send, and any future caller that forgets the first check.
- The dispatch-loop check (revision F1) exists because direct mode sends through `run_claude`, which never
  passes `run_bridge`, and because the prompt already holds the screenshot paths and the clipboard text by
  then. The turn carries one flag, "holds captured material", set when `attach_prompt` added anything or a
  camera frame was taken. With the flag set and `covered()` false, the turn is refused, nothing is sent, and
  Nixi says so. A turn without the flag is never checked.
- Not gated: the phone path (`:10303`), which sends to your own phone through Flux and has its own switch
  (decision 10); ordinary typed and spoken prompts (decision 1).
- `capture()` and `capture_camera()` get no gate of their own, so the phone path keeps working. One change
  to `capture()` is allowed (fourth revision): when it fails, it removes the file its command may already
  have written, before it raises (`:1602-1603`), the way `capture_camera` already does (`:1755-1758`).
  A second change is allowed (fifth revision): the random part of the screenshot's file name grows from
  `token_hex(2)` to `token_hex(8)` (`:1555`), so two captures in the same second cannot share a file and
  one cannot delete the other's picture. Nothing else in the two functions changes.
- **The last check and the write are one step (revision R3-F1).** The checks above run when a sender is
  called, but each sender does more work before it writes: direct mode starts the Claude process first
  (`:7449`) and writes the prompt to it afterwards (`:7457`); the bridge builds its note and then writes
  (`:7959`). A yes taken back in that gap would not be seen. So for a turn that holds captured material,
  each sender makes one final check and writes the prompt **while holding the consent lock**, the same lock
  a yes and "Take it back" use. This gives one order, with no gap:
  - "Take it back" finishes first: the final check fails, nothing is written, and Nixi says nothing was
    sent. In direct mode the Claude process that was already started gets an empty input and is stopped;
    its command line holds settings and the system prompt, never the turn's prompt (`build_cmd`, `:7320`).
  - The write finishes first: the prompt has left and cannot be called back. "Take it back" then runs as
    usual: it deletes the record and empties the screenshot folder, so pictures the agent has not opened
    yet are gone.
  - "Take it back" waits for a write that is under way, and for nothing else.
- **The bridge write goes to the process that was checked (revision R3-F1).** `BRIDGE.send` writes to
  whatever process the bridge holds at that moment (`:7620-7626`), which can be a newer one than the one
  `run_bridge` checked. The prompt is therefore written to the checked process only, and only while it is
  still the bridge's live process. If the bridge was replaced in between, nothing is written to either
  process and Nixi says "the nixi bridge restarted — ask me to look again", as it does today (`:7906`).
  The receiver checked is the agent that process was started with (R2-F1). This binding holds for every
  prompt the bridge sends; only a turn that holds captured material is checked for consent.
- Lock order: the consent lock first, then the bridge's own write lock (`:7621`); never the other way round.

**4. Asking.**
- A gated path that is not covered takes no capture. It answers with `{"consent": {"receivers": [...],
  "new": [...], "nonce": ...}}` and publishes the same on the event bus.
- The page shows one card: who receives the picture, what is new since the last yes, and two buttons. Two
  requests for the same receivers show one card.
- Yes posts `/api/consent` with the nonce. The server accepts it only with the page's token, never the agent's
  tool token (the same split `/api/capture` already makes, `:12464-12467`), and only for a nonce it issued in
  the last 60 seconds, once. It then stores exactly the receivers it computed itself, not names from the page.
- After a yes the page repeats the request that was held. A no, or closing the card, drops it. Nixi says that
  nothing was sent (O2).
- A capture the agent started gets a refusal that tells it to ask the user. The card still appears.
- By voice (decision 5): a spoken "yes" never accepts. Nixi says he needs your OK on screen.
- In a turn with the webcam, the turn waits for the card as it waits for an approval card today; the frame is
  taken only after the yes.

**5. Settings (O5).** A block "Who receives what": pictures and captured text with the current receivers and
the date of the yes; spoken replies with ElevenLabs on or off; the phone and WhatsApp switches. The last three
are listed only (decisions 4 and 10). A button "Take it back" posts `/api/consent` with `withdraw`, which
deletes `consent.json` and empties the screenshot folder (`:1498`, `:1553`; decision 7).

**6. ElevenLabs** keeps its own switch, notice and tick, unchanged (`:224`, `:11522-11525`,
`app/static/index.html:1192-1193`).

### Part B. Scrubbing diagnostics

- **One list of shapes.** `SECRET_SHAPES`, a list of pattern and replacement pairs beside `SECRET_LINE`
  (`:7658-7662`). `SECRET_LINE` is rebuilt from the same list, so session reading and diagnostics cannot drift.
  `redact_session` keeps dropping whole lines (`:7746-7748`).
- **`scrub_secrets(text)`** replaces in place. `redact` calls it first, before it blanks the home folder, the
  user name and email addresses (`:11383-11396`). Diagnostics already ends in `redact` (`:11486`); nothing else
  changes (decision 8).
- **Shapes replaced**, each with `<secret>`:
  - what `SECRET_LINE` knows today: key file headers, AWS, GitHub, `sk-`, Slack, Google, `Bearer`;
  - new: the value after `Authorization:` for any scheme, and after `x-api-key`, `api-key`, `password`,
    `passwd`, `token`, `secret` followed by `=` or `:` (the label stays);
  - new: `user:password@` inside a URL (the host stays);
  - new: signed URL query values (`sig`, `signature`, `token`, `key`, `access_token`, and the `X-Amz-` and
    `X-Goog-` signature and credential fields; the parameter name stays);
  - new: JWTs (three dot-joined base64 parts starting `eyJ`);
  - last: any run of 40 or more key characters.
- **Every explicit credential comes first (revisions F3 and R3-F3).** A value is an explicit credential
  when something beside it says so: a named field, or a known shape. All of these are replaced first,
  whatever the value looks like:
  - the signed query fields above (`sig=`, `signature=`, `token=`, `key=`, `access_token=`,
    `X-Amz-Signature`, `X-Amz-Credential`, `X-Goog-Signature`, `X-Goog-Credential`);
  - the labelled values (`Authorization:`, `x-api-key`, `api-key`, `password`, `passwd`, `token`, `secret`);
  - every known shape in the list: key file headers, AWS, GitHub, `sk-`, Slack, Google, the token after
    `Bearer` wherever it stands, `user:password@` in a URL, and JWTs.

  A signature or a `Bearer` token that is a 64-character hex string is scrubbed like any other.
- **Kept readable (O7).** Only the last rule, "any run of 40 or more key characters", can mistake an id for
  a key. So only that rule runs with the ids set aside: after every explicit credential is scrubbed, Nix
  store paths, 40 to 64 character hex ids (`PLAIN`, `:7662`) and `sha256-...=` hashes are set aside, the
  last rule runs, and they are put back. A plain commit id stays readable; the same characters after
  `Bearer` or as the value of `sig=` do not.
- **Session reading follows the same order (revision R3-F3).** `redact_session` removes the ids from a line
  before it tests the whole of `SECRET_LINE` (`:7747`), so today a line with `Bearer` and a pure hex token is
  kept. It now tests the explicit shapes on the line as it is, and only the last rule with the ids removed.
- Status codes, error names and hosts are untouched.

## Alternatives rejected

- **A gate inside `capture()`.** It would also block the phone path, and it could not name the receiver.
- **Only one gate, at capture time.** A yes taken back before the send would not hold.
- **Consent as a normal setting.** Then the settings API, a preset or the Nix module could say yes.
- **A spoken yes.** A speaker could give it (decision 5).
- **Folding ElevenLabs into the card.** Its own notice already works (decision 4).
- **A card for every prompt.** Sending prompts is what the product does (decision 1).
- **Copying freefall's pattern table.** We already own most shapes in `SECRET_LINE` (decision 9).
- **Dropping whole lines in diagnostics,** as sessions do. The line around a key is what explains the bug.
- **Scrubbing `server.log` as it is written.** A later issue (decision 8).

## Risks

- **All hosts.**
  - Consent is disclosure, not a security wall. This is the riskiest point to state honestly. At Mechanic the
    agent can run shell commands as you. The bridge asks before reads of the companion's runtime file
    (`nixi-nixarchy/bridge/trust-policy.js:245`, `:318`), but an approved command could reach the page token and
    post the yes. The docs must say that the card tells you who receives a picture; it does not stop an agent
    you gave Mechanic.
  - A wrong name on the card is worse than no card. Hence the environment rule above and the plain wording for
    OpenCode.
  - The first "look at this" after the update shows a card where there was none. Voice-only use meets "I need
    your OK on screen".
  - Over-scrubbing can hide a useful id. Store paths, commit ids and hashes are protected; the tests pin them.
- **p620 and razer.** A turn that waits for the card holds the turn lock, like an approval card. A card left
  open blocks that turn until answered or stopped.
- **p510.** Not touched without the owner's OK.
- **"Take it back" can wait on a write (revision R3-F1).** The prompt is written under the consent lock. If
  the agent process does not read its input, that write blocks and "Take it back" waits with it. Stop kills
  the process, which ends the write. Accepted: the other choice is a gap in which a withdrawn yes is ignored.
- **A sent prompt stays sent.** Taking the yes back after the write cannot recall it. The docs say so.

## Verification

Commands start with `nix develop .#ci -c python3 -B .github/ci/run_tests.py`, written `RUN` below. Tests use
`nixi_env`, never the real HOME. "Red" names a run that must fail before the change.

- O1: `RUN test_consent.py`: with no `consent.json`, `/api/capture` returns the consent answer naming
  Anthropic and the screenshot tool is never run (the fake tool records calls). The same for a camera turn.
  Red: the same test on the parent commit, where the capture is taken. Page: `RUN test_consent_fit.py` shows
  the card with the receiver's name.
- O2: `RUN test_consent.py`: a no leaves no file and no capture; `RUN test_consent_fit.py`: the page shows the
  "nothing was sent" line.
- O3: `RUN test_consent.py`: after a yes, a second capture runs with no card; the same after the server is
  started again on the same data folder.
- O4: `RUN test_consent.py`: accept for `claude`, switch the agent to `codex`, capture: the answer lists
  OpenAI under `new`. Then accept, and both agents are covered.
- Revision R2-F1 (heavy), `RUN test_consent.py`, with a fake bridge process: a bridge started for `codex` is
  still alive, the setting is changed to `claude`, and the record covers Anthropic only. A camera turn then
  shows the card naming OpenAI, and the fake bridge receives no picture. After that yes the turn is sent.
  With no live bridge the card names the configured agent. Red: on the parent of the fixing commit the
  picture reaches the fake `codex` bridge with a record that covers Anthropic only.
- O5: `RUN test_consent_fit.py`: Settings lists the receivers; "Take it back" removes `consent.json`, empties
  the screenshot folder, and the next capture asks again.
- O6: `RUN test_diagnostics_scrub.py`: a log holding one of each shape gives diagnostics with none of the
  secret values and with each label, host and status code still there. Red: the same test on the parent
  commit.
- O7: same file: a store path, a 40-character commit id and a `sha256-` hash come through unchanged.
- Revision F3: same file: one synthetic 64-character hex string appears twice in the fixture log, once as the
  value of `X-Amz-Signature=` and once alone as a commit id. The first is replaced, with the host, the
  parameter name and the status code kept; the second comes through unchanged.
- O8: `RUN test_eleven.py test_eleven_speaker.py` pass unchanged, and `RUN test_consent.py` checks that
  `eleven_on` still needs `confirm: "cloud"`.
- Gate placement (heavy): `RUN test_consent.py` also covers, each with the fake capture tool and a fake bridge:
  a yes taken back between capture and send (the turn is refused, the bridge receives no picture);
  `/api/consent` with the tool token (refused); a reused or expired nonce (refused); names in the request body
  that differ from the computed receivers (ignored); a `consent.json` that cannot be written (nothing sent);
  and the phone path, which still works with no consent.
- Revision F1 (heavy): `RUN test_consent.py`, with a fake sender in place of `run_claude` and of `run_bridge`:
  the yes is taken back after the prompt was built and before the send, in direct mode and in Nixi mode, and
  again between a first send that asks for a retry and the retry. Each time the fake sender receives nothing
  more and the turn ends with the "nothing was sent" line. A text-only turn with no record is still sent. Red:
  the direct-mode case on the parent of the fixing commit, where `run_claude` is called.
- Revision R3-F1 (heavy): `RUN test_consent.py`, with a fake process in place of the Claude process and of
  the bridge process, so the check is at the real write and not at the sender's entry. For each sender:
  - the sender is paused after its entry checks and just before its final check; "Take it back" is
    answered; the sender is let go: the fake process's input received nothing, the turn ends with the
    "nothing was sent" line, and in direct mode the fake process was stopped;
  - the sender is paused inside its write; "Take it back" is posted and has not answered while the write
    is held; after release it answers, the record is gone, and the input holds the prompt exactly once;
  - bridge only: the bridge is replaced by a second fake process between the entry check and the write:
    neither process receives the prompt.

  Red: the first case for each sender on the parent of the fixing commit, where the prompt is written after
  the withdrawal.
- Revision R3-F3: `RUN test_diagnostics_scrub.py`: one synthetic 64-character hex string appears twice in
  the fixture log, once alone after `Bearer` and once as a commit id. Through `diagnostics()` the first is
  replaced and the second comes through unchanged. Through `redact_session` the `Bearer` line is dropped and
  the commit line is kept. Red: both on the parent of the fixing commit, where the `Bearer` value survives.
- One list of shapes: `RUN test_sessions.py` passes unchanged, and `test_diagnostics_scrub.py` asserts that
  `SECRET_LINE` matches every sample the new list scrubs.
- Whole suite: CI's main job command, as in recent plans.

## Revision after the Codex plan review

Owner decisions, 2026-12-17. Both come from Codex's review of the draft plan (round 1, findings F1 and F3),
were confirmed in the code, and change this spec's Design and Verification above.

- **F1. Check consent again before every sender, including `run_claude`.** Before: the second check sat only
  at `attach_prompt` and inside `run_bridge`. Direct mode does not pass `run_bridge`, and the dispatch loop can
  send the same prompt again on a retry, so a yes taken back after the prompt was built could still be
  followed by a send. Now: the turn's dispatch loop checks before each sender call and each retry, for any
  turn that holds captured material. The check inside `run_bridge` stays.
- **F3. Named credential fields are always scrubbed, whatever the value looks like.** Before: 40 to 64
  character hex ids were set aside before any scrubbing, so a signed URL value that happened to be such a
  string would have stayed readable, against O6. Now: `signature=`, `sig=`, `token=`, `X-Amz-Signature` and
  the other named fields are scrubbed first; plain hex ids elsewhere stay readable, as O7 asks.

### Second revision, after Codex's round-2 plan review

Approved by the owner (commit bf51ec0).

- **R2-F1. The card names the receiver of the bridge that will really send.** Before: receivers came from the
  agent setting alone. The bridge process outlives a change of that setting, so the card could name Anthropic
  while a bridge started for Codex was still the sender, and a yes for one receiver could release a picture
  to another. Now: the live bridge's own agent decides the receiver, in the card and in the send check; the
  setting decides only when no bridge is alive. Changed above: Design 1 (one new point) and Verification (one
  new entry). No outcome changes.

### Third revision, after Codex's round-3 plan review

Approved by the owner (commit 3c84d4b). Both findings were confirmed in the code.

- **R3-F1. The last consent check and the write of the prompt happen together.** Before: consent was checked
  when a sender was called. Direct mode then starts the Claude process and only afterwards writes the prompt
  (`:7449`, `:7457`); the bridge builds its note and then writes (`:7959`), and it writes to whatever process
  it holds at that moment, not the one that was checked (`:7620-7626`). A yes taken back in that gap was not
  seen, and a replaced bridge could receive a prompt checked for another one. Now: each sender checks once
  more and writes while holding the consent lock, so "Take it back" either comes first and nothing is
  written, or comes after a write that is complete; and the bridge writes only to the process it checked.
  What this cannot do is recall a prompt that has already been written. Changed above: Design A.3 (three
  new points), Risks (two new points) and Verification (one new entry). No outcome changes.
- **R3-F3. Every explicit credential is scrubbed before ids are set aside.** Before: only the named fields
  ran first; the known shapes, `Bearer` among them, ran after the 40 to 64 character hex ids had been set
  aside. A `Bearer` token made only of hex characters was therefore set aside as an id and put back
  readable. Now: named fields and all known shapes run first, and ids are protected only from the last
  catch-all rule, which is the only rule that can mistake them. Session reading had the same hole and gets
  the same order: one more kind of line (`Bearer` with a pure hex token) is now dropped there. Changed above:
  Part B (the order, and one new point on session reading) and Verification (one new entry).

### Fourth revision, after Codex's round-5 plan review

Owner decision, 2026-12-17.

- **A failed screenshot removes its own file.** Before: the spec said `capture()` stays unchanged. But its
  screenshot command can write the file and then exit with an error (`:1602-1603`); `capture()` then raises
  and leaves the file behind. After "Take it back" had emptied the folder, such a late file would stay
  there. Cleaning up from outside `capture()` could only be done by guessing which file was its own, with
  a risk to another request's newer picture. Now: `capture()` deletes its own file before it raises, as
  `capture_camera` already does. This is the only change to the two functions, and they still have no gate
  of their own. Changed above: Design A.3 (one point). No outcome changes.

### Fifth revision, after Codex's round-6 plan review

Owner decision, 2026-12-17.

- **A screenshot's file name gets a longer random part.** Before: the name was the second plus four hex
  characters (`:1555`), so two captures started in the same second could pick the same file, and with the
  fourth revision the older one could then delete the newer picture when it failed. Now: `token_hex(8)`,
  sixteen hex characters. This is the second and last change to `capture()`. Changed above: Design A.3
  (one sentence). No outcome changes.

## Decisions

Owner, 2026-12-17: every point this spec decided beyond the intent is accepted as written.
