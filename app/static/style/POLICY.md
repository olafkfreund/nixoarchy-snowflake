# Style policy

Short on purpose. [README.md](README.md) explains it, and `check.py` and the page test enforce what a machine can see.

**Must**

1. Use `nixi.css` for every colour, shadow, corner, text size and curve. Need a new one? Add a name there, with a reason in the pull request.
2. Use the window for everything that opens beside Nixi: a scene, a card or a question. Start from `template.html`.
3. Say whose window it is on the plate. Give a value its unit, its source and the time it was read.
4. Use one accent in a window. Amber means Nixi asks for something, and the danger colour means something can be lost.
5. Say in words what a colour says.
6. Keep text at 4.5 to 1 against what is behind it, in a dark and in a light theme.
7. Let long and translated text wrap or scroll. A label may be shortened, a number never.
8. Show where the keyboard is, and give every button a name.
9. Move nothing with reduced motion; a short fade is fine. Drawing loops stop too.
10. Show waiting, empty, failed and unreachable as four different states.
11. Add the surface to `gallery.mjs` and `surfaces.md`, and look at the before and after pictures.

**Must not**

1. No new look for one feature: no paper, wood, neon or glass.
2. No raw colours in rules, in `style="..."` or in the template.
3. No text cut off without a way to read the rest.
4. No motion that repeats while nothing happens.
5. No change to an approval, consent or password card in the same pull request as another surface.

**Exceptions**

- Nixi himself, his things and the surfaces marked "Own look" in [surfaces.md](surfaces.md).
- A single raw value that must stay: an entry under `exceptions` in `baseline.json`, with the surface, kind, value and a reason.
- The old values counted in `baseline.json`. They may only become fewer.
