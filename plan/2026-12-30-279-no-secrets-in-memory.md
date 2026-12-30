---
status: approved
issue: 279
spec: spec/2026-12-30-279-no-secrets-in-memory.md
tiers:
  1: "heavy — decides whether a secret is stored and sent to a provider"
  2: "standard — local page logic with a page test"
  3: "light — one paragraph in one guide, checked by test_docs_names.py"
reviewers:
  - codex (plan)   # team default for a plan draft
  - codex (diff)   # team default: a provider other than the one that writes the code
files:
  - plan/2026-12-30-279-no-secrets-in-memory.md
  - app/server.py
  - app/static/index.html
  - tests/test_memory_bridge.py
  - tests/remember_fit.mjs
  - docs/GUIDE.md
dependencies: []
---

# Plan: Nixi doesn't keep passwords, keys or card numbers (#279)

No coders: the manager does all steps in one session, in order. Line numbers are commit aa14549.

## Approved decisions

1. **One check, at both doors.** `secret_note()` is asked first, before the app lookup, the bridge or any write: at the `add` of
   `/api/memory` (`app/server.py:14827`), with the app name and the text together, and at the `add` of `/api/projects` (14660), with the
   name and the folder, because "remember my X project is in Y" goes there. **`/remember` always goes to memory**, also when it
   ends in a question mark.
2. **The answer:** status 400 and "I don't keep passwords, keys or card numbers. A password manager is the place for those."
   Nothing you said is repeated, stored, logged or sent on.
3. **What counts:** the existing key and token patterns; the existing 40-character rule, but not inside a file path or web address;
   card numbers that pass the card checksum, also with an expiry date after them; phrases that give a password, passphrase, passcode, PIN, CVV or door-type code. A place
   or a state is not a value: "my password is in Bitwarden" is saved.
4. **The page:** in direct mode the Memory panel shows the error and keeps your text, as in Nixi mode.
5. **Not changed:** `SECRET_SHAPES`, `EXPLICIT_SECRET`, `SECRET_LINE`, `PLAIN`, `scrub_secrets()` and everything that uses them; notes
   already saved; what the agent learns by itself in Nixi mode; ordinary questions. Phrases are English only.

Rejected: saving the note with the secret blanked out; adding the phrases to the shared list; a second check in `mem_add()`; asking
"are you sure?"; refusing every note with the word "password".

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 A note that holds a password, a PIN, a card number, an access key or a token is not saved, whichever way it is given | `tests/test_memory_bridge.py` `test_secrets_are_refused` | pre-merge |
| O2 Nixi says that he doesn't keep secrets, without repeating the secret | the exact answer in the same test; `tests/remember_fit.mjs` part 14 | pre-merge |
| O3 Ordinary notes are saved as today, also when they mention the word | `tests/test_memory_bridge.py` `test_ordinary_notes_are_kept`, and the existing memory tests | pre-merge |

## Steps

