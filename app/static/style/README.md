# How Nixi looks

Read this before you draw or change anything that people see. [POLICY.md](POLICY.md) is the short list of rules.

**A lit window at night.** Something comes to you from elsewhere: another machine, your calendar, an agent. It opens in a small dark window beside Nixi, with a name on it and light from above.

![A scene, a card and a question](example.png)

## The parts

| Part | Class | What it is for |
|---|---|---|
| Frame | `nw` | Dark, round corners, one soft shadow, a thin line in the accent colour |
| Plate | `nw-plate` | Whose window it is |
| Room | `nw-room` | The one thing to look at, lit from above |
| Sill | `nw-sill` | Words, where they come from, and the buttons |

In the room: `nw-big` for one large line, `nw-r` for rows, `nw-n` for a number in a ring, `nw-code` for a command, `nw-m` for a meter. Buttons are `nw-b`, and the one that matters is `nw-b p`.

## Which shape

- **Scene** (`nw scene`): somebody or something to look at, with one sentence on the sill. A character may lean out of the frame once.
- **Card** (`nw`): rows, readings, messages or commands. This is the usual one.
- **Question** (`nw ask`, or `nw danger`): Nixi needs an answer. The plate says who asks and the button says what will happen.
- **Small shape** (`.nw-s`, or `data-nw-s` where the page replaces the class): a chip, a tab, a notice or a button beside him. The same colours and corners, without a room. `.nw-s.ask` is amber.
- **Panel**: Settings, History and Notes. They follow the desktop theme with `--panel`, `--text` and `--dim`, and use the same sizes and corners.

Windows are dark on a light desktop too. So there is one set of colours to read, and the light in the room works.

## Colours, sizes and motion

They are at the top of [nixi.css](nixi.css), and only there. The page loads that file.

- The accent is `--nw-acc`. The page takes it from the desktop theme and makes it light enough. If a window has its own, pass it through `nwAcc()`.
- Text is `--fs-s`, `--fs`, `--fs-h`, `--fs-l` or `--fs-xl`.
- A window opens in `--dur-in` with `--spring` and closes faster, in `--dur-out`. Only position and opacity move.

## Add or change a surface

1. Copy the shape you need from [template.html](template.html).
2. Put it on the page with names from `nixi.css` only.
3. Add it to `gallery.mjs` under its own name, with made-up data. Add a second one with long text (`name__long`). While `main` doesn't have it, mark it `new: true`.
4. Add its row to [surfaces.md](surfaces.md). With the verdict "Fits", the page test checks it.
5. Run the checks and look at the pictures.

```bash
python3 app/static/style/check.py
nix develop .#ci -c python3 -B .github/ci/run_tests.py test_style.py test_style_fit.py
nix develop .#ci -c python3 -B app/static/style/gallery.py /tmp/nixi-pictures
```

The last command writes `/tmp/nixi-pictures/index.html`, with `main` and your branch side by side. CI makes the same pictures for every pull request: open the run and download `style-pictures`. If you removed old values, run `check.py --update` and commit `baseline.json`.

A machine can't see everything. Look at the pictures and ask: is it clear whose window this is? Is there one thing to look at first? Does a warning get attention, and does everything else stay calm?

This folder ships with Nixi. Keep it small, and never put real data in it.

## Cards from plugins

A plugin sends words and numbers, and the page draws them. So they get this look by themselves, and a plugin can't set its own.
