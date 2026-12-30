---
status: approved
issue: 278
spec: spec/2026-12-30-278-spoken-approval.md
tiers:
  1: "heavy — decides when a spoken word may approve a command"
  2: "light — one sentence in each of two guides, checked by test_docs_names.py"
reviewers:
  - codex (plan)   # team default for a plan draft
  - codex (diff)   # team default: a provider other than the one that writes the code
files:
  - plan/2026-12-30-278-spoken-approval.md
  - app/static/index.html
  - tests/approve_e2e_fit.mjs
  - tests/grant_fit.mjs     # calls voiceAnswer() with the switch that goes
  - tests/mail_fit.mjs      # the same
  - tests/signin_fit.mjs    # the same
  - docs/GUIDE.md
  - docs/GETTING-STARTED.md   # it also says you can say "always"
dependencies: []
---

# Plan: A spoken answer to an approval card is the whole phrase (#278)

No coders: the manager does both steps in one session, in order. Line numbers are commit aa14549.

## Approved decisions

`voiceAnswer()` (`app/static/index.html:5134`) decides what a spoken answer to an approval card means. Only `askAloud()` (5138)
calls it.

1. **The same rules in Nixi mode and direct mode.** The `bridged` switch goes.
2. **No comes first, anywhere in the sentence:** no, nope, nah, don't, do not, stop, cancel, wait, never.
3. **Yes must be the whole phrase:** yes, yeah, yep, yup, approve, approved, "approve it", do it, go ahead. Around it only
   "please", "Nixi" or "hey Nixi", another yes word, and punctuation, in any order. "Approved it" is a report, not a yes. "Ok", "sure", "fine" and "please" alone no longer
   approve (owner, 2026-12-30).
4. **"Always" is never a spoken answer.** It needs its button. "Don't ask again" contains "don't", so it refuses that command.
5. **Anything else is no answer.** The card stays open. Nixi listens twice, as today, then waits for a click or a key. The
   reminder is the same in both modes.
6. **Not changed:** cards that need a click, the buttons and keys, the 500 ms guard, the server, the languages, and the picture card
   with its own wider list (`CONSENT_VOICE_YES`), which never approves.

Rejected: the picture card's pattern (it accepts "ok"); keeping the wider list in direct mode; checking on the server.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 A spoken yes approves a card only when it is all that was said | `tests/approve_e2e_fit.mjs`: the sentence table, and the two full rounds | pre-merge |
| O2 "Always" is never given by voice, in either mode | the same table, and the existing "always" button cases | pre-merge |
| O3 A "no" word anywhere in what was said still refuses | the same table | pre-merge |
| O4 After an answer that is neither, the card stays open and Nixi asks for "yes" or "no" | the "she said yes, I think" round | pre-merge |

## Steps

1. `app/static/index.html:5132-5148` and `tests/approve_e2e_fit.mjs` (after the spoken "yes" case, 273-280): the rule. Tests
   first.
   - Sentence table, run through the page's own `voiceAnswer()`:
     - yes: "yes", "Yes.", "yes please", "Yes, please!", "Yes, go ahead.", "yeah yeah", "hey Nixi, yes", "Hey, Nixi, yes.",
       "please, Nixi, yes", "yes, hey Nixi", "“Yes.”", "please do it", "approve it", "approved", "Yes — do it", "go ahead,
       Nixi", "yes go ahead"
     - no: "no", "No, yes was a mistake", "don't ask again" with a straight and with a curly apostrophe, "wait", "yes, but not
       now, stop", "do not approve it"
     - neither: "she said yes, I think", "approved it", "ok", "sure", "fine", "please", "go", "always", "yes always", "every
       time", "yes, and tell her I called", "yesterday", "can you approve the budget", "", "nixi", "hey nixi please", "send it",
       "I'll do it tomorrow", "go ahead and eat without me", "yes å", "yesyes"
   - The table is run twice, with the old second argument `true` and `false`, so the red run covers both modes. The
     finished function ignores it; the table keeps it as the proof that the mode makes no difference.
   - Full round, neither: `__heard` is "she said yes, I think". Nothing is posted, the server is still waiting, the card is
     open, and the page shows the reminder. Then a click on "no" ends it.
   - Full round, yes: `__heard` is "yes please", and the server gets a yes.
   - Red run, recorded per mode: "she said yes, I think" fails in both. "Ok", "sure", "fine", "please", "go" and "always" fail
     in direct mode only, and "can you approve the budget" in Nixi mode only. The first round fails because a yes is posted.
     "Yes please" passes before the change too.
   - The rounds: read the reminder while its chip is up, use a short `settle` timeout, and click "no" after the guard.
   - Code: the two patterns as constants next to the function, and
     `const voiceAnswer=said=>VOICE_NO.test(said)?'no':VOICE_YES.test(said)?'yes':null;`

     ```js
     const VOICE_NO=/\b(no|nope|nah|don['’]?t|do not|stop|cancel|wait|never)\b/i;
     const VOICE_YES=((gap,extra,yes)=>new RegExp(`^${gap}*(?:${extra}${gap}+)*${yes}(?:${gap}+(?:${extra}|${yes}))*${gap}*$`,'iu'))(
       '[\\s\\p{P}]','(?:please|(?:hey[\\s\\p{P}]+)?nixi)','(?:yes|yeah|yep|yup|approve(?:d|\\s+it)?|do it|go ahead)');
     ```
   - `askAloud()` calls `voiceAnswer(said)`, and its reminder is `say just “yes” or “no” — “always” needs a click` in both modes.
   - `tests/grant_fit.mjs:82`, `tests/mail_fit.mjs:129` and `tests/signin_fit.mjs:77`: drop the second argument. Their
     sentences stay ("yes go ahead" and "yes" are still a yes). In `mail_fit.mjs`, "send it" stays no answer.

   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_approve_e2e_fit.py test_grant_fit.py test_mail_fit.py test_signin_fit.py test_agent_approve_fit.py test_consent_fit.py`,
   and `grep -nE 'voiceAnswer\([^)]*,' app/static/index.html tests/grant_fit.mjs tests/mail_fit.mjs tests/signin_fit.mjs` prints
   nothing.
   Deps: none
   Traps: `mail_fit.mjs:131` calls `voiceAnswer.toString()`: it must stay a function. The chip that shows the reminder clears after
   3.4 s.
   Skills: none

2. `docs/GUIDE.md:256` and `docs/GETTING-STARTED.md:94-95`: a card asks before a risky step; answer "yes" or "no" by voice, or press Y / N, or click. A spoken "yes" counts
   only when it is all you say. "Always" is a button.
   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_docs_names.py`, and
   `grep -c 'only when it is all you say' docs/GUIDE.md docs/GETTING-STARTED.md` prints 1 for each. Read both passages back: neither
   says you can say "always".
   Deps: 1
   Traps: promise no more than the rule does: a bare "yes" from someone else still approves.
   Skills: none

