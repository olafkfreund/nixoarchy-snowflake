---
status: approved
issue: 266
intent: intent/2026-12-28-266-mail-send-click.md
---

# Spec: sending mail needs the same real click as the other send buttons

Line numbers are `app/server.py` and `app/static/index.html` on `fix/266-mail-send-click`'s base (origin/main).

## Design

### Server: refuse at the route

In `/api/mail/send` (`app/server.py` 14398-14400), before `mail_send()` is called:

- read the body as today;
- if `click_ok(self.headers.get("X-Nixi-Click") or "")` is false, answer
  `403 {"ok": false, "need_click": true}` and stop.

`mail_send()` (12710) is not changed. Its checks stay: mail on, live draft, ten-minute limit, exact text,
account list. The refusal comes before it, so the draft is not used up and `gog` is not called (O1).

The answer does not use `"error": "forbidden"`. The page's `post()` treats that value as "the server
restarted" and reloads (`app/static/index.html` 1388-1389), and a reload locks the click key for good.

The tool token still cannot reach this route: it is not in `TOOL_PATHS` (101).

### Page: send the key, keep the button

In `mailReview` (`app/static/index.html` 4459-4470):

- The Send click posts with the click key, the same way the phone and WhatsApp buttons do (4208, 4238):
  `post('/api/mail/send', {...}, {headers: hdr(Object.assign({'Content-Type':'application/json'}, CLICKKEY.hdr()))})`.
- `mailSent` (4465-4466) gets one new branch, first: when the answer has `need_click`, keep the buttons,
  enable Send again, and show "That needs a click on Send here." Nothing else in `mailSent` changes, so
  "Sent", "I don't know if it was sent…" and "That reply is gone, review it again" keep their meaning.
- The real-pointer rule at 4468 stays, so Enter, `y` and the voice still never send (O4).

When issue 268 is done, its notice explains a locked key. This card needs no second wording for that.

### The two sides land together

Server check and page header go in one commit. With only the server change, every Send is refused. With only
the page change, nothing is protected. The plan makes them one step.

### Docs

`docs/GUIDE.md`: one sentence in the mail section, that Send needs a real click on the card, like texts and
WhatsApp.

## Alternatives rejected

- **Check inside `mail_send(…, keyed)`**, as `phone_send` does: the twelve direct `mail_send()` calls in
  `tests/test_mail.py` would all need the new argument, and the boundary that matters is the HTTP one.
- **Answer a plain `403 {"ok": false}`** like the other routes: the mail card could not tell "no click key"
  from "draft gone", and would say the reply is gone when it is not.
- **Remove the button and ask for a new review:** the draft is still valid; a second review is wasted work.
- **Cover the other window-token actions here** (ring, share to phone, settings, update): out of scope by the
  owner's decision; a follow-up issue lists them.

## Risks

- After a page reload or renderer crash the key is locked, and mail cannot be sent until Nixi restarts. That
  is intended, and it is what 268 explains to the user.
- If the page loads and the click-key request fails for another reason, Send is refused until a restart. The
  message then says "needs a click", which is not the whole truth. 268 fixes the wording.
- A browser-fallback page behaves the same as the native window; not tried on a running Nixi.

## Verification

- O1: `tests/test_mail.py`, new test through the real handler: no header, a wrong key, and a locked key each
  give 403 with `need_click`; `MAIL_DRAFT` is unchanged; the fake `gog` saw no `send`. A following request
  with the right key sends.
- O2: `tests/test_mail.py`: the handler helper (913-927) sends `X-Nixi-Click` for `/api/mail/send`, and
  `setUp` (73) claims the key, as `tests/test_grant_route.py` 24 does. `test_send_argv_audit_and_one_use`
  (657-670) then passes unchanged. `tests/mail_fit.mjs`: the fetch stub records the header as
  `tests/phone_fit.mjs` 34 does, and the Send click at 90-94 is asserted to carry a non-empty key.
- O3: `tests/mail_fit.mjs`, new case: the stub answers `{"ok": false, "need_click": true}`; the card shows
  "That needs a click on Send here." and Send is still there and enabled.
- O4: the existing "nothing else sends" cases in `tests/mail_fit.mjs` (from 96) pass unchanged.
- Unchanged and green: `test_mail_routes_reject_tool_token` (878-882), `test_no_agent_turn_or_claude_for_mail_flow`
  (884-892) with the key in the helper, and `test_send_source_has_one_guard_and_one_send_route` (900-910).

Not checked: how the `mail_fit` harness serves `/api/click-key` to the page. `phone_fit.mjs` asserts a
non-empty key in the same kind of harness, so it is expected to work; the plan confirms it first.
