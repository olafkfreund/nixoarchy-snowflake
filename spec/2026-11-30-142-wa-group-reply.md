---
status: approved
issue: 142
intent: intent/2026-11-30-142-wa-group-reply.md
---

# Spec: text replies in WhatsApp group chats

## Design

The direct-chat reply path is reused as it is: thread card → `wa_reply` token → `wa_draft` → draft card → trusted
click on **Send** → `wa_send` → bridge `/send`. Groups get into that path at three gates and nowhere else.

**Bridge (`whatsapp-bridge/send.go`).**
- `send()` refuses any JID that `direct()` rejects (`:96`). Text sends now also accept a group: `jid.Server ==
  types.GroupServer` (`@g.us`) with a non-empty `jid.User`. A staged file to a group is still `not_sent`. Broadcast,
  newsletter and other servers stay refused.
- The sent message's chat row is stored with `is_group` true for a group (`:137` passes a hard-coded `false`; the
  `ON CONFLICT` in `store.go:147-150` does not update `is_group`, so this only matters when the row is new).
- `TestSendAndStage` (`api_test.go:186-195`) changes from "groups refused" to: `@g.us` text is sent, an `@g.us` file
  is refused, `@broadcast` and `@newsletter` text is refused.

**Tokens (`app/stages.py:497-503`).** A `wa_thread` with `is_group` mints only `reply`, and only when the chat JID
ends with `@g.us`. `wa_thread` sets `is_group` for every non-direct JID (`app/server.py:8032`), broadcasts included,
so the JID check is what keeps status broadcasts without a Reply. No `file`, `summary`, `suggest` or Play for groups
(Play is already direct-only, `:516`).

**Draft (`app/server.py:8037-8058`).** `wa_draft` accepts an `@g.us` JID only for `kind == "wa_draft"`; `wa_file`
stays direct-only. The draft page gets `group: True` for a group. `wa_send` sends to the draft's JID and needs no
change.

**Voice.** No change: `_wa_find(direct_only=True)` for "reply" and "file" (`app/server.py:8459`) keeps voice drafts
direct-only. "whatsapp <group>" still only opens the chat.

**Cards (`app/static/index.html`).**
- `stageWaThread` (`:3608`): the actions block shows **Reply** whenever `ev.reply` is set; **Send a file**,
  **Summarise** and **Suggest a reply** stay inside `if(!ev.is_group)`.
- `stageWaDraft`: with `ev.group`, the name line reads "To the group: <name>" (`wa.to_group`), so the target is
  plain before the click.

**Strings.** `wa.to_group` in `app/lang/en.json`, `nb.json`, `pl.json`.

**Guide (`docs/GUIDE.md:242`).** "You can send text to direct chats and groups (from the open group chat, with a
click). Files go to direct chats only. Summarise and Suggest a reply are for direct chats only."

## Alternatives rejected

- **A voice phrase for group replies** ("reply to the family group: …"): group names are easy to confuse with
  contacts, and a wrong send reaches many people. Out by the intent.
- **Files and summaries for groups**: out by the intent (summaries would send other people's messages to Claude).
- **A second confirmation click for groups**: the draft card already needs a trusted click on Send and now names the
  group. A second click adds friction without a new check.

## Risks

- A reply sent to the wrong group: the card names the group, and the draft can only come from that group's open
  thread.
- WhatsApp ban risk for unofficial clients grows a little with group sends (`spec/2026-11-26-126-whatsapp.md:11`).
  The Guide already warns.
- The bridge must be rebuilt (Go change); the `vendorHash` does not change (no new module).

## Verification

- `go test ./...` in `whatsapp-bridge/` (also run by the Nix build).
- `tests/test_whatsapp.py`: a group thread mints only `reply`; a broadcast thread mints nothing; a group reply token
  opens a draft with `group: True` and sends to the group JID on `wa_send`; `wa_file` with a group token is refused.
- `tests/stages_fit.mjs`: a group thread shows only **Reply**; a group draft shows "To the group: …".
