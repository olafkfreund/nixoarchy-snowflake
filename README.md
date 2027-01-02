<p align="center"><img src="app/static/icon.png" width="180" alt="Nixi"></p>

<h1 align="center">Nixi</h1>

<p align="center"><b>A snowflake desktop companion for nixarchy.</b><br>
Say “Hey Nixi” and the agent does the work, under nixi's rules.</p>

<p align="center"><img src="docs/media/clip.gif" width="600" alt="You ask Nixi to run the tests and push a fix. He works, asks if he may push, and a click on yes lets him. Then he asks to control the screen, a click on Allow lets him, and Super+Shift+Esc gives control back to you."></p>

<p align="center"><sub>Made-up names in the real window. <a href="docs/media/promo/promo.mp4">The film, 89 seconds with sound</a></sub></p>

<p align="center">
  <a href="#set-up-step-by-step"><b>Set up</b></a> &nbsp;·&nbsp;
  <a href="#what-stays-on-your-machine-and-what-doesnt"><b>Privacy</b></a> &nbsp;·&nbsp;
  <a href="docs/GETTING-STARTED.md"><b>Getting started</b></a> &nbsp;·&nbsp;
  <a href="docs/GUIDE.md"><b>Full guide</b></a> &nbsp;·&nbsp;
  <a href="#need-help"><b>Help</b></a>
</p>

## What it is

