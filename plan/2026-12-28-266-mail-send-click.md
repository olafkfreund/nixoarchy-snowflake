---
status: draft
issue: 266
spec: spec/2026-12-28-266-mail-send-click.md
tiers:
  1: "heavy — a send to another person gets its real-click check; server and page must change together"
  2: "light — documentation, one sentence in one file, checked by test_docs_names.py"
reviewers:
  - codex (plan)   # team default for a plan draft
  - agy (diff)     # read of the finished diff by a provider other than the implementer
files:
  - plan/2026-12-28-266-mail-send-click.md
  - app/server.py
  - app/static/index.html
  - tests/test_mail.py
  - tests/mail_fit.mjs
  - docs/GUIDE.md
dependencies: []
---

# Plan: sending mail needs the same real click as the other send buttons (#266)

No coders: the manager does both steps in one session.

Line numbers are origin/main at 265ba57. Other fixes may land first and move them; find the code by name.

## Approved decisions

Nixi's page gets a "click key" once per start and adds it to requests that come from a real click. Texts,
calls and WhatsApp sends are refused without it. `/api/mail/send` (`app/server.py` 14398-14400) is not: it
passes the request straight to `mail_send()`.

1. **Refuse at the route.** Before `mail_send()` is called: when
   `click_ok(self.headers.get("X-Nixi-Click") or "")` is false, answer
   `403 {"ok": false, "need_click": true}`. `mail_send()` (12710) is not changed, so the draft is not used up
   and `gog` is not called.
2. **Never answer `"error": "forbidden"` here.** The page's `post()` reloads on that value
   (`app/static/index.html` 1388-1389), and a reload locks the click key until Nixi restarts.
3. **The page sends the key.** The Send click in `mailReview` (4467-4470) posts with
   `{headers: hdr(Object.assign({'Content-Type':'application/json'}, CLICKKEY.hdr()))}`, as the phone and
   WhatsApp buttons do (4208, 4238).
4. **Refusal text, button kept.** `mailSent` (4465-4466) gets one new first branch: on `need_click` it keeps
   the buttons, enables Send again and shows "That needs a click on Send here." The other three messages keep
   their meaning.
5. **The real-pointer rule stays** (4468): Enter, `y` and the voice never send.
6. **Both sides in one commit.** Server alone: every Send is refused. Page alone: nothing is protected.
7. **Out of scope:** the other window-token actions without a click key. A follow-up issue lists them.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 A mail send request without the click key is refused, the draft is kept, and nothing is sent | `tests/test_mail.py` `test_send_needs_the_click_key`, through the real request handler and the real `click_ok()` | pre-merge |
| O2 A real click on Send in the review card sends the reply as it does today | `tests/test_mail.py` `test_send_argv_audit_and_one_use` passes with the key in the request; `tests/mail_fit.mjs` case 4 sees the key on the Send post | pre-merge |
| O3 When a send is refused for the click key, the card says so and does not claim the reply is gone | `tests/mail_fit.mjs`, new case: the message is "That needs a click on Send here." and Send is still there and enabled | pre-merge |
| O4 Enter, `y` and the voice still never send mail | `tests/mail_fit.mjs` case 5 ("nothing else sends") passes unchanged | pre-merge |

## Steps

1. `app/server.py:14398-14400` and `app/static/index.html:4465-4470`, one commit. Tests first.
   - `tests/test_mail.py`:
     - `setUp` (73): claim the key for the test, `mock.patch.dict(s.CLICK, claimed=True, spoiled=False)`, as
       `tests/test_grant_route.py` 24 does.
     - `_handler` (913-921) and `post` (923-927) take an optional `click`. By default the header
       `X-Nixi-Click` carries `s.CLICK_KEY` for `/api/mail/send` only. `click=None` sends no header.
     - New `test_send_needs_the_click_key`: review a draft, then post `/api/mail/send` three times: with no
       header, with a wrong key, and with the right key while `s.CLICK["spoiled"]` is true. Each answers
       `(403, {"ok": False, "need_click": True})`; `s.MAIL_DRAFT` is the same object as before; the fake
       `gog` recorded no call with `send`; `sends.log` has no new line. Then the right key with the lock
       cleared answers `{"sent": True, …}`.
   - `tests/mail_fit.mjs`:
     - The fetch stub (lines 36-48) records `click: (o.headers||{})['X-Nixi-Click']||null` on each mail post,
       as `tests/phone_fit.mjs` 34 does, and answers `/api/mail/send` from a queue `window.__q.send` when one
       is set (default `{sent:true,thread:'t'}`).
     - Case 4 (86-94): compare `u` and `b` as today, and add: the post's `click` is a non-empty string.
     - New case after 4: queue `{ok:false,need_click:true}`, open and review a card, click Send with the real
       mouse. The message is "That needs a click on Send here.", Send exists and is not disabled, and exactly
       one send was posted. A second real click (default answer) then shows "Sent".
   - Red run on origin/main, both for the right reason: `test_send_needs_the_click_key` fails because the
     request without a key answers 200 and the mail is "sent"; `mail_fit` fails because the Send post carries
     no key.
   - Code, server: in the `/api/mail/send` branch, after the body is read, add the `click_ok` check of
     decision 1 before the `mail_send()` call.
   - Code, page: the post at 4470 gets the headers of decision 3. `mailSent` starts with
     `if(r&&r.need_click){ send.disabled=false; msg.textContent='That needs a click on Send here.'; return; }`
     before `act.remove()`.

   → verify by
   `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_mail.py test_mail_fit.py test_grant_route.py test_agent_approvals.py`.
   Deps: none
   Traps:
   - The tests must go through `do_POST` and the real `click_ok()`; do not mock `click_ok`.
   - `test_mail_routes_reject_tool_token` (878-882) must stay green: the tool token is stopped by the token
     gate before this route.
   - `test_no_agent_turn_or_claude_for_mail_flow` (884-892) posts a send; with the default header it stays as
     it is.
   - The twelve direct `s.mail_send(...)` calls in `tests/test_mail.py` are not touched.
   - `mail_fit` navigates once (line 17), so the page holds a key. Do not add a reload to it: a second load
     locks the key of that test's server.
   - `mail_fit` skips without node and chromium and the run still says OK: check that it ran.
   - Headless Chromium with the GPU off only; never a GPU Chrome preview.
   - `send.disabled=false` only in the new branch: after "Sent" the button must stay gone.
   Skills: none

2. `docs/GUIDE.md:534-535`: the "Click only" bullet ends "Nixi's own send and herdr-write cards need the same
   click." Add: "So does Send on a mail reply."
   → verify by `grep -c "So does Send on a mail reply" docs/GUIDE.md` (prints 1) and
   `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_docs_names.py`.
   Deps: 1
   Traps: none
   Skills: none

## Post-merge

1. After the next deploy, review a reply in the mail card and click Send: it is sent. Reload the page, try
   again: the card says "That needs a click on Send here." and keeps the button (until 268, a restart is
   needed after a reload).
2. Open the follow-up issue for the other window-token actions without a click key: ring my phone, share to
   phone, the settings switches and the update button.
3. Comment `@codex review` on the PR when it is opened.

## Tests

`nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py --exclude test_accessories_fit.py --exclude test_new_character_fit.py`:
all pass.

## Rollback

Revert the commit of step 1 as a whole: server and page go back together. No setting, stored data or draft
format changes.

The branch is pushed only with the finished fix: the repository is public, and a pushed branch with the test
but without the check would describe the hole.

Before each commit run `git status`; never `git add -A`. Run `graphify update .` after step 1.

## Deviations

None yet.

## Evidence

None yet.

## Review triage

None yet.
