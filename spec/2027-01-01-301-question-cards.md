---
status: approved
issue: 301
intent: intent/2027-01-01-301-question-cards.md
---

# Spec: the cards that ask you something, in the shared look

## Design

1. **Three parts from `nixi.css`, nothing new.** The card gets `nw ask` (the password card `nw danger`). In it stand the plate, the room with the question, who asks and the command, and the sill with the hint and the buttons.
2. **The plate says "Nixi asks"** on the command and picture cards and "sudo password" on the password card. Who is behind it stays in full in the room: a plate can shorten a name, and this line can carry "may reach beyond this computer".
3. **The command** is `nw-code` and scrolls by itself, as today. The room doesn't scroll, so there is never a scroll box in a scroll box.
4. **Buttons** are `nw-b`. Yes, Allow, Show me and Done are filled with the accent and have dark text; the others are plain. The green goes: the window has one accent, and the word says what it does. Order, size (at least today's) and place stay.
5. **The plugin question** in Settings is the same window without a plate, since the heading above it says where it belongs.
6. **Nothing in the script changes**, except that `plugConsent()` puts its parts into a room and a sill. Ids, `data-` names, texts, the half second in which the buttons wake up, and the focus stay.
7. The moving in and out keeps its two lines, with the shared curve and times.

## Alternatives rejected

- **Only new colours.** Then these five cards would be the only ones that aren't windows.
- **The agent's name on the plate.** It would have to be cut, and the line can carry a warning.
- **Green for yes.** A second accent, and the colour would suggest that yes is the safe answer.

## Risks

- A card gets about 30 pixels taller. The window grows with it (`fitCard()`, `consentFit()`); a long command on a small screen still has to show its buttons.
- A wrong rule could cover a button. The tests click with a real pointer.

## Verification

- O1: `test_style.py`, the gallery and the pictures before and after.
- O2: `test_style_fit.py`: contrast, cut-off text and covered controls, both themes, with a long command and with long translated receivers.
- O3: the tests of these cards, unchanged; and the difference in the script is `plugConsent()` only.
