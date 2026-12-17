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

- The last two are a second check at the moment of sending. They catch a yes taken back between the capture
  and the send, and any future caller that forgets the first check.
- Not gated: the phone path (`:10303`), which sends to your own phone through Flux and has its own switch
  (decision 10); ordinary typed and spoken prompts (decision 1).
- `capture()` and `capture_camera()` themselves stay unchanged, so the phone path keeps working.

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
- **Kept readable (O7).** Before scrubbing, Nix store paths and 40 to 64 character hex ids are set aside, as
  `PLAIN` does (`:7662`), and put back after. `sha256-...=` hashes are set aside too.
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
- O5: `RUN test_consent_fit.py`: Settings lists the receivers; "Take it back" removes `consent.json`, empties
  the screenshot folder, and the next capture asks again.
- O6: `RUN test_diagnostics_scrub.py`: a log holding one of each shape gives diagnostics with none of the
  secret values and with each label, host and status code still there. Red: the same test on the parent
  commit.
- O7: same file: a store path, a 40-character commit id and a `sha256-` hash come through unchanged.
- O8: `RUN test_eleven.py test_eleven_speaker.py` pass unchanged, and `RUN test_consent.py` checks that
  `eleven_on` still needs `confirm: "cloud"`.
- Gate placement (heavy): `RUN test_consent.py` also covers, each with the fake capture tool and a fake bridge:
  a yes taken back between capture and send (the turn is refused, the bridge receives no picture);
  `/api/consent` with the tool token (refused); a reused or expired nonce (refused); names in the request body
  that differ from the computed receivers (ignored); a `consent.json` that cannot be written (nothing sent);
  and the phone path, which still works with no consent.
- One list of shapes: `RUN test_sessions.py` passes unchanged, and `test_diagnostics_scrub.py` asserts that
  `SECRET_LINE` matches every sample the new list scrubs.
- Whole suite: CI's main job command, as in recent plans.

## Decisions

Owner, 2026-12-17: every point this spec decided beyond the intent is accepted as written.