1. `app/server.py` (after `scrub_secrets()`, 9095-9106; at the top of `if op == "add":`, 14831; and in `/api/projects`, 14661) and
   `tests/test_memory_bridge.py`. Tests first.
   - `test_secrets_are_refused`: each note below, in Nixi mode and in direct mode, plain and with `app="GIMP"`. The answer is exactly the
     refusal with status 400. `mem_load()` is empty, `BRIDGE.start` and `ask_ack` are not called, and the lock is free. The bridge
     answers `self.ack` and `self.apps()` knows GIMP, so that without the check each note would be taken.
     - `my door PIN is 4821`
     - `my PIN is four eight two one`
     - `the PIN for my bank card is 4821`
     - `my password is hunter2`
     - `the wifi password is correct horse battery`
     - `password: hunter2`
     - `my wifi password hunter2`
     - `the password for the router is admin`
     - `my passcode is 112233`
     - `the alarm code is 9911`
     - `hunter2 is my password`
     - `4821 is my card PIN`
     - `4821 is the PIN for the garage`
     - `my Visa is 4111 1111 1111 1111`
     - `card 4111-1111-1111-1111 expires in May`
     - `amex 378282246310005`
     - `my key is sk-abcdefghijklmnop1234`
     - `token=abc123`
     - `https://user:pw@example.com/x`
     - `https://example.com/a?token=abc`
     - `ghp_abcdefghijklmnopqrstuvwxyz0123`
     - `the CVV is 123`
     - `my key is aB3aB3aB3aB3aB3aB3aB3aB3aB3aB3aB3aB3aB3aB3aB3`
     - `AKIAIOSFODNN7EXAMPLE`
     - `my passphrase was open sesame`
     - `my card is 4111 1111 1111 1111 05/30`
     - `4111 1111 1111 1111 05 30 123`
     - `my password is not-a-real-one`
     - `my PIN was changed to 4821`
     - `my PIN's 4821`
     - `my password's hunter2`
     - `my password is: hunter2`
     - `my PIN = 4821`
     - `the code for the front door is 4821`
     - `the code to my safe is 4821`
     - `use 4821 as my PIN`
     - `my pin code is 48 21`
     - `my pin-code: 4821`
     - `the passwords are hunter2 and hunter3`
     - `my password is now hunter2`
     - `my password was reset to hunter2`
     - `my PIN 4821 project /tmp`
     - `my login is bob and my password is hunter2`
     - `my PIN number is 4821`
     - `The alarm code's 9911`
     - `my CVC is 123`
     - `my Mastercard is 5555-5555-5555-4444`
   - `test_secret_app_name_is_refused_before_the_lookup`: `app="my PIN is 4821"`, text "to call mum": the refusal, and `app_scope()` is not
     called.
   - `test_secret_project_name_is_refused`: in direct mode, `/api/projects` add with the name "my PIN 4821" and an existing folder:
     status 400 with the refusal, and `quick.add_project` is not called. "my blog" is added as before. `post()` gets an optional path.
   - `test_ordinary_notes_are_kept`: each note below, in direct mode, is saved word for word; in Nixi mode it is sent to the bridge.
     - `my password manager is Bitwarden`
     - `the PIN pad is next to the door`
     - `Bitwarden is my password manager`
     - `my password is in Bitwarden`
     - `my password is stored in 1Password`
     - `I pin tabs in Firefox`
     - `pin the terminal on workspace 2`
     - `my sister's birthday is 12 May 1984`
     - `my phone number is +47 912 34 567`
     - `the meeting is at 10:30 on 2026-12-30`
     - `my notes are in ~/Documents/work/customers/northern-region/2026/meeting-notes`
     - `the board is at https://example.com/projects/platform-engineering/boards/quarterly-planning-2026`
     - `the repo is github.com/example-organisation/platform-engineering-handbook-and-notes`
     - `the fix is commit 0123456789abcdef0123456789abcdef01234567`
     - `I use tabs not spaces`
     - `my blog is in ~/code/blog`
     - `the order number is 1234567890123`
     - `the ISBN is 9780306406157`
     - `IMEI 490154203237518`
     - `door code changes in May`
     - `the zip code is 0150`
     - `the area code is 212`
     - `my badge is at the front desk`
     - `the code is blue horse`
     - `I like passing the time with chess`
     - `tokens are cheaper at night`
     - `the password is due in May`
     - `my password is out of date`
     - `my password is locked`
     - `my notes are in ./examples/long-demonstration-folder-with-a-descriptive-filename`
     - `my password is not in the vault yet`
     - `I pin 3 tabs in Firefox`
     - `the pin is bent`
     - `my lapel pin is from Oslo`
     - `my passwords are in Bitwarden`
     - `my password was changed in May`
     - `the password's in Bitwarden`
     - `the alarm code is on the fridge`
     - `my PIN is stored in 1Password`
     - `I like the colour code for the charts`
     - `my order is 4111 2222 3333 4445`
     - `my bank account ends in 4821`
     - `the bowling pin is by the door`
     - `my standup is at 9 and lunch is at 12`
     - `use tabs as my default indentation`
     - `Anna's flight is SK 4821 on 12 May`
     - `the code review is due on Friday`
   - `test_long_notes_are_quick`: `"1" * 4000`, `"a/" * 2000`, `"1 " * 2000` and `"password for " + "a " * 2000` take under a second
     together.
   - Red run: without the check, every secret note is answered as saved or sent to the bridge.
   - Code:

     ```python
     NO_SECRETS = "I don't keep passwords, keys or card numbers. A password manager is the place for those."
     _PASS = r"(?:pass[ -]?(?:word|phrase|code)s?|(?:door|gate|alarm|entry|access|security|safe|lock|unlock) codes?|codes? (?:for|to) (?:the|my|our) (?:\w+ )?(?:door|gate|alarm|safe|lock))"
     _PIN = r"(?:pin(?:[ -]?(?:code|number))?|cv[vc]2?)"
     _NUMBER = r"(?:\S*\d|(?:zero|one|two|three|four|five|six|seven|eight|nine)\b)"
     _WHOSE = r"(?: (?:for|to|of|on|at) [^.,;:]{1,60}?)?(?: (?:is|was|are)|['’]s)[ :]+(?:now )?"      # "… for my bank is"
     _NOT_A_VALUE = (r"(?!(?:not|in|on|at|under|behind|with|inside|kept|stored|saved|written|managed|handled|due|expired|too|out|locked"
                     r"|lost|missing|wrong|weak|strong|required|needed|(?:changed|reset)(?! to))(?:[\s.,;!]|$))")
     _NOTE_SECRET = re.compile("|".join((
         rf"\b{_PASS}{_WHOSE}{_NOT_A_VALUE}\S", rf"\b{_PASS}[ :=]+(?=\S*\d)\S",
         rf"\b{_PIN}{_WHOSE}(?:(?:changed|reset|set) to )?{_NUMBER}", rf"\b{_PIN}[ :=]+\d[ -]?\d[ -]?\d",
         rf"\S (?:is|as) (?:my|our|the|his|her|their) (?:\S+ ){{0,3}}?{_PASS}(?=$|[.,;!]| (?:for|to|of|on|at)\b)",
         rf"(?<!\S){_NUMBER} (?:is|as) (?:my|our|the|his|her|their) (?:\S+ ){{0,3}}?{_PIN}(?=$|[.,;!]| (?:for|to|of|on|at)\b)")), re.I)
     _DIGITS = re.compile(r"\d+(?:[ -]{1,3}\d+)*")
     _CARD_KIND = re.compile(r"4\d{12}(?:\d{3}){0,2}|5\d{15}|2[2-7]\d{14}|3[47]\d{13}|3[0689]\d{12}|35\d{14}|6\d{15,18}")
     _PLACE = re.compile(r"(?<!\S)(?:(?:~|\.{1,2})?/|\w+://|[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}/)\S*", re.I)


     def _card(text):
         """A number that starts like a payment card and passes the Luhn check, also with an expiry or CVV after it."""
         for run in _DIGITS.findall(text):
             groups = re.split(r"[ -]+", run)
             for i in range(len(groups)):
                 n = ""
                 for g in groups[i:i + 19]:
                     n += g
                     if len(n) > 19:
                         break
                     d = [int(c) for c in reversed(n)]
                     if _CARD_KIND.fullmatch(n) and sum(d[::2] + [sum(divmod(2 * x, 10)) for x in d[1::2]]) % 10 == 0:
                         return True
         return False


     def secret_note(text):
         """Does a note to remember hold a password, PIN, card number, key or token? Shapes and phrases only: it misses some (#279)."""
         text = " ".join(text.split())
         return bool(EXPLICIT_SECRET.search(text) or _NOTE_SECRET.search(text) or _card(text)
                     or re.search(SECRET_SHAPES[-1][0], PLAIN.sub(" ", _PLACE.sub(" ", text))))
     ```

     and at the doors, as the first lines of each `add`:

     ```python
     if secret_note(f"{b.get('app') or ''} {b.get('text', '')}"):              # /api/memory
     if secret_note(f"{b.get('name') or ''} {b.get('path') or ''}"):           # /api/projects
         return self._json({"added": False, "error": NO_SECRETS}, 400)
     ```

   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_memory_bridge.py test_diagnostics_scrub.py`.
   Deps: none
   Traps: tests that patch `BRIDGE` check `ST.lock`. Test strings that look like keys are plainly fake, so that GitHub's secret
   scanning does not stop the push. Do not edit the shared patterns.
   Skills: none

2. `app/static/index.html:5683-5692` (the panel), `5429` and `6947` (`/remember`), and `tests/remember_fit.mjs` (new part 14). Tests first.
   - In both modes, with the server's refusal: the panel shows the sentence, the box keeps the text, no list request, face "sad".
     Said aloud in both modes: the sentence is spoken, and nothing goes to `/api/ask`.
   - `/remember my password is hunter2?`, in both modes: one `/api/memory` add, nothing to `/api/ask`. The spoken question "Remember what I
     use?" still goes to the agent (part 4).
   - "Remember my PIN 4821 project is in /tmp" in direct mode, with `/api/projects` refusing: the refusal is spoken, nothing goes to
     `/api/ask`.
   - Red run: in direct mode the panel rebuilds itself over the refusal and shows no message, and `/remember …?` goes to `/api/ask`. The
     project case passes before the change too, because the refusal is stubbed; it guards the page's fall-through.
   - Code: the direct-mode panel (5628-5631) gets the same `#memStatus` line under its box, which only Nixi mode's has today. Then one
     road for both modes: disable the button, post, read the answer. In direct mode, an answer without an error
     reopens the panel as today; anything else takes the branch Nixi mode already has.
     The slash command passes `note:true`, and `send()` then never treats the text as a question.

   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_remember_fit.py`.
   Deps: 1
   Traps: the existing direct-mode case (part 9) must still refresh the list. A duplicate in direct mode answers `added: null` without an
   error and is not a failure.
   Skills: none

3. `docs/GUIDE.md`, after "Notes that mention WhatsApp are refused." (108): what is refused, for general and app notes; that it
   goes by shapes and English phrases and misses some; that notes already saved are not checked; to look through them in the
   Memory panel and delete one.
   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_docs_names.py`, and
   `grep -c 'Passwords, PINs, card numbers' docs/GUIDE.md` prints 1.
   Deps: 1, 2
   Traps: in Nixi mode general facts live in Nixi's learned facts, not in the Memory panel. Promise no more than the check does.
   Skills: none

