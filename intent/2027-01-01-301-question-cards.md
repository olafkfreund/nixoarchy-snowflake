---
status: approved
issue: 301
author: olafkfreund
---

# Intent: the cards that ask you something, in the shared look

## Problem

Windows, message cards and small pieces have one look now. The cards that ask for a decision don't: approving a command, letting an agent use the screen, sending pictures, signing in, the sudo password and a plugin that wants to run a
program. Each has colours of its own, and in a light desktop theme their grey lines can't be read, on exactly the cards where reading matters most.

## Proposed outcome

- **O1.** Every card that asks for a decision is drawn as Nixi's window: amber when he asks, the danger colour for the password.
- **O2.** All of their text can be read, in a dark and in a light theme, with long commands and in three languages.
- **O3.** What a click, a key or a spoken word does on them is exactly what it was.

## Affected users and systems

`app/static/index.html` and the style folder. Nothing on the server.

## Constraints

- No text is removed, shortened or moved out of sight.
- No other surface changes in the same pull request (style policy, rule 5).

## Open questions

None.
