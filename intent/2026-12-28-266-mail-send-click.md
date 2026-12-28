---
status: approved
issue: 266
author: olafkfreund
---

# Intent: sending mail needs the same real click as the other send buttons

## Problem

Nixi has a "click key". The page receives it once per start and adds it to requests that come from a real
click. The server refuses a send without it. Texts, phone note replies, calls and WhatsApp messages all need
it (`app/server.py` 13734-13772, 14359-14383).

Sending mail does not. `/api/mail/send` (`app/server.py` 14398-14400) passes the request straight to
`mail_send()`. That function checks that mail is on, that the draft is the live one and not older than ten
minutes, and that the text is the reviewed text. It does not check for a click.

The page does insist on a real mouse, pen or touch click before it posts (`app/static/index.html` 4467-4470),
but that is the page's own rule. Anything that holds the window's token and can read the draft id can send the
reviewed reply without you clicking Send.

A second, smaller problem: when a send is refused, the card removes its Send button and says "That reply is
gone, review it again" (`app/static/index.html` 4465-4466). After a click-key refusal that would be wrong, since
the draft is still there.

Found by reading the code; not reproduced on a running Nixi.

## Proposed outcome

O2: narrowed by the owner on 2026-12-28. The wording in the plan's "Changes" and "Done when" applies.

- **O1.** A mail send request without the click key is refused, the draft is kept, and nothing is sent.
- **O2.** A real click on Send in the review card sends the reply as it does today.
- **O3.** When a send is refused for the click key, the card says so and does not claim the reply is gone.
- **O4.** Enter, `y` and the voice still never send mail.

## Affected users and systems

- People who use Nixi's mail review card.
- `app/server.py` (`/api/mail/send`), `app/static/index.html` (`mailReview`), `tests/test_mail.py`,
  `tests/mail_fit.mjs`, and `docs/GUIDE.md` if it describes the Send button.
- Issue 268: after a page crash the click key is locked, so mail sending joins the features that stay off
  until Nixi restarts.

## Constraints

- Use the existing click key and `click_ok()`. No second mechanism.
- No weakening of the draft checks in `mail_send()`: live draft, ten-minute limit, exact text, account list.
- The key stays out of `info`, local storage and the URL, as today.
- The tool token must still not reach `/api/mail/send`.

## Decisions

The owner accepted every recommendation below on 2026-12-28.

1. **Refuse at the route, or inside `mail_send()`?** Recommendation: at the route. The twelve direct
   `mail_send()` tests stay as they are, and the boundary that matters is the HTTP one.
2. **What does the card say after a click-key refusal?** Recommendation: keep the Send button and show "That
   needs a click on Send here". If 268 is done first, show its restart offer when the key is locked.
3. **Other window-token actions without a click key** (ring my phone, share to phone, settings switches, the
   update button): in this issue or not? Recommendation: not here. Mail is the only one that sends your words
   to another person. List the others in a follow-up issue.
4. **Order with 268.** Recommendation: 266 first. It is small, and 268 then lists mail among the locked
   features.