## Tests

- The full suite in parts that run at the same time, without the three slow character files: all pass.
- The page changes, so the three slow character files run too, here or in CI, before the merge.

## Rollback

Revert the commits. No setting or file format changes.

The repository is public: push the branch only when all steps are done and green. The PR says `Closes #279`.

## Deviations

All from Codex's diff review; the approved decisions stand.

- Step 1: the code differs from the block above. `secret_note()` takes the fields, and reads each one alone and all together, so that a
  folder or an app name cannot hide a match. A question mark ends a phrase, spoken digits count right after "PIN", JCB and Diners
  cards may have up to 19 digits, and quoted and relative paths are paths. The tables grew to 55 and 51 notes.
- Step 2: `/remember` posts straight to `/api/memory` instead of being read as speech. So `/remember my blog project is in …` is now a
  note, not a project, and `/remember` alone shows how to use it. A project name refused as a secret is answered at once, because
  "note my PIN 4821 project is in /tmp" would not have reached `/api/memory`.

## Evidence

- 1 red: `run_tests.py test_memory_bridge.py` before the check → FAILED (failures=190, errors=1): all 188 secret cases were taken (47 notes, both modes, plain and for an app), and so were the app name and the project name
- 1: `run_tests.py test_memory_bridge.py test_diagnostics_scrub.py` → 2/2 files passed
- 2 red: `run_tests.py test_remember_fit.py` with the old page → 0/1 files passed: "/remember my password is hunter2?" went to /api/ask in both modes, and the direct-mode panel winked and dropped the draft
- 2: `run_tests.py test_remember_fit.py` → 1/1 files passed
- 3: `run_tests.py test_docs_names.py` → 1/1 files passed
- 3: `grep -c 'Passwords, PINs, card numbers' docs/GUIDE.md` → 1
- O1: `run_tests.py test_memory_bridge.py` (`test_secrets_are_refused`, the app name and project name cases) → 1/1 files passed
- O2: `run_tests.py test_memory_bridge.py test_remember_fit.py` (the exact answer; part 14) → 2/2 files passed
- O3: `run_tests.py test_memory_bridge.py` (`test_ordinary_notes_are_kept` and the earlier tests) → 1/1 files passed
- 1 red: `run_tests.py test_memory_bridge.py test_remember_fit.py` with the final tests and the code before the review fixes → 0/2 files passed: 25 cases in the first, 5 in the second
- 1: the full suite without the three slow character files, on 8705cb3 merged with main → 148/159 files passed; 10 of the others failed because the new `_place()` replaced an existing function of that name, fixed in 5c7a6d8; `run_tests.py` on those 10 → 10/10 files passed
- 1: `run_tests.py test_mirror_fit.py` → fails now and then ("AM and #cue yield while a mirror mark shows"), also on 72718ae, which has none of this change