## Tests

- The full suite in parts that run at the same time, without the three slow character files:
  `nix develop .#ci -c python3 -B .github/ci/run_tests.py <files>`: all pass.
- The page changes, so the three slow character files run too, here or in CI, before the merge.

## Rollback

Revert the commits. No setting, stored data or file format changes.

The repository is public: push the branch only when both steps are done and green. The PR says `Closes #278`: every
outcome is proven before the merge.

## Deviations

- Step 2: the guides say a spoken yes "must be the whole answer", with one example that approves and one that doesn't. The planned
  words, "only when it is all you say", would also have ruled out "yes please" (Codex, diff review).

## Evidence

- 1 red: `run_tests.py test_approve_e2e_fit.py` before the fix → 0/1 files passed: "she said yes, I think" was sent as a yes and the server answered {"ok":true}; 9 sentences wrong in Nixi mode, 19 in direct mode
- 1: `run_tests.py test_approve_e2e_fit.py test_grant_fit.py test_mail_fit.py test_signin_fit.py test_agent_approve_fit.py test_consent_fit.py` → 6/6 files passed
- 1: `grep -nE 'voiceAnswer\([^)]*,' app/static/index.html tests/grant_fit.mjs tests/mail_fit.mjs tests/signin_fit.mjs` → no match
- 2: `run_tests.py test_docs_names.py` → 1/1 files passed
- 2: `grep -c 'only when it is all you say' docs/GUIDE.md docs/GETTING-STARTED.md` → 1 and 1
- O1: `run_tests.py test_approve_e2e_fit.py` (the sentence table and both rounds) → 1/1 files passed
- O2: `run_tests.py test_approve_e2e_fit.py` ("always", "yes always" and "every time" in the table; the button cases) → 1/1 files passed
- O3: `run_tests.py test_approve_e2e_fit.py` (the "no" sentences in the table) → 1/1 files passed
- O4: `run_tests.py test_approve_e2e_fit.py` (the "she said yes, I think" round) → 1/1 files passed
- 1: the full suite without the three slow character files, in 12 parts → 159/159 files passed (before the two review fixes; `run_tests.py test_approve_e2e_fit.py test_docs_names.py` after them → 2/2 files passed)
- 2: `grep -c 'must be the whole answer' docs/GUIDE.md docs/GETTING-STARTED.md` → 1 and 1

## Review triage

Codex, plan review, 2026-12-30 (model not reported): NOT READY, 5 findings.

- codex-plan r1: 5 findings
- codex-plan r1 F1 [blocker] the pattern accepts "approved it", a report about the past => fixed (plan/2026-12-30-278-spoken-approval.md)
- codex-plan r1 F2 "please, Nixi, yes", "yes, hey Nixi" and a yes in quotation marks are not accepted => fixed (plan/2026-12-30-278-spoken-approval.md)
- codex-plan r1 F3 the two-mode table and the grep for two-argument calls contradict each other => fixed (plan/2026-12-30-278-spoken-approval.md)
- codex-plan r1 F4 docs/GETTING-STARTED.md also says you can say "always" => fixed (plan/2026-12-30-278-spoken-approval.md)
- codex-plan r1 F5 the pattern given does not take the curly apostrophe the traps ask for => fixed (plan/2026-12-30-278-spoken-approval.md)

Codex, diff review, 2026-12-30 (model not reported): NOT READY for the two findings below; it ran the sentence table on the old
and the new code (9 and 19 wrong before, 0 and 0 after).

- codex-diff r1: 2 findings
- codex-diff r1 F1 the guides say "yes" must be all you say, but "yes please" and "go ahead" approve too => fixed (dbc2a20)
- codex-diff r1 F2 the test reads the reminder's text but not whether it is visible => fixed (dbc2a20)
