---
status: approved
issue: 279
intent: intent/2026-12-30-279-no-secrets-in-memory.md
---

# Spec: Nixi doesn't keep passwords, keys or card numbers (#279)

## Design

**One check at the one door.** Every note arrives at the `add` operation of `/api/memory` (`app/server.py:14827`): said, typed,
from the Memory panel, for one app, in Nixi mode and in direct mode. A new `secret_note(text)` is asked there first, before the
app is looked up, the bridge is started or anything is written. It gets the app name and the text together. On a yes the
answer is an error, "I don't keep passwords, keys or card numbers. A password manager is the place for those.", and nothing else
happens.

`secret_note()` says yes to any of these:

| What | How | Example refused |
|---|---|---|
| Keys, tokens, logins in a link | the existing `EXPLICIT_SECRET` patterns, unchanged | `sk-…`, `token=…`, `https://user:pw@…` |
| Any other long key | the existing 40-character rule with its existing exceptions (commit IDs, Nix paths), and not inside a file path or web address | a 45-character key |
| A card number | 13 to 19 digits that start like a card and pass the card checksum | "my Visa is 4111 1111 1111 1111" |
| A phrase that gives a secret | password, passphrase, passcode, PIN, CVV, or a door, gate, alarm, entry, access, security, safe, lock or unlock code, followed by "is" and a value, or directly by something with a digit; or the other way round | "the PIN for my card is 4821", "wifi password hunter2", "hunter2 is my password" |

A place or a state is not a value, so these are saved: "my password is in Bitwarden", "the password is due in May". So are "my
password manager is Bitwarden" and "the PIN pad is next to the door".

**The page.** What you say already shows the server's error and reads it out. In direct mode the Memory panel ignores the
answer today, so a refusal would look like a save. It will show the error next to the box and keep your text there, as Nixi mode
does.

**The guide** says what is refused, that it recognises shapes and phrases and will miss some, that existing notes are not
checked, and how to look through them and delete one.

Unchanged: the existing patterns and everything that uses them, notes already saved, what the agent itself learns in Nixi mode,
and ordinary questions.

## Alternatives rejected

- **Save the note with the secret blanked out.** A note that reads "my PIN is <secret>" is useless, and you would think it was kept.
- **Add the phrases to the shared list.** Session summaries, notifications and diagnostics use it, and they would change too.
- **Check in `mem_add()` as well.** Its only caller is this door, and Nixi mode doesn't pass through it.
- **Ask "are you sure?".** One more step for something that should not be there.
- **Refuse any note with the word "password".** It would refuse "my password manager is Bitwarden".

## Risks

- **Some secrets get through:** "the code is blue horse", a password described in other words, or phrases in Norwegian or Polish. A
  key inside a web address path is also saved, because long links must work. The guide says so.
- **Some ordinary notes are refused:** "my password is a pain to type". You can say it another way. Nothing is lost, because the
  answer says it was not saved.
- **The words are still on the screen** in the caption of what you said, as for everything you say, until the next one.

## Verification

- O1: a table of 25 secret notes at the real `/api/memory` door, in Nixi mode and direct mode, said as a plain note and as a
  note for one app: refused, `memory.json` unchanged, and the bridge never started. It must fail before the change.
- O2: the answer is exactly the sentence above, so it holds nothing you said. In the page test (`tests/remember_fit.mjs`) the
  Memory panel shows it in both modes, and the box keeps the text.
- O3: a table of 27 ordinary notes, among them long paths, long links, a commit ID, an IMEI and an ISBN: all saved. `tests/test_diagnostics_scrub.py`
  and the existing memory tests pass unchanged.

The rules were tried outside Nixi on both tables: all 25 refused, all 27 allowed, and no input made them slow.