## Review triage

Codex, plan review, 2026-12-30 (model not reported): NOT READY, 5 findings.

- codex-plan r1: 5 findings
- codex-plan r1 F1 [blocker] "remember my PIN 4821 project is in /tmp" is saved as a project name and never reaches the check => fixed (spec/2026-12-30-279-no-secrets-in-memory.md)
- codex-plan r1 F2 "/remember my password is …?" is taken for a question and sent to the agent => fixed (spec/2026-12-30-279-no-secrets-in-memory.md)
- codex-plan r1 F3 a card number followed by its expiry date is saved => fixed (plan/2026-12-30-279-no-secrets-in-memory.md)
- codex-plan r1 F4 "not-a-real-password" is allowed; "out of date", "locked" and "./" paths are refused => fixed (plan/2026-12-30-279-no-secrets-in-memory.md)
- codex-plan r1 F5 no test puts the secret only in the app name => fixed (plan/2026-12-30-279-no-secrets-in-memory.md)

It also noted that the red run was described too broadly and that speed was not checked. Both are corrected: the first version of the
patterns took 12 seconds on an unbroken 40,000-character word, this one takes milliseconds on 4,000.

Codex, diff review, 2026-12-30 (model not reported): NOT READY, 8 findings. All were right.

- codex-diff r1: 8 findings
- codex-diff r1 F1 "note my PIN 4821 project is in /tmp" goes on to the agent after the refusal => fixed (8705cb3)
- codex-diff r1 F2 /remember is still read as speech: a project phrase makes a project, a very short note reaches the agent => fixed (8705cb3)
- codex-diff r1 F3 a folder or app name after "4821 is my PIN" hides the match => fixed (8705cb3)
- codex-diff r1 F4 JCB cards longer than 16 digits are saved => fixed (8705cb3)
- codex-diff r1 F5 "4821 is my PIN?" is saved => fixed (8705cb3)
- codex-diff r1 F6 "my PIN four eight two one" is saved => fixed (8705cb3)
- codex-diff r1 F7 long relative and quoted paths are refused => fixed (8705cb3)
- codex-diff r1 F8 the project test never sends a folder => fixed (8705cb3)
