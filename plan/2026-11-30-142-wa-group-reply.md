---
status: draft
issue: 142
spec: spec/2026-11-30-142-wa-group-reply.md
coders:
  1: claude   # manager: a fork can't start a coder agent; small Go change with the cause read in-session
  2: claude   # manager: token and draft gates need the trust-path facts gathered in-session
  3: claude   # manager: two small UI changes and three strings
  4: claude   # manager: one Guide paragraph
reviewers:
  - codex     # plan review (agent-team default)
  - codex     # diff review: a provider other than the implementer (Claude)
---

# Plan: text replies in WhatsApp group chats

Decisions from the approved spec:

- Reuse the direct reply path; groups enter it at three gates only: the bridge's `send()`, the thread's token
  minting, and `wa_draft`.
- Text only, real groups only (`@g.us`). No files, Summarise, Suggest, Play or voice phrase for groups.
- The draft card names the group ("To the group: <name>"); every send is still a trusted click on **Send**.
- This reverses #126's "direct chats only" for text, by the owner's decision.

## Steps

1. **Bridge** `whatsapp-bridge/send.go`:
   - `:42-44`: add `func group(jid types.JID) bool { return jid.User != "" && jid.Server == types.GroupServer }`.
   - `:96`: refuse when `!(direct(jid) || (staged == "" && group(jid)))`, so a file to a group stays `not_sent`.
   - `:137`: `StoreChat(jid.String(), "", group(jid), time.Now())`.
   - `whatsapp-bridge/api_test.go:186-195` `TestSendAndStage`: `@g.us` text gives one send; `@g.us` with a staged
     file, `status@broadcast` and `@newsletter` give `not_sent` and no send.
   → verify: from `whatsapp-bridge/`, `nix develop ..#ci -c go test ./...` passes; `nix build .#nixi-whatsapp-bridge`
   succeeds (same `vendorHash`).
   Traps: `normalJID` must leave a group JID as it is (check it); never `@broadcast` or `@newsletter`.

2. **Tokens and draft** `app/stages.py:497-503`, `app/server.py:8037-8058`:
   - stages: for a `wa_thread` with `is_group`, mint only `reply`, and only when `jid.endswith("@g.us")`.
   - `wa_draft`: allow `jid.endswith("@g.us")` only when `kind == "wa_draft"`; add `"group": True` to the draft page
     for a group. (`/api/wa/file` calls `wa_draft` with `wa_file` and any `wa_reply` token, so the kind check is
     what keeps files away from groups.)
   - `tests/test_whatsapp.py`: a group thread page has `reply` and no `file`/`summary`/`suggest`; the broadcast test
     (`test_broadcast_thread_cannot_open_draft`) still has no `reply`; a group reply token gives a draft with
     `group: True`, and `wa_send` sends to the group JID with the fake; the same token with `wa_file` is refused.
   → verify: in `tests/`, `nix develop ..#ci -c python3 -m unittest test_whatsapp` passes.
   Traps: tests use the temp HOME and `nixi_env` (#176); the WhatsApp class patches `CONF_PATH` (#135).

3. **Cards and strings** `app/static/index.html` (`stageWaThread` `:3608`, `stageWaDraft`), `app/lang/{en,nb,pl}.json`:
   - thread: show **Reply** when `ev.reply`, outside the `if(!ev.is_group)` block; the other actions stay inside it.
   - draft: with `ev.group`, the name line is `pageLine('wa.to_group','To the group: {name}')` with the name filled in
     (check how `pageLine` fills values; else join the label and the name).
   - `wa.to_group`: en "To the group: {name}", nb "Til gruppen: {name}", pl "Do grupy: {name}".
   - `tests/stages_fit.mjs`: the group thread case (`:767`) gets `reply` and checks only **Reply** shows; a group
     draft fixture checks the "To the group" line.
   → verify: in `tests/`, `nix develop ..#ci -c python3 -m unittest test_stages_fit test_lang` passes (headless,
   GPU off).
   Traps: no GPU browser (memory); the lang test checks all three files have the same keys.

4. **Guide** `docs/GUIDE.md:242`: replace "You can send to direct chats only. Group chats are read and download
   only." with text replies to groups from the open group chat; files, Summarise and Suggest a reply direct only.
   → verify: read the section.
   Traps: none.

## Tests

- `go test ./...` in `whatsapp-bridge/` and `nix build .#nixi-whatsapp-bridge`.
- `test_whatsapp`, `test_stages_fit`, `test_lang` from `tests/` in `nix develop .#ci`.
- README "Working on it": decide whether the plugin sandbox run is needed (no plugin code changes expected).

## Rollback

Revert the PR and rebuild the bridge.
