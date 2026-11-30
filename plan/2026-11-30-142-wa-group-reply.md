---
status: approved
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

1. **Bridge** `whatsapp-bridge/send.go`, `whatsapp-bridge/api_test.go`:
   - `send.go:42-44`: add `func group(jid types.JID) bool { return jid.User != "" && jid.Server == types.GroupServer }`.
   - `send.go:96`: refuse when `!(direct(jid) || (staged == "" && group(jid)))`, so a file to a group stays
     `not_sent`. `normalJID` (`api.go:162-174`) only rewrites `@lid` JIDs, so a group JID reaches `SendMessage`
     unchanged.
   - `send.go:137`: `StoreChat(jid.String(), "", group(jid), time.Now())`.
   - `api_test.go`: the fake's `SendMessage` records the destination JID and the message text (`to`, `text`).
     `TestSendAndStage`: the first loop keeps `status@broadcast` and `@newsletter` text refused and drops `@g.us`.
     At the end, with a valid staged file ("small") written again and the fake logged in and connected:
     `123@g.us` with that staged file is `not_sent`, the file is kept and no send happens; `123@g.us` text "hi
     group" is `sent`, the fake's `to` is `123@g.us` and `text` is "hi group", and `b.store.Chats("123@g.us", 1)`
     returns that chat with `is_group` true. The final send count goes from 2 to 3.
   → verify: from `whatsapp-bridge/`, `nix develop ..#ci -c go test ./...` passes; `nix build .#nixi-whatsapp-bridge`
   succeeds (same `vendorHash`).
   Traps: never `@broadcast` or `@newsletter`.

2. **Tokens and draft** `app/stages.py:497-503`, `app/server.py` (`wa_draft` `:8037-8058`, `wa_quick` `:8474-8483`):
   - stages: for a `wa_thread` with `is_group`, mint only `reply`, and only when `jid.endswith("@g.us")`.
   - `wa_draft`: allow `jid.endswith("@g.us")` only when `kind == "wa_draft"`. For a group, before taking
     `WA_LOCK`, look up the group's own name with `wa_call("chats", jid, 5)` and take the row whose `jid` equals the
     JID exactly (the bridge's `/chats?q=` also matches on the JID, `read.go:32-38`); the token's `name` is not used
     for a group, because a group-mention card carries the sender's name, or "" with notification details off
     (`app/server.py:8376,8394`). The draft page gets `"group": True` and that name. No name found (or the lookup fails): refused
     with "I couldn't find that WhatsApp chat." After the lookup, under `WA_LOCK`, the token must still be the
     current stage's and `WA_GEN` unchanged, or the draft is refused.
     `/api/wa/file` calls `wa_draft` with `wa_file` and any `wa_reply` token, so the kind check is what keeps files
     away from groups.
   - `wa_quick`: after opening the hit's thread, take the action token only when the current stage is a `wa_thread`
     and `WA_THREAD["jid"]` is the hit's `jid`, read together under `WA_LOCK`; otherwise the error card. (The
     current page has its `jid` removed, so the opened thread is `WA_THREAD`, which `wa_thread` sets with the
     stage under the same lock.) A card swapped in meanwhile (a group thread) can't
     take the dictated text.
   - `tests/test_whatsapp.py`:
     - a group thread page has `reply` and no `file`/`summary`/`suggest`; `test_broadcast_thread_cannot_open_draft`
       still has no `reply`;
     - with a group thread open: first `wa_draft(reply_token, "wa_file")` is refused while the token is live, then
       `wa_draft(reply_token, "wa_draft")` gives a draft page with `group: True` and the group's name from the fake
       chats (not the sender's), and `wa_send` sends to the group JID;
     - the group-mention path: a `wa_new` card for a group with `notify_details` off, its open token, then Reply:
       the draft shows the group's name;
     - `wa_quick` reply: when the current stage after the thread open is a different (group) thread, no draft is
       made (`WA_DRAFT` stays `None`).
   → verify: in `tests/`, `nix develop ..#ci -c python3 -m unittest test_whatsapp` passes.
   Traps: tests use the temp HOME and `nixi_env` (#176); the WhatsApp class patches `CONF_PATH` (#135).

3. **Cards and strings** `app/static/index.html` (`stageWaThread` `:3608`, `stageWaDraft`), `app/lang/{en,nb,pl}.json`:
   - thread: show **Reply** when `ev.reply`, outside the `if(!ev.is_group)` block; the other actions stay inside it.
   - draft: with `ev.group`, the name line is `pageLine('wa.to_group','To the group')` followed by `': ' + name` when
     the name is not empty (`pageLine` returns the string as is, it does not fill values).
   - `wa.to_group`: en "To the group", nb "Til gruppen", pl "Do grupy".
   - `tests/stages_fit.mjs`: the group thread case (`:767`) gets `reply` and checks only **Reply** shows; a group
     draft fixture checks the full line "To the group: Family Example".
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

## Review

Codex (gpt-6.2-astra) plan review, 2026-11-30, verdict NOT READY, four findings, all confirmed and folded in above:
1. A group draft opened from a mention card would show the sender's name (or none): `wa_show_pending` puts
   `sender_name` or "" in the card (`app/server.py:8376,8394`). Now the group's name is looked up by its JID.
2. `wa_quick` takes whatever Reply token is current after opening the thread (`:8478-8481`), so a group thread swapped
   in meanwhile could take a dictated reply. Now bound to the opened JID.
3. The Go fake drops the destination, and the group-file refusal ran before a valid staged file existed. The fake now
   records `to` and `text`; the group cases run with a valid file; the send count is updated.
4. Refusing `wa_file` after opening the draft would test an expired token (`STAGES.get` reads only the current stage,
   `app/stages.py:663-667`). The file refusal now runs first.

Codex (gpt-6.2-astra) diff review, 2026-11-30, verdict NOT READY, two findings, both confirmed and fixed in the same
commit as this note:
1. `wa_draft`'s group-name lookup is a bridge call; a chat switch or a bridge restart during it could still publish a
   draft for the old group, stamped with the new generation. The token and `WA_GEN` are now rechecked under the lock.
2. A group with no stored name gave a sendable "To the group" draft, against the intent's "by name". Now refused.

## Rollback

Revert the PR and rebuild the bridge.