Nixi is a small snowflake with a face that floats on your desktop. You talk or type, and he hands your words to the [nixi](https://github.com/olafkfreund/nixi-nixarchy) bridge, which runs the agent.
Nixi's trust levels decide what the agent may do, not the companion. In **Guide** (the default) the agent explains and changes nothing. In **Mechanic** it may edit, and asks you first.

### Say this

Start with “Hey Nixi”, or type it.

| For | Say | Who does it |
|---|---|---|
| A task | “run the tests and push my fix” | the agent |
| An explanation | “how do I split a window?” | the agent |
| Your screen | “look at this window” | the agent, with a picture you allow |
| Stopping | “stop” | Nixi |
| Music | “next song” | Nixi |
| A timer | “timer 10 minutes” | Nixi |
| WhatsApp | “summarise my whatsapp with Sam” | Nixi |
| Your phone | “ring my phone” | Nixi |
| Your day | “what's next?” | Nixi |
| His memory | “remember that I prefer short answers” | Nixi |
| Another machine | “ask razer what the load is” | Nixi, and the Nixi over there |

With [Nixi visits](docs/GUIDE.md#nixi-visits), compare machine load, leave a build note or ask to hear when a machine returns.

WhatsApp, the phone, the calendar and other machines are off until you set them up. Every phrase and feature: [docs/SHOWCASE.md](docs/SHOWCASE.md)

## See him

<p align="center"><img src="docs/media/char-snowflake.png" width="120" alt="Snowflake"> <img src="docs/media/char-terminal.png" width="120" alt="Terminal"> <img src="docs/media/char-robot.png" width="120" alt="Robot"> <img src="docs/media/char-devil.png" width="120" alt="Devil"> <img src="docs/media/char-einstein.png" width="120" alt="Einstein"> <img src="docs/media/char-skull.png" width="120" alt="Skull"></p>

<p align="center"><img src="docs/media/char-moth.png" width="120" alt="Moth"> <img src="docs/media/char-deep-sea-diver.png" width="120" alt="Deep-Sea Diver"> <img src="docs/media/char-pocket-storm.png" width="120" alt="Pocket Storm"> <img src="docs/media/char-porcelain-ghost.png" width="120" alt="Porcelain Ghost"> <img src="docs/media/char-ember.png" width="120" alt="Ember"> <img src="docs/media/char-wax-seal.png" width="120" alt="Wax Seal"></p>

<p align="center"><sub>Twelve characters: Snowflake, Terminal, Robot, Devil, Einstein, Skull, Moth, Deep-Sea Diver, Pocket Storm, Porcelain Ghost, Ember and Wax Seal. Each can have its own voice. <a href="docs/GUIDE.md#characters-and-their-voices">Characters</a></sub></p>

<p align="center"><img src="docs/media/whatsapp.png" width="560" alt="Nixi beside a WhatsApp chat card with Reply, Send a file, Summarise and Suggest a reply"></p>

<p align="center"><sub>Your WhatsApp chats beside him. Every send is your click. <a href="docs/GUIDE.md#whatsapp">WhatsApp</a></sub></p>

<p align="center"><img src="docs/media/ringing.gif" width="300" alt="Nixi beside a retro handset that shakes while it rings with an incoming call from Ada Lovelace"> <img src="docs/media/message.png" width="260" alt="A message shown through him"></p>

<p align="center"><sub>An incoming call on the retro handset, and a message through him. <a href="docs/GUIDE.md#take-calls-on-nixi">Calls</a></sub></p>

![Nixi beside a failed CI run with its commit and age](docs/media/ci-watch.png)

An example failed run in CI Watch. [Set up CI Watch](docs/GUIDE.md#ci-watch).

## Before you start

Each line has a command that tells you if it is ready.

- [ ] **NixOS with Home Manager and flakes.** `nix config show experimental-features` lists `flakes`.
- [ ] **nixi, with an agent signed in.** `command -v nixi` prints a path. Ask the nixi card something: it must answer.
- [ ] **A microphone.** `wpctl status` lists your microphone under Audio → Sources.
- [ ] **Speakers or headphones.** `wpctl status` lists your speakers or headphones under Audio → Sinks.

Just want to look at him? `nix run github:olafkfreund/nixoarchy-snowflake` starts him without the bridge, so the agent is not connected.

## Set up, step by step

### 0. Get nixi working first

The companion has no agent of its own. Without nixi he cannot answer. On nixarchy, nixi is already on. Anywhere else, install it from [its README](https://github.com/olafkfreund/nixi-nixarchy#install).

**Do**

```bash
nixi --tui
```

**You should see** a terminal chat. Ask it a question and it answers.

**If not**, the agent is not signed in. Sign in to the agent first (Claude Code, for example), then try again. Nothing below works until this does.

### 1. Add the flake input

**Do** — in your flake:

```nix
{
  inputs.nixoarchy-snowflake.url = "github:olafkfreund/nixoarchy-snowflake";
}
```

**You should see** nothing yet. This only names where the companion comes from.

**If not**, and Nix says it cannot fetch the input, check your network and that the URL is spelled as above.

### 2. Turn it on

**Do** — in your Home Manager config:

```nix
{
  services.nixi.enable = true;
  services.nixi.companion = {
    enable = true;
    package = inputs.nixoarchy-snowflake.packages.${pkgs.stdenv.hostPlatform.system}.default;
  };
}
```

Home Manager needs `inputs` for this. If it is part of your NixOS config, pass it with `home-manager.extraSpecialArgs = { inherit inputs; };`.

**You should see** no error when you evaluate the config. `package` is needed: without it the module has no companion to install. The companion needs nixi itself, so `services.nixi.enable` is on too.

**If not**, and Nix says `services.nixi.companion` does not exist, nixi's Home Manager module is not imported. Add `imports = [ inputs.nixi.homeModules.default ];` (see nixi's README). If it says `inputs` is missing, add the `extraSpecialArgs` line above. If it says the companion needs nixi, set `services.nixi.enable = true;`.

### 3. Switch

**Do** — rebuild the way you always do. If Home Manager is part of your NixOS config:

```bash
sudo nixos-rebuild switch --flake .#<your-host>
```

If you run Home Manager on its own:

```bash
home-manager switch --flake .#<your-user>
```

Then check:

```bash
command -v nixi-companion
```

**You should see** a path from `command -v`.

**If not**, the switch failed before it finished. Read its last error. The most common one is `package` unset in step 2.

### 4. Start him, and keep him starting

The module also starts him at login and binds his keys. It writes them to `~/.config/hypr/nixi-companion-binds.lua` and never touches your own `bindings.lua` or `hyprland.lua` ([nixi#247](https://github.com/olafkfreund/nixi-nixarchy/issues/247)).

**Do** — the first start:

```bash
nixi-companion
```

**You should see** the snowflake in the bottom-right corner. The first start can take about 30 seconds. Drag it anywhere: it remembers the spot. Running `nixi-companion` again shows or hides it.

**Do** — make sure Hyprland loads the keys file:

- On nixarchy, it loads on its own once your nixarchy includes [nixarchy#2331](https://github.com/olafkfreund/nixarchy/issues/2331). On an older nixarchy, add this line to `~/.config/hypr/bindings.lua`; it is harmless to keep afterwards:

  ```lua
  pcall(require, "hypr.nixi-companion-binds")
  ```

- On plain Hyprland, add this line to `~/.config/hypr/hyprland.lua`:

  ```lua
  if package.searchpath("nixi-companion-binds", package.path) then require("nixi-companion-binds") end
  ```

The keys:

| Key | Does |
|---|---|
| Super+Alt+H | Show or hide him |
| Super+Alt+Shift+S | Listen |
| Ctrl+Alt+Space, held | Push-to-talk: listens while held, sends on release |
| Super+Shift+Esc | Stop his turn (ai-mirror's kill switch, when ai-mirror is on) |
| Super+Ctrl+Alt with `-` `=` `0` | Smaller, bigger, normal size |
| The same with Shift | Card text size |

To move a key or turn it off, set it in your Home Manager config. `null` turns one off:

```nix
{
  services.nixi.companion.keys = {
    toggle = "SUPER + N";
    pushToTalk = null;
  };
  services.nixi.companion.autostart = true;
}
```

All the options are in [nixi's README](https://github.com/olafkfreund/nixi-nixarchy#the-snowflake-companion-optional). Other desktops are in the Guide, under [Talking to it](docs/GUIDE.md#talking-to-it).

**You should see** him again after you log out and in, and Super+Alt+H shows or hides him.

**If not**, and the keys do nothing, check that the line above is in place and run `hyprctl configerrors`. If nothing appears, run `nixi-companion doctor`: its "window" part says if the window can start. Then read the log with `nixi-companion log`.

### 5. Type to him

**Do** — start typing (a box opens under him), then press Enter. Clicking him starts listening instead, which is step 6:

```text
What can you do?
```

**You should see** your words, then the agent's answer. The little terminal shows each step.

If he answers “Guide can't keep secrets from Codex”, your nixi agent is Codex, which Guide does not allow. Use Claude for Guide, or switch to Mechanic (step 10).

**If not**, and he never answers, the bridge cannot reach the agent, most often because the agent is not signed in. Go back to step 0. Then read `nixi-companion log`; it may name the cause, but not every bridge error lands there.

### 6. Let him hear you

<p align="center"><img src="docs/media/settings-voice.png" width="420" alt="The Voice tab in his settings: language, speech engine and his voice"></p>

**Do** — right-click him, choose settings, open the **Voice** tab and pick your mic under **Microphone**. Then:

```bash
nixi-companion doctor
```

**You should see** a bar for the loudest sound in 3 seconds, then `-> looks good`, then `heard:` with the words it understood.

**If not**, and it says `NO VOICE` or `very quiet`, it is the wrong mic, or a muted one. Pick another under **Microphone** and run it again.

> [!NOTE]
> Speakers on your desk can make him hear his own voice. An echo-cancelled source, if you have one, helps. Headphones always do. [Getting started](docs/GETTING-STARTED.md) has the details.

### 7. Say “Hey Nixi”

**Do** — in the **Voice** tab, check that **“Hey Nixi” wake word** is on (the setting is `wake_word`, on by default). Then say:

```text
Hey Nixi
```

**You should see** the ring light up and move with your voice. Then ask. Say “stop” to interrupt. The first time, the speech model downloads under `~/.cache`.

**If not**, he does not wake. Check step 6 first. Then click him, or use the listen key from step 4. Push-to-talk (**Ctrl+Alt+Space**) works once its two binds are in.

### 8. Give him a voice

**Do** — in the **Voice** tab, tap a voice under **His voice**. The `tts` setting is `auto` by default: Kokoro if installed, then piper, then espeak. Local voices need no account. ElevenLabs is optional, and is in the same tab.

**You should see** that voice speak when you tap it, and speak his replies while **Speak replies out loud** is on.

**If not**, and he is silent, check **Speak replies out loud** and that your speakers are the system output. A robotic voice means only espeak is available. A piper voice downloads the first time you use it.

### 9. Messages through him (optional)

**Do** — right-click him, choose settings, open the **Look** tab, and turn on **Desktop companion** and **Show notifications through him**.

**You should see** your notifications appear on him instead of in the shell's popups. A click opens them.

**If not**, and the shell's popups still show, your shell lacks nixarchy's notification patch (903). Without it, the popups stay as they are.

### 10. Choose how much he may do

**Do** — type this to him (or say it):

```text
/mechanic
```

`/guide` goes back. If you change the level in the nixi card instead, restart him so he reads it:

```bash
nixi-companion restart
```

**You should see** the new level in his settings, on the **Brain** tab ("set by nixi: type /mechanic or /guide"). Typing is instant. A change made in the card shows only after the restart.

**If not**, and the level is still the old one after a card change, run the restart again and check that nixi works on its own.

In Nixi mode, **Desktop agent** in settings has a switch per installed desktop agent (`ai-mirror`, Omarchy). It appears after your first message. Switching one on applies to your next conversation; switching Omarchy off takes effect as soon as it is saved (while Nixi is answering, the save is refused: switch it off again when the reply ends).

**Sign-ins.** When an agent reaches a sign-in page in its own desktop, a card asks you to sign in. Click **Show me**, type your password or code yourself, then click **Done**. You type secrets yourself, and Nixi does not see them: the check after **Done** skips password and other secret fields, and keeps nothing it reads. Your own show and hide (the card, the menu, "show me what you're doing") need no grant and give the agent nothing. The agent's own show and hide need your `foreground` grant. Each sign-in asks once. What this covers, and what it does not, is in [SECURITY.md](SECURITY.md#sign-ins-and-the-agent-desktop).

## What stays on your machine, and what doesn't

**Stays on your machine**

- Speech-to-text: the words you say are turned into text here.
- The local voices (Kokoro, piper, espeak).
- Notification text. He never logs it, writes it to disk, or gives it to the agent, unless ElevenLabs speaks it (below).
- Whether you are at the desk. It comes from keyboard and mouse idle and the screen lock, never from the camera.

**Leaves your machine**

- What you ask goes to the agent's provider, through nixi.
- A webcam picture, only when you ask him to look, or while camera live view is on. It is deleted from this machine as soon as it is sent. The camera is off by default.
- Before the first picture leaves, a card names each company that will receive it (Anthropic, OpenAI, or the provider of the agent you set). Nothing is captured until you click **Yes**; a spoken "yes" does not count. No, or no answer within 60 seconds, means nothing is sent. He asks again only when the receivers change.
- Settings → Voice → **Who receives what** shows the receivers and the date of your yes. **Take it back** deletes the yes and the screenshots kept on this machine; the next picture asks again. Sending a screenshot or your clipboard to your own phone is not asked about.
- The card is a disclosure you answer, not a wall against a hostile agent. More in the guide: [Who receives what](docs/GUIDE.md#who-receives-what).
- The text he speaks goes to ElevenLabs when you switch ElevenLabs on. That includes what he says about notifications, such as “New mail from …” or a subject you chose to hear. It is off by default.

**When you share a report**

- `nixi-companion diagnostics` and Settings → More → **Copy diagnostics** replace API keys, auth header values, passwords, signed URL values and JWTs with `<secret>`. Git commit ids and Nix store paths stay readable. Read it before you paste it: a secret in an unknown shape can get through.

## Next

- [Getting started](docs/GETTING-STARTED.md): the first day, one choice at a time.
- [Guide](docs/GUIDE.md): every setting and command.
- [Working in this repo as an agent](AGENTS.md): make your own plugin, or change Nixi himself.
- [Make and share a plugin](skills/nixi-plugin/SKILL.md): walkthrough, reference and starter template.
- [Take calls on Nixi](docs/GUIDE.md#take-calls-on-nixi): answer or reject phone calls from a retro handset next to him, with call audio on the computer over Bluetooth or on the phone through Flux.
- [Quiet in meetings and calls](docs/GUIDE.md#quiet-in-meetings-and-calls): he stays silent during Meeting Mode, MeetingAI recordings, calendar meetings, and phone or HFP calls while keeping text replies and push-to-talk working.
- [Operate the phone's screen](docs/GUIDE.md#operate-the-phones-screen): "open Spotify on my phone", "what's on my phone screen", home, back and scroll, through Omarchy Phone; agents ask first.
- [Place calls](docs/GUIDE.md#place-calls): "call Anna" or a number, then click **Call** on the confirmation card.
- [Notes for one app](docs/GUIDE.md#notes-for-one-app): "in GIMP, remember I export with Ctrl+Shift+E". He keeps it for that app only.
- [What he won't remember](docs/GUIDE.md#what-he-wont-remember): passwords, PINs, card numbers and keys that he recognises are refused. He misses some, so do not count on it.
- [The agent's own desktop](docs/GUIDE.md#the-agents-own-desktop): with a nixi bridge that supports it, a click lets the agent work there, Super+Shift+Esc takes it back, and a card asks you when it needs you to sign in.
- [WhatsApp](docs/GUIDE.md#whatsapp): read, answer and send files on WhatsApp as a linked device, every send by your click.
- Tips, and what is off in nixi mode: [Getting started](docs/GETTING-STARTED.md#handy-to-know).

## Working on it

Everything Nixi shows has one look. [The style guide](app/static/style/README.md) has the rules, the colours, a template and the checks.

Run the full test suite with the CI runner. It runs each test file in its own process, with its own HOME and runtime folder, and without your display or session bus:

```bash
nix develop .#ci -c python3 -B .github/ci/run_tests.py --exclude test_character_fit.py --exclude test_accessories_fit.py --exclude test_new_character_fit.py
```

The three slow character files run on their own: name them instead of excluding them, and add `--deadline 1800`. Don't run the suite as one `python3 -m unittest discover`: in a single process the test files share the server's threads, your microphone and your windows, and the run can hang.

The plugin sandbox tests skip without `pasta`, and the run still says `OK`. This command runs them all, and fails if it can't:

```bash
nix develop -c python3 -B tests/test_plugin_sandbox.py
```

A PR that touches `app/plugins.py`, `tests/test_plugin_sandbox.py` or the wrapper's PATH (`nix/package.nix`) needs a passing run, and the PR says so. If it touches the wrapper's PATH, it also needs `nix build .#checks.x86_64-linux.wrapper-has-sandbox-tools`.

## Need help?

Run **`nixi-companion doctor`** first. It checks your window, mic and voice in a few seconds.

| Problem | Fix |
|---|---|
| nixi will not answer (step 0) | Sign the agent in, and test with `nixi --tui`. |
| The flake input cannot be fetched (step 1) | Check the network and the URL. |
| `services.nixi.companion` does not exist (step 2) | Import nixi's Home Manager module. |
| `nixi-companion` is not found (step 3) | The switch failed. Read its last error, and check `package` is set. |
| No snowflake, or none after login (step 4) | Run `nixi-companion doctor`, then `nixi-companion log`. Add the start-at-login line. |
| The agent doesn't answer (step 5) | Check that nixi works on its own and that its agent is signed in. Then read `nixi-companion log`. |
| It can't hear me (step 6) | Check the level in `nixi-companion doctor`, then pick the right mic in Settings → Voice. |
| “Hey Nixi” does nothing (step 7) | Check the wake word switch, then click him or use the listen key. Push-to-talk needs its binds from step 4. |
| No sound, or a robot voice (step 8) | Switch on **Speak replies out loud**. A robot voice means only espeak is available. |
| Notifications still pop up in the shell (step 9) | Check the first two switches in settings → **Look**. If they are on, the shell needs nixarchy's notification patch (903). |
| The trust level looks old (step 10) | Run `nixi-companion restart`. |
| Something else | See [Troubleshooting](docs/GUIDE.md#troubleshooting). |

<br>

Nixi is a fork of [Void](https://github.com/PLAYER99-void/void) by PLAYER99 (MIT).

<p align="center">
  <sub>Speech-to-text by <a href="https://github.com/SYSTRAN/faster-whisper">faster-whisper</a> · voice by Kokoro, piper and espeak-ng ·
  <a href="LICENSE">MIT license</a></sub>
</p>
