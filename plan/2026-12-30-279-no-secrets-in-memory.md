---
status: draft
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

1. **One check at the one door.** Every note arrives at the `add` operation of `/api/memory` (`app/server.py:14827`), whichever way
   it was given. `secret_note()` is asked there first, before the app lookup, the bridge or any write. It gets the app name and
   the text together.
2. **The answer:** status 400 and "I don't keep passwords, keys or card numbers. A password manager is the place for those."
   Nothing you said is repeated, stored, logged or sent on.
3. **What counts:** the existing key and token patterns; the existing 40-character rule, but not inside a file path or web address;
   card numbers that pass the card checksum; phrases that give a password, passphrase, passcode, PIN, CVV or door-type code. A place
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

1. `app/server.py` (after `scrub_secrets()`, 9095-9106, and at the top of `if op == "add":`, 14831) and `tests/test_memory_bridge.py`.
   Tests first.
   - `test_secrets_are_refused`: each note below, in Nixi mode and in direct mode, plain and with `app="GIMP"`. The answer is exactly the
     refusal with status 400. `mem_load()` is empty, `MEM_PATH` does not exist, `BRIDGE.start` and `ask_ack` are not called, and
     the lock is free.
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
   - `test_ordinary_notes_are_kept`: each note below, in direct mode, is saved word for word; in Nixi mode it reaches the bridge.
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
   - Red run: every secret note is saved.
   - Code:

     ```python
     NO_SECRETS = "I don't keep passwords, keys or card numbers. A password manager is the place for those."
     _SECRET_WORD = r"(?:pass(?:word|phrase|code)|pin(?: (?:code|number))?|cv[vc]2?|(?:door|gate|alarm|entry|access|security|safe|lock|unlock) code)"
     _NOTE_SECRET = re.compile(
         rf"\b{_SECRET_WORD}(?:\s+(?:for|to|of|on|at)\s+[^.,;:]{{1,60}}?)?\s+(?:is|was|are)\s+"
         r"(?!(?:not|in|on|at|under|behind|with|inside|kept|stored|saved|written|managed|handled|due|changed|expired|too)\b)\S"
         rf"|\b{_SECRET_WORD}\b[\s:=]+(?=\S*\d)\S"
         rf"|\S\s+is\s+(?:my|our|the|his|her|their)\s+(?:\S+\s+){{0,3}}?{_SECRET_WORD}(?=$|[.,;!]|\s+(?:for|to|of|on|at)\b)", re.I)
     _CARD = re.compile(r"(?<![\d.])\d(?:[ -]?\d){12,18}(?![\d.]?\d)")
     _CARD_KIND = re.compile(r"4\d{12}(?:\d{3}){0,2}|5\d{15}|2[2-7]\d{14}|3[47]\d{13}|3[0689]\d{12}|35\d{14}|6\d{15,18}")
     _PLACE = re.compile(r"(?<!\S)(?:~?/|\w+://|[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}/)\S*", re.I)


     def _card(n):
         """Starts like a payment card and passes the Luhn check."""
         d = [int(c) for c in reversed(n)]
         return bool(_CARD_KIND.fullmatch(n)) and sum(d[::2] + [sum(divmod(2 * x, 10)) for x in d[1::2]]) % 10 == 0


     def secret_note(text):
         """Does a note to remember hold a password, PIN, card number, key or token? Shapes and phrases only: it misses some (#279)."""
         if EXPLICIT_SECRET.search(text) or _NOTE_SECRET.search(text):
             return True
         if any(_card(re.sub(r"[ -]", "", m[0])) for m in _CARD.finditer(text)):
             return True
         return bool(re.search(SECRET_SHAPES[-1][0], PLAIN.sub(" ", _PLACE.sub(" ", text))))
     ```

     and at the door, as the first lines of `if op == "add":`

     ```python
     if secret_note(f"{b.get('app') or ''} {b.get('text', '')}"):
         return self._json({"added": False, "error": NO_SECRETS}, 400)
     ```

   → verify by `nix develop .#ci -c python3 -B .github/ci/run_tests.py test_memory_bridge.py test_diagnostics_scrub.py`.
   Deps: none
   Traps: tests that patch `BRIDGE` check `ST.lock`. Test strings that look like keys must be made at run time or be plainly fake, so
   that GitHub's secret scanning does not stop the push. Do not edit the shared patterns.
   Skills: none

2. `app/static/index.html:5683-5692` and `tests/remember_fit.mjs` (new part 14): the panel. Tests first.
   - In both modes, with the server's refusal: the panel shows the sentence, the box keeps the text, no list request, face "sad".
     Said aloud in both modes: the sentence is spoken, and nothing goes to `/api/ask`.
   - Red run: in direct mode the panel closes over the refusal and shows no message.
   - Code: the direct-mode panel (5628-5631) gets the same `#memStatus` line under its box, which only Nixi mode's has today. Then one
     road for both modes: disable the button, post, read the answer. In direct mode, an answer without an error
     reopens the panel as today; anything else takes the branch Nixi mode already has.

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

None yet.

## Evidence

None yet.

## Review triage

None yet.
