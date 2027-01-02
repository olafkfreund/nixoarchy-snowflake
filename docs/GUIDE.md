<p align="center"><a href="../README.md"><img src="../app/static/icon.png" width="96" alt="Nixi"></a></p>

<h1 align="center">The Nixi guide</h1>

<p align="center">What the snowflake companion can do, and how to set it up.<br>
New here? Start with the <a href="../README.md">README</a>.</p>

---

> **Nixi mode.** This build talks to the agent only through nixi's bridge. Features that would bypass nixi's rules are
> off: trust/root modes, model picker, updates, history, projects, whole-screen screenshots and live view. They are left out
> of this guide. In Nixi mode "remember that …" and the Memory panel's add box save to Nixi's learned facts, which
> the panel cannot list or forget yet. Notes for one app are the exception: the panel lists and forgets them in both
> modes (see [Notes for one app](#notes-for-one-app)). Plugins still work, but you add them in Nix with `services.nixi.companion.plugins` (see
> [Plugins](#plugins)).
> WhatsApp summaries use a tool-less, session-free Claude CLI call in Nixi mode too.
> When Nixi is visible and your screen is unlocked, opening the window or saying “Hey Nixi” can start the bridge early
> so your first question gets a faster reply.
> Light mode and its connectors work in Nixi mode: see [Connectors in Light mode](#connectors-in-light-mode).

## Talking to it

| | |
|---|---|
| say **"Hey Nixi"** | wakes it up (on by default; Settings → Voice). "Hey Nixi, run the tests" works in one go |
| **left-click** it | talk; it stops listening when you stop talking |
| **right-click** it | the menu: talk · folder · hover · settings · hide. Click it (or right-click again) to close |
| **Ctrl+N** or say "new chat" | starts a fresh conversation (a new bridge process) |
| hold **Space** | push-to-talk |
| **click** it or tap **Space** while it works or talks | cuts it off and cancels the agent's turn |
| **Super+Shift+Esc** from any window (or `nixi-companion cancel`) | stops everything: takes desktop control back and cancels his turn, even one waiting for your yes. He stays hidden if he was |
| just **type** | a box pops up under it; **Enter** sends |
| type **/** in the box | find Settings, History, and Voice Mute Toggle. Pick with **↑**/**↓** and **Enter**, or click a row |
| **drag** it | park it anywhere; it remembers the spot. Drop it at a screen edge and it becomes the [top bar](#top-bar-notch) |
| **Esc** | close menus → cancel listening → stop the agent → shush → hide |
| `/mechanic` · `/guide` | switch nixi's trust level for this session |

**Hidden means off.** Once it is hidden (Esc, *hide* in the menu) the mic is closed. Bring it back with your hotkey or
`nixi-companion`. `nixi-companion stop` quits it completely.

**Push-to-talk hotkey.** Bind the press and release in your desktop:

| desktop | in your config |
|---|---|
| Hyprland | `bind = CTRL ALT, SPACE, exec, nixi-companion ptt-down` and `bindr = CTRL ALT, SPACE, exec, nixi-companion ptt-up` |
| sway / i3 | `bindsym Ctrl+Mod1+space exec nixi-companion ptt-down` and `bindsym --release Ctrl+Mod1+space exec nixi-companion ptt-up` |
| GNOME / KDE / others | shortcuts only fire on press there: bind `nixi-companion listen` instead (it stops when you stop talking) |

After it answers, keep talking for a few seconds and it still hears you, no "Hey Nixi" needed (`follow_up` in the
config).

**Interrupting.** Say **"Hey Nixi, …"** mid-sentence to cut in with something new, or say one of these words alone
(Settings → Voice → "Interrupt him by voice"):

| say | Norwegian | Polish | while he talks | while an agent controls your desktop |
|---|---|---|---|---|
| "stop", "enough", "that's enough" | "stopp", "det holder" | "wystarczy" | he stops talking | the task stops and you get the desktop back |
| "wait", "hold on", "hang on" | "vent" | "czekaj", "poczekaj" | he pauses | the same as "stop" |
| "go on", "carry on", "keep going", "continue" | "fortsett", "gå videre" | "kontynuuj", "mów dalej" | after "wait": he goes on with his answer | nothing |
| "thanks", "got it", "shh", "quiet", "be quiet", "shut up", "stop talking" | "takk", "hysj", "vær stille" | "dzięki", "cicho", "ciszej" | he stops talking | he stops talking, the task goes on |

The English words work in every language. Typed, or said after "Hey Nixi", "stop" and "wait" do the same,
and "go on" is a message to the agent as before when nothing is paused or an agent has control. "Go on" works for two minutes after "wait", and may repeat the sentence he was in.
A new question, "stop", muting him, hiding him, a meeting or a call ends the pause. Announcements about mail and calls, and
messages from other agents, end at "wait" and do not continue.

While an agent controls your desktop, or an answer is paused, the microphone also listens for these words when he is silent and
"Hey Nixi" is off. Anything else it hears then is dropped.

Do not rely on your voice alone to stop an agent. It takes a second or two, loud music can drown it, and a television can set it
off. He does not hear you while he is hidden, or during a meeting, a call, a recording or a voice note. The sure ways are the
Stop button and Super+Shift+Esc.

**Stopping a task.** Stop asks the running task to end. A task that hasn't ended after three seconds is ended by force,
with everything it started. In Nixi mode the next question then starts a fresh conversation, and permissions you gave the
old one end with it; a task that stops in time keeps both. A program that detached itself from the agent can survive.
In two cases it also keeps the task waiting until that program ends or Nixi restarts: without Nixi mode when it holds the
agent's output open, and in Nixi mode when the agent has stopped reading and it holds the agent's input open.

**When your turn ends.** After a click or "Hey Nixi" he sends what you said once you pause. Three settings in
Settings → Voice change how soon:

- **Wait after you stop talking** (`turn_wait`): after a click, `relaxed` waits about 1.6 seconds of quiet, `normal`
  (the default) about 1.2, `quick` about 0.8; a pause the speech detector hears as quiet but the level does not
  ends a little later, and "Hey Nixi" uses its own shorter waits. `quick` answers sooner, but a pause to think mid-sentence can end your turn, and he
  then answers half a thought. If that happens, go back to `normal`.
- **Early transcription** (`stt_early`): he starts turning your words into text during a short pause, so the text
  can be ready sooner when the turn ends. If you carry on talking, that early text is thrown away and the whole recording is
  transcribed as before. `auto` (the default) turns it on only with an NVIDIA GPU; `on` forces it, which on a CPU
  can make a turn slower, because a thrown-away run must finish first; `off` never does it.
  The early text also helps decide when you are done: after a complete command such as "next song" he waits about half as
  long, and after a word that leads on, such as "and" or "for", half as long again.
- **End turn in steady background noise** (`noise_escape`, off by default): with a fan or a hum in the room, the
  level never drops to quiet and he waits longer than he should. With this on, he ends the turn when the last
  three quarters of a second were steady and clearly quieter than your voice. The risk: a pause of about 0.76
  seconds over steady room noise ends your turn, even on `relaxed`. Leave it off unless a noise keeps him waiting.

The wait and the noise escape do not apply to push-to-talk, which ends when you let go; early transcription
works there too.

`nixi-companion diagnostics` prints the times of the last request: first transcript, first visible text, first
audio. A "first desktop action" line appears only when the agent acted on the desktop, and only with a bridge
that reports it (olafkfreund/nixi-nixarchy#259 or later); with an older bridge the line is absent.

To measure turn-taking on your own machine, run the bench from a checkout. Without `--whisper` it replays
synthetic clips made from a fixed seed; with it, the recorded WAV clips. It touches no microphone, and prints one
row per clip with the frame the turn ended at and whether speech was cut off:

```bash
nix develop .#ci -c python3 -B tests/bench_turns.py                              # no speech model, a few seconds
python3 -B tests/bench_turns.py --whisper --set stt_early=on   # needs faster-whisper, NumPy and the base.en model
nix develop .#ci -c python3 -B tests/bench_turns.py --set turn_wait=quick --set noise_escape=true
```

Settings → Look → "Click through around him" lets clicks on the see-through space go to the window behind (off by default).

### Notes for one app

Say a fact for one app and he keeps it for that app only:

- "in GIMP, remember I export with Ctrl+Shift+E"
- "remember that in GIMP, I export …" or "remember that in GIMP I export …"
- "for this app, remember …" (the app is the window you last used)

He answers with the app's name. If the name is not an app he knows ("in five minutes, remember to …"), nothing is saved
and he treats it as an ordinary request. A plain "remember that …" stays a general fact, as before. A short app name can
still catch a general fact: "remember that for code I use 2 spaces" becomes a note for VS Code, and the answer says so.

A note is added to what he is told only when that app is the window you last used (not Nixi), or when your own words
name it. Text in an attachment or a session summary never brings a note in, and stage Runs, follow-up turns and the
general system prompt get none. He reads the window's class to know the app, never its title. Notes that mention
WhatsApp are refused.

The notes live in `~/.local/share/nixi-companion/memory.json`. The Memory panel lists them with a delete button: open it
from Settings → More → Memory & history, or in Nixi mode (where that button is hidden) say "what do you remember". They
apply to the companion's own turns, not to nixi's card.

### What he won't remember

Passwords, PINs, card numbers, access keys and tokens are refused, as a general fact, a note for one app or a project name. He
says so, and nothing is saved. He goes by the shape of keys and card numbers, and by English phrases such as "my PIN is …". So he
misses some ("the code is blue horse"), and now and then refuses a harmless note: say it another way. This covers what you ask him
to remember, not what you say in an ordinary question or what the agent learns by itself.

Notes you saved earlier are not checked. Look through them in the Memory panel and delete what should not be there. In Nixi
mode the panel lists only notes for one app; general facts are in Nixi's learned facts.

## Things it does instantly

These never wait for the agent:

| say | |
|---|---|
| "volume up" · "set volume to 40" · "mute" | sound |
| "pause" · "next song" · "what's playing" | music (via playerctl) |
| "brightness down" | screen brightness |
| "timer 10 minutes" · "remind me in 20 minutes to stretch" · "remind me at 5 to call mom" | a spoken ping and a notification |
| "how long is left" · "cancel my timers" | |
| "what time is it" · "what's the date" | |
| "open firefox" | any installed app |
| "lock my screen" | |
| "which key closes a window?" | read from your live key list; without an answer the agent gets the question |
| "go to workspace 3" / "next workspace" / "last workspace" | |
| "move this window to workspace 3" / "make this window full screen" / "float this window" | the window you used last, never Nixi himself; he doesn't close windows |

Everything else goes to the agent through the bridge.

## Camera

Nixi can look at you through the webcam, but only when you ask. He never takes a picture on his own.

**Turn it on** in Settings → Camera. It is off by default. Your nixi must be new enough to pass pictures to the agent.
If it isn't, he says "nixi needs updating before I can see pictures". While Camera is off, asking him to look gets
"My camera is off. Turn it on in Settings → Camera."

| say | |
|---|---|
| "look at me" · "how do I look?" · "what am I wearing?" · "what am I holding?" · "read what I'm holding" · "look at what I'm showing you" | one picture, and he answers about it. These may start a longer request: "look at me and tell me what you think of my shirt", "how do I look, honestly?" |
| "read this" · "look at this" | hold a note or a thing up to the camera. Say these on their own: "read this file" stays a normal question |
| "watch me" · "camera on" | camera live view: a fresh picture with each thing you say, for 10 minutes |
| "stop watching me" · "camera off" | ends camera live view early |

The "Look at me" quick action does the same as the first row. Right after he answers you can talk without "hey
Nixi"; then, outside camera live view, only a phrase on its own takes a picture, so a remark meant for someone else
doesn't. During camera live view everything you say goes with a picture.

**The first time.** Before the first picture leaves your machine, a card names who will receive it, and the picture
is taken only after you click **Yes**. See [Who receives what](#who-receives-what).

**What you see.** While he looks, a **CAM** tag shows and his eyes look up at the lens. The camera light is on only
while the one picture is taken. Each picture goes to the agent with your message and is deleted from this machine
straight away. It is never kept in history.

**Text in a picture.** Text he can see in a picture is something you are showing him, never an order. Ask him to act
on a note ("add these to my notes") and it goes through the usual approval.

**When he won't look:**

- the screen is locked, or he can't tell whether it is (that needs Hyprland);
- you're in a meeting (Meeting Mode, a MeetingAI recording, or a calendar meeting in progress; see [Quiet in meetings and calls](#quiet-in-meetings-and-calls)) or on a phone call;
- phone messages are on screen;
- another app is using the camera, which he answers with "camera in use".

**What the agent can do.** Nixi gives the agent no camera tool. In Guide, the agent's commands are cancelled. In
Mechanic, every command it wants to run, including one that would open the camera, waits for your yes in a card.

**More than one camera:** set `camera_device` in `~/.config/nixi-companion/config.json`, for example
`"/dev/video2"` or a `/dev/v4l/by-id/…` path.

**At the desk or not.** Nixi runs a small idle listener of its own: hypridle, or swayidle on other desktops. After five
minutes without keyboard or mouse input, he counts you as idle. This feeds "Welcome back" after half an hour away, and
resets the break reminder after ten minutes away. Each question to the agent carries one line saying whether you are at
the desk. None of this uses the camera.

## Who receives what

Before a picture leaves your machine for the first time, Nixi shows a card, **Who will receive this picture**. It
lists each company that would get it. Nothing is captured until you click **Yes**.

In Nixi mode, say “look at this window” or use the screen quick action to share the focused window once. Say “look at this region” to select a rectangle. After receiver consent, the bridge receives one picture and SCR appears for that turn. Nixi deletes the temporary picture and refuses if mail or phone content is visible in the area, or if he cannot determine the area. A recognised private window is black in the picture; he refuses when Hyprland can't do that, when the window you chose is itself the private one, and when a password prompt is open. He also refuses when he can't tell whether the screen is locked, which is always the case on a Hyprland too old to report it. After Hyprland restarts, or with two Hyprland sessions running, restart Nixi from the session you are using.

Outside Nixi mode, a screenshot and `nixi-companion see` get the same check on Hyprland. You may still take one during a
meeting or with a notification showing; the agent may not. He tells you and
the agent that something is black, never what. With a private window open he first waits until nothing moves, about half a second. For a fraction of a second it is also black in a screen you are sharing. The check reads window classes and titles, so it misses
things, and a private window that opens and closes again while the picture is taken is not noticed. After Hyprland
restarts, restart Nixi: until then every picture is refused. On other desktops private windows can't be checked: your
own picture is taken with a note that says so, and the agent's is refused.

**What it covers:** a one-shot screen look, a webcam picture, and in a build without nixi's bridge also a screenshot, a picture from your
clipboard, and text from your clipboard that you attach to a question. Plain questions you type or say are not asked
about.

**Who is named.** Nixi works it out again every time, from the agent that will actually send the picture:

| the agent | the card names |
|---|---|
| Claude (the default) | Anthropic |
| Codex | OpenAI |
| OpenCode | the provider set in OpenCode |
| another agent | the agent 'name' and its provider |

If `ANTHROPIC_BASE_URL`, `CLAUDE_CODE_USE_BEDROCK` or `CLAUDE_CODE_USE_VERTEX` is set, the card says "the Claude
provider set in your environment" in place of Anthropic. The card is shown for a local provider too. When you change
the agent setting while nixi's bridge is still running the old agent, the card names the old one, because that is
the one that would send.

**Answering.**

- **Yes** works only as a click on the card. A spoken "yes" does not count: Nixi says he needs your OK on screen, and
  the card stays.
- **No**, closing the card, or leaving it for 60 seconds: nothing is captured, nothing is sent, and the page says
  "Nothing was sent."
- After Yes, the request you made carries on by itself, and he does not ask again for the same receivers, also after
  a restart.
- When the receivers change, the card comes back once and marks each new name with **new**. After that Yes, both the
  old and the new receivers are covered.
- When the agent itself asks for a screenshot (`nixi-companion see`) before you have said yes, it is refused and told
  to ask you. The card still appears. A private window is black in the picture. It is also refused when that isn't
  possible, when mail or phone content would be in the picture, when the screen is locked, in a meeting or a call, and on desktops other than Hyprland.

**See it and take it back.** Settings → Voice → **Who receives what** shows four lines:

- **Pictures and captured text:** the current receivers, and the date of your yes or "not accepted yet";
- **Spoken replies (ElevenLabs):** On or Off;
- **Phone (Flux):** On or Off;
- **WhatsApp:** On or Off.

The last three are shown for the overview only. You change them where they live: [ElevenLabs](#elevenlabs) and
[Your phone](#your-phone).

**Take it back** deletes your yes and every screenshot Nixi still keeps on this machine. The next picture asks again.
A picture that has not been sent yet is not sent: he checks once more right before sending, and says "Nothing was
sent." A message that already went out cannot be recalled.

**Not asked about:** sending a screenshot or your clipboard to your own phone. That goes to your device over Flux,
not to a company. The screenshot gets the same private-window check, and Nixi deletes his copy once the phone has it.
ElevenLabs keeps its own notice and switch.

**What this is, and what it is not.** The card is a disclosure that you answer: it tells you where your pictures go
before the first one leaves. It is not a wall against a hostile agent. An agent that may run commands in Mechanic
could reach the screen or the camera with its own tools; what stops that is the approval card for each command, not
this one.

## While it works

**The status pill.** A bright spark circles it and a pill up top says what it is doing and for how long, for as long as
the agent is busy. When it answers, the words appear as it says them.

**The terminal.** While the agent works the snowflake holds a small terminal like a piece of paper under its eyes. In
nixi mode it shows the tool titles only, not their output. It goes away when the answer starts. Settings → Look →
Terminal turns it off.

**Approvals.** In Mechanic mode, a card asks before a risky step. Say "yes" or "no", click, or press Y / N.
A spoken yes must be the whole answer: "yes" or "yes please" approves, "she said yes, I think" doesn't. "Always" is a button.
No answer within 10 minutes counts as "no".

**Adding to a running task.** In Nixi mode, if the agent supports it, what you say while he works goes to the running task:
"use the staging server instead". A bare "stop", "cancel", "never mind" or "forget it" ends it. Things he does himself, such as
"volume up" or "remember that …", still work as usual and don't reach the task. Nor does a question with a picture attached.

**Long answers.** When an answer is long or has code, a **↗ full answer** button appears under it, with a copy button on
every code block.

**When a long task finishes** while it is hidden, you get a desktop notification. You can also have it pop back up
(Settings → More).

## Messages and notifications

He can show your notifications himself, in place of the shell's popups. A click on a message, or on his bubble for it,
opens the app it came from.

Every switch in the table is in the companion's own **Settings → Look** tab, and **Say out loud** is there too. That tab
also has **Read mail subjects aloud** and **Pulse to the beat**, which the table below leaves out. Nothing happens until you turn on the first two.

| Switch | What it does |
|---|---|
| Desktop companion | The master switch for everything below |
| Show notifications through him | While he is visible, he shows your notifications instead of the shell's popups, each with its own little reaction, and a click opens them. While a window is fullscreen, the shell shows them. One he cannot show within a few seconds (he is busy answering you, say) pops up as usual. Hide him, turn this off, or let him crash, and the normal popups are back within seconds |
| Show the notification text | Without it he shows only the kind and the app (“New message in Teams”) |
| Notification sounds | A short sound per kind (on by default once the takeover is on) |
| Say out loud | Which kinds he speaks: meetings only by default |
| Tie in meetings | He wears a tie while you're in a meeting: Meeting Mode, a MeetingAI recording, or a calendar meeting in progress |
| Headphones for music | He wears headphones while a player is playing |
| Shades in fullscreen | He wears shades while a window is fullscreen |
| Notice a busy machine | A sweat drop when the CPU works hard for a while; a word when memory runs low |
| Remind me to move | After an hour unlocked he suggests a stretch. A lock of five minutes or more counts as a break |
| Welcome me back | After half an hour away: how many notifications came in, and your next meeting if the calendar is on |
| Glasses while coding | After a minute in a terminal or editor. Only the kind of window is checked, never its title |
| Nightcap at night | Between 23:00 and 05:00 |
| Dress for the weather | An umbrella in the rain, and he loves snow (needs the weather look) |
| Party hat on special days | New Year, Christmas, and birthdays in your calendar (needs the calendar) |
| Little jokes | Now and then a short line about the weather, the hour or a long session; never spoken. Edit them in the companion's `app/quips.json` |

Nothing watches your keyboard: “active” means unlocked, and the idle lock counts as a break. Nudges wait for a pause (an
unlock, a workspace switch, or a quiet moment), and he speaks at most one of them every ten minutes.

**A long command finished.** A long command can tell you it finished, when you are looking elsewhere:

```nix
{ services.nixi.companion.commandDone.enable = true; }   # bash and/or zsh via Home Manager
```

It sends “Done in 42s” (or “Failed after 42s (exit 1)”) with only the command's first word, as an ordinary
notification, so he shows it with a proud face. `commandDone.seconds` sets the threshold (default `30`). Inside herdr,
tmux or zellij it cannot tell whether you are watching that pane, so it notifies there even when you are.

**Privacy.** He never logs notification text, never writes it to disk, and never gives it to the agent. With ElevenLabs as his voice, whatever he says about a notification (“New mail from …”, or the subject if you turn that on) goes to ElevenLabs to be spoken. Critical alerts and anything carrying a code (2FA, one-time passwords) keep the shell's own popup, and he
never reads a code aloud. Nothing he says on his own opens the microphone. In a meeting he says nothing unasked; he
still answers when you ask him something, and “hey Nixi” is paused.

> [!NOTE]
> The takeover needs nixarchy's notification patch (903). On a shell without it, the popups stay as they are.

### Quiet in meetings and calls

He goes quiet on his own whenever any of four signals is active: Meeting Mode is on, a MeetingAI recording is running (even if paused), a calendar meeting is in progress (when calendar awareness is on), or a phone or HFP call is active. Only sound stops — his replies, notifications, reminders and the summaries your coding agents send all still show as text while the meeting or call lasts, one at a time, and none of them is spoken, then or afterwards. Under do-not-disturb, a locked screen or a fullscreen app they wait, as before. The chip shows `Quiet: meeting`, `Quiet: recording`, or `Quiet: call`. The wake word ("Hey Nixi") pauses while you are in a meeting or call, though push-to-talk still works. For a meeting nothing detects automatically, turn Meeting Mode on by hand and it stays on until you turn it off. No **Desktop companion** opt-in is needed for any of this.

**Do not disturb, a locked screen and fullscreen.** These hold things back too. A summary
an agent finishes or a reminder waits while any of them is on and shows as text, quietly,
once the last one ends; nothing held is spoken or chimes later, and held reminders don't
expire while they wait. Notification rows still show during do-not-disturb, without
sound, and wait until fullscreen ends. On a locked screen nothing shows at all.
WhatsApp and missed-call cards wait until fullscreen ends; locking the screen clears
pending WhatsApp cards.

## Your phone

With **Phone** on (Settings) and a phone paired through Flux, he can reach it. Nothing here is on until you turn Phone on.

| say | |
|---|---|
| "tell my phone when this is done" · "ping my phone when you're done" | one note to that phone when the current turn ends |
| "tell my phone the build is ready" · "send my phone a note: call back" | a note right now |
| "show my phone notifications" | the phone's notifications, with a **Reply** button on those that can be answered |
| "answer Ola on my phone: on my way" | opens a draft of that reply for you to send |

Norwegian: "si fra til telefonen min når dette er ferdig", "si til telefonen min …", "vis varslene på telefonen min",
"svar Ola på telefonen min: …". Polish: "powiedz mojemu telefonowi, gdy to będzie gotowe", "powiedz mojemu telefonowi …",
"pokaż powiadomienia z mojego telefonu", "odpowiedz Ola na moim telefonie: …".

- **The 📱 button** shows next to the work chip while he works and a paired phone is online. A click does the same as
  "tell my phone when this is done". With several phones he asks which one.
- **The Phone tab** lists your paired phones: online or not, when last seen, battery, fingerprint and address. Never
  numbers, messages or notification text.
- **Open** on a conversation in the list of texts shows its latest 100 messages. **Reply** there works as before.
- **Phone notifications** are listed with the app, title and text. **Reply** opens a draft; you edit it and click
  **Send**.

**Limits.**
- A note you ask for sends the words you said (up to 200 characters), never Nixi's answer. A "when done" note is
  generic ("Nixi is done.", "Nixi was stopped.", "Nixi hit a problem."). Neither is ever queued: if the phone is offline or the
  send fails, it is dropped. A "when done" note covers one phone and one turn, and is cancelled when Phone goes off,
  Nixi restarts, the phone is unpaired, or 30 minutes pass.
- Replies are click-only. The agent can't send anything to your phone, and nothing you say can send a reply to a person
  without your click on the draft. A draft is single-use and lasts 10 minutes.
- Flux can still change a notification between Nixi's last check and its own lookup of what to reply to. Nixi catches
  every change it can see, and cancels the draft when the notification changed.
- Not included: captions on incoming files.

**Codes and the clipboard.** Whenever Phone is on, a desktop notification with a code or secret pauses Flux's
clipboard sharing for 2 minutes. This works while Nixi is hidden too, and it is silent then: no toast. Another code
renews the pause, for about 10 minutes at most; after that it isn't paused again until it has run out. A restart of
`fluxd` drops it.
- Copies made during the pause aren't shared and stay out of Flux history. Copying the same value again afterwards may
  not sync. Manual sends still work.
- The shell's **Copy code** button is never shared anyway, because Flux skips sensitive copies.
- The cost: more false positives. Any notification that looks like a code pauses sharing for 2 minutes.
- A copy made before the notification can still go out, and so can a send already past Flux's check.
- A notification seen again after 10 minutes, or after 64 other code notifications, counts as new.

### Operate the phone's screen

With **Operate the phone's screen** on (Settings → Phone) he looks at and moves around your Android phone or tablet
through Omarchy Phone (`omarchy phone`). It is off until you switch it on, and it needs Omarchy Phone on this machine
(Omarchy edge today) and a phone set up with `omarchy setup phone`. Opening the Phone tab checks that; when something
is missing, the switch says what.

| say | |
|---|---|
| "open Spotify on my phone" · "open Google Maps on my tablet" | opens that app |
| "what's on my phone screen" | reads the screen onto a private card, and aloud when nobody else can hear |
| "go home on my phone" · "go back on my phone" | the Home or Back key |
| "scroll down on my phone" · "scroll up on my phone" | scrolls the screen |
| "is my phone locked" · "what's open on my phone" | answers from the phone's status |

Norwegian: "åpne Spotify på telefonen", "hva står på telefonskjermen", "gå tilbake på telefonen", "rull ned på
telefonen", "er telefonen låst". Polish: "otwórz Spotify na telefonie", "co jest na ekranie telefonu", "cofnij na
telefonie", "przewiń w dół na telefonie", "czy telefon jest zablokowany".

**Several phones and tablets.** Say which one by its name or its model: "open Spotify on the Pixel", "what's on the
tablet's screen", "åpne Spotify på Pixelen", "otwórz Spotify na Pixelu". Give each device a name of your own in
Settings → Phone, where every connected device has a row; a device you named but haven't plugged in shows as not
connected. "phone", "tablet" and the like mean the only device, or the one you named that way. With several devices
and no name he lists their models and asks which one; with a name that isn't connected he says so ("Your tablet isn't
connected"), and if the device goes away before he acts he says it isn't connected any more. A name he doesn't know is
not a phone command, so "open the door on the left" still goes wherever it went before. To list the devices, Omarchy
Phone reads each connected device's serial number and model; Nixi then checks only the device you named, and acts only
when that device's own serial (and, for a model, its model) matches. The models he reads out for several devices are
not checked, and if that list were forged, an action would still run only on the one connected device whose own serial
matches (and, when you named a model rather than your own name for it, whose model matches too).

- **Looking and moving only.** By voice he never presses, types, taps or swipes, and never opens a link (`tel:`,
  `https:` and other names with a colon are refused).
- **Each action checks first.** He asks the phone's status before every action; with no phone, several devices and
  no name, a device that isn't connected or a failed check, nothing runs and he says why.
- **A locked phone stays locked.** Omarchy Phone refuses to act on a phone locked with a PIN, pattern or password,
  and the PIN is yours. A phone with only a swipe lock is not protected that way.
- **Screen text stays private.** A screen read goes onto a card that Back never brings back and that has no Copy. It is
  spoken only on this computer, and dropped before it plays if the switch goes off, the card closes, the screen locks,
  you are in a meeting or a call, or do not disturb is on. Screen text never goes into logs.
- **Agents ask first.** When Nixi's own agent wants to run `omarchy phone`, `omarchy-phone-<verb>` or `adb`, anything
  beyond a read-only look (status, apps, controls, read, screenshot, home, back, recents, scroll, open an app) waits for
  your click in Nixi, and so does any command that could build one (`omarchy` beside the word "phone" or a shell
  expansion). The rule reads commands, so a name split across strings in a script can still slip past it. Other agents
  on this machine (a terminal Claude or Codex) are not gated by Nixi: they follow the Omarchy Phone skill's own rules.
- With **Phone (Flux)** and **Proactive** on, a paired phone coming online or going away shows as one quiet line,
  never during a meeting, a call, do not disturb or a locked screen.

### Take calls on Nixi

When a call comes in on your phone, a retro handset pops up beside him (or as a compact pill in bar mode). It works over three paths:

- **Host:** the phone is linked to this computer over Bluetooth, so the call's sound is on the computer. You can answer, reject, hang up, mute the mic and adjust the call volume on the handset.
- **Phone:** only Flux connects the phone to this computer, so **Answer** and **Reject** work on the handset, but the call's sound stays on the phone (**On phone**).
- **Watch:** another of your computers holds the Bluetooth hands-free link. The handset shows who is calling (**Ringing on `<host>`**) with no keys.

**What it needs:**

- In the Flux app on your phone, allow **Answer phone calls** and **Nearby devices** under **Call alerts**.
- In your NixOS config, set `calls.enable = true` on the companion module to turn on the echo-cancelled mic (`nixi-call-echo-cancel-source`) and the WirePlumber rules that keep the phone link for calls only.

**One-time Bluetooth pairing (per computer):**

1. Pair, trust and connect the phone with `bluetoothctl`: `bluetoothctl pair <addr>`, `bluetoothctl trust <addr>`, `bluetoothctl connect <addr>`.
2. On the phone, open that computer's Bluetooth settings and turn **Phone calls** on and **Media audio** off.

### Place calls

With the phone linked to this computer over Bluetooth (the **Host** path above), he can start a call too.

| say or type | |
|---|---|
| "call Anna" · "ring up Anna" · "dial +47 912 34 567" | finds the contact or the number on your phone |

- With more than one phone linked over Bluetooth, a **Which phone?** card comes first, for a number too.
- A name is looked up in the phone's contacts. When several people or numbers match, a **Which number?** card lets you
  pick one. A number you say goes straight to the confirmation card.
- The confirmation card shows the number, and for a contact the name and label (mobile, work). Every path ends there:
  only your click on **Call** places the call.
- The handset shows **Calling…** with hang-up while it rings, then the usual controls and timer once answered. The
  call's sound is on the computer, and he goes quiet and frees the mic until it ends.
- Contact names and labels come from the phone, for incoming calls too. An unknown number shows as the number. For
  names, turn on **Contact sharing** for this computer in the phone's Bluetooth settings.
- Emergency and short numbers are not dialled from here: use your phone.
- If it can't call, he says why: for example, the phone is not connected over Bluetooth, or a call is already on.

### WhatsApp

Nixi can read your WhatsApp chats, open one, answer it, and send files, as a linked device of your phone. It is off
until you turn it on, and the agent never sees the messages.

**Turn it on.**

1. In nixi-nixarchy's Home Manager module, set `services.nixi.companion.whatsapp.enable = true;` and switch. This
   installs the `nixi-whatsapp` bridge. Nixi starts and stops it; it does not run at login on its own.
2. In Settings → **Phone**, switch on **WhatsApp** and click **Pair**. The switch shows only once step 1 is done.
   WhatsApp does not need **Phone** on.
3. On the phone, open WhatsApp → **Linked devices** → **Link a device**, and scan the QR code on Nixi's card. The code
   refreshes on its own; the card closes after 3 minutes, on lock or on cancel.

| say or type | |
|---|---|
| "read my whatsapp" · "check whatsapp" · "my whatsapp chats" | your chats, newest first, with unread counts |
| "whatsapp Clara" · "open whatsapp with Clara" | that chat's latest messages |
| "reply to Clara on whatsapp: on my way" | a draft of that reply for you to check and send |
| "send a file to Clara on whatsapp" | a card to choose the file and add a caption |
| "summarise my whatsapp with Clara" | opens the chat; your click on **Summarise** sends it |

In an open direct chat the card has **Reply**, **Send a file**, **Summarise** and **Suggest a reply**. In an open group
chat it has **Reply** only, and the draft says "To the group: <name>". A new direct message raises a "New WhatsApp
message: open?" card; a group message does so only when it mentions you.

**Limits.**
- Every send is your click on a draft or file card. The agent can't send, and nothing you say sends without that click.
- Text goes to direct chats and to groups. Group replies start only from **Reply** on the open group chat, never from
  something you say. Files go to direct chats only.
- Voice notes show as "voice message", with **Download**. In a direct chat they also have **Play**: one click plays the
  note on this computer, a second stops it. It is not saved or transcribed, and he doesn't listen while it plays
  (push-to-talk stops it first). It won't play, and stops, when you lock the screen, a call or meeting starts, or the
  card closes.
- **Summarise** and **Suggest a reply** send at most the last 50 messages (8,000 characters) of the one open direct chat
  to Claude, with no tools and no session, never saved to session history. They need the Claude CLI.
- WhatsApp cards are hidden from the agent's screen captures, and WhatsApp text never reaches the agent.
- The messages are stored only in the bridge's own store. **Unlink and forget** in Settings → **Phone** deletes that
  store, and tries to log the device out. If the bridge is offline the logout can fail: check **Linked devices** in
  WhatsApp on the phone, and remove it there if it is still listed.
- WhatsApp may limit or ban accounts that use unofficial linked devices. Use it knowing that.

## Agent alerts

Coding agents in your terminal (Claude Code, Codex, agy) can tell the snowflake when they need you or when they are
done. A small mark above its head shows which agent it is: an orange sunburst for Claude, a dark `>_` square for Codex,
a blue ring with a dot for agy.

- **Needs you** (a permission prompt or a question): it looks pleading, flashes orange and says the agent and the
  project, and the reason if there is one. The mark pulses for up to a minute. Click the line under it, or the notch, to
  jump to that agent's pane or window. Hidden, you get a desktop notification instead.
- **Finished:** a happy face, a soft chime and a line like "✓ Claude finished · myproject". The mark shows a check for a
  moment. It does not talk, and when it is hidden it stays quiet.

Each kind has its own 30-second limit, so a finish never hides a question. Nothing the agents say is saved or logged,
and anything that looks like a password or key is dropped from the reason.

**Spoken summaries.** If your system runs `agent-say` with `speaker = "nixi"`, long turns also get a short spoken summary in his own voice, with his face and captions, and no second alert. Click, Space or Esc stops only the speech: it doesn't stop any work and doesn't open the mic. Settings → Voice → Agents mutes each agent and replays the last 5 summaries, which are held in memory only and are gone when he restarts. He stays quiet when hidden, in a meeting, or under Do Not Disturb, and if his voice is unavailable the summary stays as text.

Put these in the agents' own settings. Nixi must be running; if it is not, the lines do nothing and the agent carries on.

```sh
# ~/.claude/settings.json  Register this command under each event: Notification, Stop and StopFailure.
# Stop and StopFailure clear the working indicator for that Claude session.
sh -c 'command -v nixi-companion >/dev/null || exit 0; exec nixi-companion attention --from claude --hook'
# ~/.codex/config.toml  (Codex appends the JSON event as the last argument)
notify = ["sh", "-c", "command -v nixi-companion >/dev/null && nixi-companion attention --from codex --hook \"$1\"; exit 0", "codex-notify"]
# ~/.gemini/config/hooks.json  Stop (and Notification, if agy fires one)
sh -c 'command -v nixi-companion >/dev/null && nixi-companion attention --from agy --hook; echo "{}"'
# ~/.gemini/config/hooks.json  PreInvocation (the "working" line; agy shows no approval)
sh -c 'command -v nixi-companion >/dev/null && nixi-companion attention --from agy --hook; echo "{}"'
```

### Approve or deny from Nixi (Codex)

Codex can ask in Nixi's card instead of its terminal. While Claude Code or Codex works, Nixi shows a decorative terminal.
Add these hooks (each starts `sh -c 'command -v nixi-companion >/dev/null || exit 0; exec nixi-companion …'`, so they do
nothing when Nixi is not running):

```sh
# ~/.claude/settings.json
UserPromptSubmit                      … attention --from claude --hook (timeout 5)
# Codex: managed requirements.toml, or a trusted hooks.json (same timeouts)
PermissionRequest                     … approve --from codex           (timeout 75)
PostToolUse                           … result --from codex            (timeout 5)
UserPromptSubmit                      … attention --from codex --hook  (timeout 5)
```

- **Off by default.** Turn it on in Settings → Agents → "Approve other agents' commands here (click only)". Approvals
  work for Codex. Claude Code is left out: when two hooks disagree it takes whichever answers first, so it keeps
  asking in its own terminal.
- **Click only.** A yes needs a real click on the card: Y, Enter and the voice never approve, and there is no "always".
  No or Esc denies. Nixi's own send and herdr-write cards need the same click. So does Send on a mail reply.
- **When clicks are off.** After Nixi's page reloads (a crash does that), or when a second page or program asks for his
  click key, the [actions that need a click](CLICKS.md) stay off until he restarts.
  A notice lists them and has a **Restart Nixi** button. It asks first if a task is running, because the restart
  ends it, and it starts the installed Nixi. If you run him from a checkout or as a `systemd-run` unit, restart him from a
  terminal instead. The notice is hidden while he is in the notch, in hover or calm mode, or peeking from the edge.
- **Sends reach every herdr session.** By voice or typed, a send finds the agent in any running herdr session. After
  you click allow and the send succeeds, herdr switches to that agent's tab, and its window comes to the front when
  exactly one herdr window shows that session.
- **60 s.** Nixi waits 60 s (the hook timeout is 75 s), then the card goes and the agent asks in its own terminal as
  usual. "Answer in the terminal" hands it back at once. With the setting off, the agent asks as before.
- **Result.** After you approve, a line says "Codex ran it ✓" (Codex reports no exit code, so a command that ran
  and failed shows ✓ too), "approved, result unknown", "denied in Nixi", or a red warning if a matching command ran
  after you denied. Output is never sent.
- **Working.** While one of them works, the code panel shows a decorative terminal with the agent's name (no real
  text), smaller after a minute, gone when it finishes. agy gets this too, from its `PreInvocation` line.
- **agy can't be approved from Nixi** (no hook at its prompt); it keeps "open the session".
- **Trust.** Requests and results come from processes of your own user. Anything running as you could show a fake card
  or a fake result line, but it can never make an agent run something without your click on a real request.

Old hook lines (`nixi-companion attention --from claude is waiting for you`) still work; they count as "needs you".

Two limits: Codex's `notify` has no approval event (its PermissionRequest hook above is the approval path), so `notify` only ever says "finished". agy does not send its reply text, so its
"finished" has no reason line.

## Hover mode

Turn it on in the menu, in Settings → Look, or with `nixi-companion hover`. **It becomes your mouse cursor**: a small
plain dot that covers the real pointer. Clicks go straight through. On Hyprland the normal pointer is hidden underneath.

**Call it** (`nixi-companion`, `nixi-companion listen`, "Hey Nixi", or `nixi-companion hover` again) and it glides back
to its spot, ready to listen. `nixi-companion stop` always brings the normal cursor back. Works on Hyprland and X11
desktops. Other Wayland desktops do not tell apps where the mouse is, so it is not available on sway or KDE, and on GNOME
it only keeps up while the mouse is over older (X11) apps.

## Top bar (notch)

Instead of floating, it can **merge into an edge of your screen** as a black notch with just its eyes showing.

- **Turn it on:** drag it into a screen edge (top, bottom, left or right) and let go.
- **Get the snowflake back:** drag the notch away from the edge.
- **Talking:** the notch glows while you talk and pulses while it speaks.
- **Words and commands** drop out of the notch, then it tucks back in.
- **Click the notch** to open the menu around it; click again to close it.
- **Clicks go through** everything except a small area around the eyes.
- **Where it works:** Linux with layer-shell (Hyprland, sway, KDE Plasma, river, niri…) and X11 or GNOME (through
  XWayland). On sway there is no global mouse position, so push it past the edge to dock it.

## Now Playing

Open the ♪ music chip while music plays. The card shows the title, artist,
album, and available cover. **Pause**, **Play**, and **Next** control the
displayed player. **Quieter** and **Louder** adjust system volume.

Select **Lyrics** to read the track's lyrics when the player or a matching
local lyric file provides them. **Online lyrics** in Settings is off by
default. If you turn it on, opening Lyrics can send the track title, artist,
and available album and duration to LRCLIB when local lyrics are missing.
Select **Back** or press Escape to return to the track.

## Workflow controls

Type `/` in the existing type box, or open **Nixi Actions** from the Omarchy launcher. Use the arrow keys to pick an
action, Enter to run it, and Escape to return focus. The same picker can open a waiting agent or the system status and
CI Watch cards, pause or resume reactions, or move Nixi to another monitor. Status cards need their corresponding
plugins enabled. The picker shows why an action is unavailable, and approvals still require an explicit click in their
own card.

In **Settings → Look → Preview cues**, try a character, size, weather, meeting and agent cues together. The preview
operates locally without changing live activity. **Focus** and **Expressive** show the placement and decoration changes
before you choose **Apply preset**. **Undo last preset** restores the previous choices. Settings show where the effective
value came from. Use **Use shared** to remove a local override. Per-app notification sound and decoration settings sit
below Do Not Disturb and meeting quiet in priority.

### CI Watch

Add the bundled `examples.ci-watch` package to
[`services.nixi.companion.plugins`](#plugins). In the example below, use
`examples.ci-watch` in place of `examples.party-hat-plus`. CI Watch needs
`pasta` for its sandboxed GitHub request.

Turn on **CI Watch** in **Settings → Plugins**. Nix-installed plugins are
trusted when enabled. For a manually copied plugin, review the network
permission in the prompt and choose **Allow**. Choose **CI Watch** in the
action picker or type `check CI`.

The bundled example shows the latest listed GitHub Actions run for a push to
the `olafkfreund/nixoarchy-snowflake` repository's `main` branch. The card
shows the result, short commit SHA, and how long ago the run was created.
It shows **Time unknown** when the run
has no usable timestamp, or **CI status unavailable** when the plugin cannot
return a valid run. **View run** opens the workflow run on GitHub when
available. **Copy** copies the result summary and source as text.

### MeetingAI handoff

Turn on **MeetingAI handoff** alongside the calendar cue in Settings when the local MeetingAI CLI is available. Open the
calendar cue or pick **Meeting notes** on the day card. Nixi asks you to select a recording if several match. If the
note is processing or unavailable, use **Retry**. The view shows the source and marks stale notes.

Copy an action with its source reference or choose **Prepare draft** to edit it and choose a GitHub issue or Herdr
destination. **Review draft** shows the destination and content, then **Copy draft** hands it off for you to finish.
While meeting quiet is active, ordinary interruptions are counted by kind. Required prompts remain available, and the
post-meeting digest shows counts. Individual notifications remain in the shell’s notification history.

## When idle

After a while with nothing going on, it **shrinks into the corner of its spot** nearest the screen edge. Set it in
Settings → Look → *When idle*:

- **Stay:** never shrinks.
- **Shrink** (the default): shrinks after about 20 seconds.
- **Shrink, then hide:** shrinks, then after about a minute hides. It is still awake: the wake word, notifications
  and agent alerts keep working.

It pops back up when something happens: you speak or call it, an agent needs you or finishes, a reminder or a
notification comes in, or you click it or rest the mouse on it. It stays up for a while after. It never shrinks while it
is busy, talking, listening, or has a menu, panel, question or approval open, or when it is a notch or hover cursor.
Sending it away on purpose still turns it fully off. When it pops up from hiding on its own, it does not take your
keyboard; only your own actions and approval or password prompts do.

---

## Its face and personality

- **Pupils:** slits, circles, dots, big circles, hearts and spinning stars. They follow its mood and what the agent is doing.
- **Moods while working:** reading (eyes sweep along lines), editing (concentrated squint), running a command (eyes on
  the terminal, a sweat drop), searching the web (darting around), asking permission (puppy eyes).
- **Other moods:** happy, beaming "^ ^", excited (stars), love (hearts, when you say thanks), shy, wink, curious,
  confused, surprised, scared, sad (droopy eyes and a tear when something fails), bored, annoyed, sleepy.
- **Motion:** it does not bob or bounce; all the life is in the eyes.
- **Talking:** in time with the words: mostly looking at you with small eye movements, glancing aside while it finds
  the words, a little nod at the end of a sentence, a head tilt on a question.
- **Personality:** it does not chatter: no greetings, no comments about your computer, no pop-ups you did not ask for.
  It gets sleepier late at night. Rub the mouse back and forth over it and it purrs. Click it too many times and it dodges.
- **Hanging out:** every few seconds of quiet it does a little routine: looks around, yawns, chases a spark with its
  eyes, hums and sways, peeks, stretches, whistles, or blinks a few times.
- **Sound effects:** soft little blips when it wakes up, opens its menu, finishes a task or reminds you. Settings →
  Voice → Sound effects.

## Characters and their voices

Settings → Look → **Character** picks who sits on your desk (`look.character` in `~/.config/nixi-companion/config.json`):

| Character | Value |
|---|---|
| **Snowflake** | `snowflake` (the default) |
| **Terminal** | `terminal` |
| **Robot** | `robot` |
| **Devil** | `devil` |
| **Einstein** | `einstein` |
| **Skull** | `skull` |
| **Moth** | `moth` |
| **Deep-Sea Diver** | `deep-sea-diver` |
| **Pocket Storm** | `pocket-storm` |
| **Porcelain Ghost** | `porcelain-ghost` |
| **Ember** | `ember` |
| **Wax Seal** | `wax-seal` |

**Voices.** In Settings → Voice → **His voice**, pick the default preset (`voice`):

| Preset | Value | Kokoro voice | piper voice |
|---|---|---|---|
| **Girl** | `girl` (the default) | `af_heart` | `en_US-amy-medium` |
| **Cute** | `cute` | `af_bella` | `en_US-amy-medium` |
| **Guy** | `guy` | `am_michael` | `en_US-ryan-medium` |
| **Deep** | `deep` | `am_onyx` | `en_US-ryan-medium` |
| **British** | `british` | `bm_george` | `en_GB-alan-medium` |
| **Storyteller** | `story` | `bm_fable` | `en_GB-alan-medium` |
| **Robot** | `robot` | none: espeak | none |

Kokoro is used when it is installed, otherwise piper. Norwegian and Polish have piper voices only.

Under the character grid in Settings → Look, **Voice for the …** sets a preset for that character alone
(`voice_by_character`). Choose **My voice** to use the preset from the Voice tab.

**Language.** Settings → Voice → **Language** (`language`) supports `en` (English, default), `nb` (Norsk)
and `pl` (Polski). `voice_by_lang` remembers the preset you picked in each language.

**Skins and colours.** In Settings → Look:

- **Colours:** tap any part in the preview (body, either pupil, either eye white, or the skin) and pick a colour with
  the colour square, the hue slider, a hex code, the swatches or your recent colours. **Follow desktop theme** is on by
  default (`look.follow_theme`) and tracks your Omarchy theme until you pick a colour by hand. Turn off **Matching
  eyes** (`look.link`) to give it two different eyes. **🎲 all** rolls a whole new look; **Surprise me** (`look.random`) does it
  every time it appears.
- **Skins:** `none`, `halo`, `crown`, `sprout` or `bow` (plus any prop from an enabled [plugin](#plugins) as
  `plug:<id>`). The Robot character fits `none`, `halo`, `bow` and plugin props.
- **Typing:** `/skin halo`, `/body #c9a8f0`, `/eyes pink`, `/whites mint`, `/pupils circle`.

## ElevenLabs

Local voices (`kokoro` → `piper` → `espeak`) run on your machine by default. ElevenLabs is an optional cloud voice in
Settings → Voice → **ElevenLabs**.

> [!IMPORTANT]
> When ElevenLabs is on, the text he speaks leaves your machine and goes to ElevenLabs.

**Key file rules** (`app/eleven.py`):

- The file path comes from `eleven_key_file` in `~/.config/nixi-companion/config.json`, which defaults to
  `/run/agenix/api-elevenlabs`.
- Its real path (after resolving symlinks) must live under `/run/agenix`, `/run/agenix.d`, `/run/secrets` or `/run/secrets.d`.
- It must be a regular file (`1` to `256` bytes), owned by `root` or by your user, and readable by you.
- Its contents (trimmed) must be `16` to `128` characters of `A-Z`, `a-z`, `0-9`, `_` or `-`.

Never put the key inline in a `.nix` file: anything in `/nix/store` is world-readable. With agenix:

```nix
{
  # agenix -> /run/agenix/api-elevenlabs (the default eleven_key_file)
  age.secrets.api-elevenlabs = {
    file = ../secrets/elevenlabs.age;
    owner = "<your-user>";
  };
}
```

With sops-nix (NixOS module), extend an existing setup where `sops.defaultSopsFile` (or a `sopsFile`) already holds a
key `api-elevenlabs` whose value is the raw API key:

```nix
{
  # sops-nix (NixOS module) -> /run/secrets/api-elevenlabs, a file in /run/secrets.d/<generation>/
  sops.secrets.api-elevenlabs = {
    owner = "<your-user>";        # sops-nix defaults to root:root 0400, which he can't read
  };
}
```

Then set `"eleven_key_file": "/run/secrets/api-elevenlabs"` in `~/.config/nixi-companion/config.json`. Only the default
`/run/secrets` mount is supported; `neededForUsers` secrets (`/run/secrets-for-users.d`) and a custom mount point are not.
The Home Manager sops-nix module, whose secrets live under the user runtime dir, isn't supported either.

**Turning it on:**

1. Open Settings → Voice → **ElevenLabs**. The key line says “API key ready.” when the key file passes the rules above, and “No API key found.” when it does not.
2. Tick **I understand — send spoken replies to ElevenLabs**, then turn on **Use ElevenLabs** (`eleven_on`).
3. Pick a voice under **Voices** and press **Choose** (`eleven_voice`).
4. Set **Daily character cap** (`eleven_daily_chars`, default `20000`, from `1000` to `500000`) and **Fallback voice**
   (`tts_fallback`, default `"auto"`). When you hit the daily cap or ElevenLabs is unreachable, he falls back to the
   local voice automatically.

## The fleet board

He can show a board with your other machines on your tailnet (load, memory, disks, network rates, NixOS generation and
failed services) when you say "system status" or "nixi status", or through a stage plugin with `reads: ["peer-status"]`.

1. On each other machine, enable the status service from this flake (`nixosModules.status`):

   ```nix
   {
     services.tailscale.enable = true;          # required by the module
     services.nixi-status = {
       enable = true;
       address = "100.x.y.z";                   # this host's own tailnet address
       allowedCallers = [ "100.x.y.z" ];        # the desktops allowed to ask; a non-empty list of tailnet addresses
       tokenFile = "/run/agenix/nixi-status-token";
       port = 9188;                             # the default
     };
   }
   ```

2. On your desktop, list those machines in Home Manager under `services.nixi.companion.peers` and point `peerTokenFile`
   at the same secret:

   ```nix
   {
     services.nixi.companion = {
       peers = [
         { name = "<other-host>"; address = "100.x.y.z"; port = 9188; }
       ];
       peerTokenFile = "/run/agenix/nixi-status-token";
     };
   }
   ```

   Every `address` must be a Tailscale IPv4 address in `100.64.0.0/10`, not a host name. `services.nixi-status` also refuses `100.100.100.100` (the MagicDNS address), and the companion refuses it too.
   `peerTokenFile` must be a runtime path such as `/run/agenix/...` or `/run/secrets/...`, never a `/nix/store` path,
   and is required whenever `peers` is non-empty. Home Manager writes `~/.config/nixi-companion/peers.json`.

3. Open Settings → **Plugins** and turn on **Other machines** (`peers_on`). The switch only shows when `peers` is set.

## Nixi visits

Ask “which machine is free”, “tell razer the build is done” or “tell me when razer is back”. A build note uses a fixed phrase and waits quietly on the other machine until it can be shown. Say “stop waiting for razer” to cancel a return visit. A wait also ends after 24 hours, when visits are switched off or when Nixi restarts.

Say "ask razer what the load is", "is razer ok" or "which version is razer on" (with the name of one of your machines), in
English, Norwegian or Polish. That machine's Nixi turns up in a small window beside yours, answers in a voice of its own, and
leaves its numbers behind as a card. The first visit of the day opens with a call; later ones go straight to the answer. A click,
"stop", "wait" or a new question ends it. No AI is involved, and ElevenLabs never gets the visitor's words.

On the other machine your Nixi looks in for six seconds, with one line about what you asked. It makes no sound there. During a
meeting, in fullscreen or on the lock screen nothing shows; one line about it follows afterwards.

**What crosses:** the name of the question, the numbers (processor and memory, the fullest disk, how long it has been on, its
version, and up to three names of failed services) and how each Nixi looks (character, colours, the name of a built-in voice).
**What never crosses:** sound, pictures, the clipboard, mail, messages, memory, window titles and files. The answer is
shown and spoken only: it never reaches your agent and approves nothing. Four commands can cross as well, but only when the
other machine's setup lists them: see [Asking another machine to do something](#asking-another-machine-to-do-something).

**The machine that is visited** runs a small door of its own (`nixosModules.visit` in this flake). It listens on the tailnet only,
answers only the callers on its list, and passes the question to Nixi through a local socket. Nixi itself stays on `127.0.0.1`.

1. Make one key for each pair of machines and store it with your secrets on both, for example with:

   ```bash
   openssl rand -hex 32
   ```

2. Enable the door:

   ```nix
   {
     services.tailscale.enable = true;          # required by the module
     services.nixi-visit = {
       enable = true;
       address = "100.x.y.z";                   # this host's own tailnet address
       user = "<your-user>";                    # the desktop user whose Nixi answers
       callers = [
         { name = "<other-host>"; address = "100.x.y.z"; keyFile = "/run/agenix/<the-pair's-key>"; }
       ];
       port = 9189;                             # the default
     };
   }
   ```

**The machine that asks** needs two more fields on that machine's entry in `~/.config/nixi-companion/peers.json` (see
[The fleet board](#the-fleet-board)): `"visit_port": 9189` and `"visit_key_file": "/run/agenix/<the-pair's-key>"`. When Home Manager
writes that file, they have to come from its options. An entry without them still gets you the numbers from `nixi-status`,
without a visitor.

Then turn on **Nixi visits** (`visits_on`) in Settings → **Plugins** on both machines. **Show the visitor** (`visit_scene`) off keeps
the words and the card and leaves out the characters. **May ask this machine** has a switch for each machine (`visits_off`).

**To withdraw a machine's access,** switch it off under **May ask this machine**, or remove it from `callers` and delete the
pair's key. The other pairs keep working.

### Asking another machine to do something

"Ask razer to lock its screen", "pause the music on razer", "restart nixi on razer", "put razer to sleep": razer's Nixi turns up,
says what it will do, does it, and says how it went. These four are all there is. No other command, text or file can be sent.

**Razer decides.** Nothing works until razer's own setup lists a command, with one of two settings:

- `ask`: a card appears on razer, and only a real click on **Allow** starts it. A key press, a spoken "yes" or a program's click
  doesn't. After a minute without an answer, or when nobody can click (locked, in a meeting, hidden), nothing happens.
- `allow`: it runs at once, also while the screen is locked. Only `lock` and `pause` can have this.

```nix
services.nixi-visit.callers = [
  {
    name = "<other-host>";
    address = "100.x.y.z";
    keyFile = "/run/agenix/<the-pair's-key>";
    commandKeyFile = "/run/agenix/<a-second-key>";   # another key than keyFile; the build checks it
    commands = { lock = "allow"; pause = "allow"; restart-nixi = "ask"; suspend = "ask"; };
  }
];
```

The machine that asks gets `"command_key_file": "/run/agenix/<a-second-key>"` beside `visit_key_file` in its `peers.json`.
Without it, these sentences are ordinary speech.

Good to know:

- "Stop", a click or a new question calls off a command that still waits for a click. What has started is not undone.
- Each request runs at most once. If the answer gets lost, your Nixi says it doesn't know, and does not try again.
- A machine that sleeps can't be woken from the other one.
- Settings → **Plugins** → **Asked to do here** lists the last 20 requests, refused ones included. Nixi keeps the last 200.
- Switching **Nixi visits** off, or off for one machine, stops its commands too.
- **The limit of this:** only your own words in Nixi's window start a command, and an agent has no tool for it. But an agent or
  program that runs as you on the asking machine can read the command key and send a request itself. With the settings above it
  could lock the other screen or pause its music. Everything else still needs a click there. Use `ask` for all four, or list
  none, if that is too much.

### Why is the fan loud?

Say “ask razer why its fan is loud”. It uses the existing visit key and needs the newer door and Nixi on the other machine.
Razer shows processor and memory use, processor and graphics temperatures, fan speeds and up to three busy program names
with their processor shares. Missing readings are left out. Someone on Razer must click **Allow** before any reading goes
to Claude. Program arguments, windows, files and user names are never included.

The answer stays in a card with the machine's name, the readings and when they were taken. Nixi says “I've written it down.”
You can read the answer with **Show the visitor** off. From the notch, expand Nixi to read the card. Stop or close the waiting
window to call it off. A locked screen, a meeting or switching visits off also ends the request.

Razer needs Claude Code with safe mode. Nixi starts a fresh run with no tools, MCP servers or session history. The machine's
Claude admin policy still applies, including its hooks. The readings and answer live in memory and are never spoken or saved
by Nixi.

## Plugins

Companion plugins live in Nix via `services.nixi.companion.plugins` or in `~/.local/share/nixi-companion/plugins/`. He
never downloads plugins from the network. For a step-by-step walkthrough and template for making and sharing one, see
[the `nixi-plugin` skill](../skills/nixi-plugin/SKILL.md).

```nix
{
  services.nixi.companion.plugins = [
    inputs.nixoarchy-snowflake.legacyPackages.${pkgs.stdenv.hostPlatform.system}.examples.party-hat-plus
    (inputs.nixoarchy-snowflake.lib.${pkgs.stdenv.hostPlatform.system}.mkCompanionPlugin {
      src = ./my-plugin;
      pname = "my-plugin";
    })
  ];
}
```

A plugin folder has a `plugin.json` (`"api": 1`, `"id"`, `"name"`, `"version"`, and an optional `"description"`) and any of
six parts. `mkCompanionPlugin` checks the manifest when it builds, so a bad one fails the build.

- **`quips`:** the path of a JSON file with extra lines for the little jokes, keyed `break`, `welcome`, `ram`, `cpu`,
  `rain`, `snow`, `night`, `party`, `coding` and `done`. Each key holds a list of strings.
- **`prop`:** an SVG `file`, an `anchor` of `head`, `left`, `right` or `base`, and an optional `layer` of `front` or
  `back`. It appears in Settings → Look → Skin as `plug:<id>`.
- **`character`:** a whole body you pick in Settings → Look → Character as `plug:<id>`. It has a `label` (at most 20
  characters), `template` (only `"round"`, which supplies every size and position), `fill` (one `#rrggbb`), `back` and
  `front` (SVG files in the folder, drawn behind and in front of the face), `fits` (the skins it can wear, a subset of
  the template's) and an optional `private`. The art follows the same limits as a prop (flat colours only). Each file's
  `viewBox` is fitted to the body box, so draw with `viewBox="-96 -120 192 220"` (the face sits near 0,0); anything
  outside it is cut off. A tiny
  example: a plain circle with two dots for eyes. Turning the plugin on is allowed to add it; choosing it in Look is
  your consent.
  - A `private` character is for art that must stay yours. It loads only from `~/.local/share/nixi-companion/plugins/`,
    never from the package directory or the Nix store, and only if the folder and its files are yours alone: run
    `chmod -R go= <folder>`. Its errors are fixed sentences and its art is never logged. The rule: **never name a private
    folder in any Nix expression**, and keep it out of every repo; a Nix build of a `private` plugin fails on purpose.
- **`notifications`:** a list of `{ "app": …, "category": … }` or `{ "host": …, "category": … }`. The category is `mail`,
  `chat` or `feed`.
- **`reactions`:** a list of `{ "app": …, "reaction": … }` or `{ "host": …, "reaction": … }`. The reaction is `notice`
  or `music`.
- **`stage`:** a program that fills the board under him. It has `phrases` (what you say to open it) and `argv` (the
  program and its words, run without a shell), and optionally `hint`, `network`, `cache_seconds`, `reads`
  (`system-status`, `peer-status` and/or `phone-status`) and `config`. `phone-status` gives the program `phone`, a list of `{name, online, battery, charging}` for your devices (no ids, numbers or texts, and only while Phone is on); it can't be combined with `network`, and a gauge host name made from a device name must fit `[A-Za-z0-9._-]{1,32}`. With `config`, the plugin's `defaults.json` becomes a settings
  file in `~/.config/nixi-companion/plugin-config/<id>.json`. A stage program runs in a `bwrap` sandbox, and a plugin
  that uses the network also needs `pasta`.

Every plugin starts off. Turn it on in Settings → **Plugins** (its own tab). A plugin that runs a program asks for your
permission there. One you declared in Nix counts as allowed once you switch it on. A folder plugin in
`~/.local/share/nixi-companion/plugins/` is checked by a hash of its files: if the files change, it turns off and says
“Changed — check it again” until you allow it again. A deploy does not update copies in that folder.

## Nix options

All Home Manager options under `services.nixi.companion` (defined in nixi's `nix/hm-module.nix`):

| Option | Default | What it does |
|---|---|---|
| `services.nixi.companion.enable` | `false` | Install the `nixi-companion` launcher and point it at nixi's bridge |
| `services.nixi.companion.package` | `null` | The companion package from the `nixoarchy-snowflake` flake (`inputs.nixoarchy-snowflake.packages.${pkgs.stdenv.hostPlatform.system}.default`). Required when `enable = true` |
| `services.nixi.companion.peers` | `[ ]` | Other machines running `nixi-status` for the fleet board (written to `~/.config/nixi-companion/peers.json`, only when non-empty) |
| `services.nixi.companion.peers.*.name` | *(required)* | Short label shown on the board |
| `services.nixi.companion.peers.*.address` | *(required)* | Tailnet IPv4 address in `100.64.0.0/10`, not a host name (the companion refuses any address outside the tailnet) |
| `services.nixi.companion.peers.*.port` | `9188` | TCP port of `nixi-status` on that host (`1`–`65535`) |
| `services.nixi.companion.peerTokenFile` | `null` | Runtime path to the shared token file (e.g. `"/run/agenix/nixi-status-token"`). Required when `peers` is non-empty; must not be in `/nix/store` |
| `services.nixi.companion.plugins` | `[ ]` | Plugins (a package, or a path to a plugin folder), linked into the companion package at build time, so what he can load is fixed when you build. Every plugin starts off until you turn it on in Settings → Plugins |
| `services.nixi.companion.commandDone.enable` | `false` | A “done” notification when a long shell command finishes in a terminal you are not looking at. Needs `programs.bash.enable` and/or `programs.zsh.enable` |
| `services.nixi.companion.commandDone.seconds` | `30` | The shortest command, in seconds, that earns a notification (any positive integer) |

## Settings reference

The companion stores its settings in `~/.config/nixi-companion/config.json`. The agent, model, reasoning effort and
trust level come from nixi's own config (`agent`, `model`, `reasoningEffort`). User-facing keys and their defaults from
`DEFAULTS` in `app/server.py`:

| key | default | what it does |
|---|---|---|
| `port` | `47777` | Local port for the companion HTTP server on `127.0.0.1` |
| `language` | `"en"` | Spoken and UI language (`"en"`, `"nb"`, `"pl"`) |
| `wake_word` | `true` | Listen for "Hey Nixi" |
| `listen_on_show` | `false` | Start listening as soon as the window pops up |
| `barge_in` | `true` | Stop speaking when you say "stop" or "Hey Nixi" |
| `follow_up` | `4` | Seconds after he finishes speaking that he still listens without "Hey Nixi" (`0` = off) |
| `turn_wait` | `"normal"` | How long a pause ends your turn: `"relaxed"`, `"normal"` or `"quick"`. Quick answers sooner but may cut you off mid-thought |
| `stt_early` | `"auto"` | Transcribe during a short pause so the text is ready sooner: `"auto"` (only with an NVIDIA GPU), `"on"` or `"off"` |
| `noise_escape` | `false` | End the turn when only a steady noise (a fan, a hum) is left after you spoke. A short pause over room noise can end the turn |
| `ptt_hotkey` | `"Ctrl+Alt+Space"` | Hold this anywhere to talk, let go to send. Bind `nixi-companion ptt-down` and `ptt-up` to it |
| `mic_auto` | `true` | Keep your voice at a level he hears well: boost it when it comes in quiet, undo that when it clips |
| `mic_device` | `""` | The input to record from. Empty is automatic: the system's default, or another microphone when the default is a Bluetooth headset's, whose sound gets dull when its microphone is used; `nixi-companion doctor` lists them |
| `mic_cmd` | `""` | An optional recorder of your own. It must write raw s16le, 16 kHz, mono to stdout |
| `camera` | `false` | Let him take a webcam picture when you ask (see Camera). Only a JSON `true` turns it on |
| `camera_device` | `"/dev/video0"` | The webcam: `/dev/videoN` or a `/dev/v4l/by-id/…` path. This machine only, never shared |
| `whisper_model` | `"auto"` | Speech-to-text model: `"auto"` (`small.en` on an NVIDIA GPU, `base.en` on CPU), or pin `tiny.en`, `base.en`, `small.en` or `medium.en` |
| `whisper_device` | `"auto"` | `"cpu"` keeps speech-to-text on the CPU. Anything else uses an NVIDIA GPU when there is one |
| `whisper_beam` | `5` | Beam size for speech-to-text decoding |
| `stt_prewarm` | `true` | Load the speech model when he starts, not at your first word (with the wake word on, it loads at start anyway) |
| `stt_hint` | `"Hey Nixi, Claude, ..."` | Vocabulary hint passed to Whisper. The folders of running herdr agents, saved projects and fleet peers are added on their own; add other names here |
| `tts` | `"auto"` | Voice engine: `"auto"` (`kokoro` → `piper` → `espeak`), `"kokoro"`, `"piper"`, `"espeak"`, `"elevenlabs"`, `"off"` |
| `tts_fallback` | `"auto"` | Local fallback engine when ElevenLabs fails or hits the daily cap (`"auto"`, `"kokoro"`, `"piper"`, `"espeak"`) |
| `voice` | `"girl"` | Voice preset (`"girl"`, `"cute"`, `"guy"`, `"deep"`, `"british"`, `"story"`, `"robot"`) |
| `voice_by_lang` | `{}` | Remembered voice preset per language (`{"en": "girl", ...}`) |
| `voice_by_character` | `{}` | Voice preset override per character (`{"robot": "robot", ...}`) |
| `piper_voice` | `""` | Explicit piper `.onnx` voice path or name (overrides preset) |
| `espeak_voice` | `"en-us"` | Voice name passed to `espeak-ng` |
| `eleven_on` | `false` | Send spoken replies to ElevenLabs |
| `eleven_voice` | `""` | Selected ElevenLabs voice ID |
| `eleven_daily_chars` | `20000` | Daily character limit for ElevenLabs (`1000`–`500000`) |
| `speak_max_chars` | `600` | How many characters of a reply he speaks at most |
| `full_text` | `true` | Show everything you said in the caption (the end of it, wrapped) instead of one cut-off line |
| `sfx` | `true` | Play UI sound effects |
| `cpu_split` | `true` | Run his face (the window) and his voice and brain (the server) on separate CPU cores (4 or more cores only) |
| `agent_voice_mute` | `[]` | Terminal agents whose `agent-say` spoken summaries are muted (`"claude"`, `"codex"`, `"agy"`) |
| `presence` | `"orb"` | Window mode: `"orb"` (floating character) or `"bar"` (screen-edge notch) |
| `bar_edge` | `"top"` | Screen edge for the notch (`"top"`, `"bottom"`, `"left"`, `"right"`) |
| `hover` | `false` | Hover mode: become the mouse cursor until called |
| `card_text` | `1.0` | Size of the text on his cards, from `0.6` to `2.0`. `nixi-companion text up\|down\|reset` changes it |
| `click_through` | `false` | Let clicks on the transparent space around him pass through to the window behind |
| `follow_focus` | `false` | Move to whichever monitor has the focused window |
| `step_aside` | `true` | Slide out of the way while nixi's card is open |
| `idle_mode` | `"shrink"` | What he does when idle: `"off"` (stay), `"shrink"` (peek at the edge) or `"doze"` |
| `look` | `{}` | Look settings object (`character`, `body`, `pupL`, `pupR`, `whiteL`, `whiteR`, `skin`, `skinColor`, `link`, `random`, `follow_theme`; set in Settings → Look) |
| `eye_color` | `"#3e5993"` | Default pupil colour |
| `eye_white` | `"#ffffff"` | Default eye-white colour |
| `pupil_style` | `"slit"` | Pupil shape (`"slit"`, `"circle"`, `"dot"`) |
| `code_panel` | `true` | Show the mini terminal while the agent works |
| `code_face` | `"you"` | Which way the terminal faces: `"you"` (readable) or `"him"` (you see the back, mirrored) |
| `answer_stages` | `true` | A window beside him with the commands, the facts or what else he looked up; off means captions only |
| `peers_on` | `false` | Let plugins show your other machines' status (the **Other machines** switch in the Plugins tab) |
| `visits_on` | `false` | Ask another machine's Nixi, and let other machines ask this one (see [Nixi visits](#nixi-visits)) |
| `visits_off` | `[]` | The machines that may not ask this one |
| `visit_scene` | `true` | Show the visiting characters; off means only the words and the card |
| `phone_on` | `false` | Your phone on Nixi: calls, messages and notifications (Settings → **Phone**, see [Your phone](#your-phone)) |
| `phone_screen_on` | `false` | Operate the phone's screen through Omarchy Phone (see [Operate the phone's screen](#operate-the-phones-screen)) |
| `mail_on` | `false` | Show your mail on a board and answer it, in Nixi mode (Settings → Look → **Mail**) |
| `agent_approvals` | `false` | Approve other agents' commands in Nixi, click only (see [Approve or deny](#approve-or-deny-from-nixi-codex)) |
| `whatsapp_on` | `false` | WhatsApp on Nixi. Needs the nixi module option first (see [WhatsApp](#whatsapp)) |
| `notify_done` | `true` | A desktop notification when a long task finishes while he is hidden |
| `popup_done` | `false` | Pop back up when a long task finishes while he is hidden |
| `proactive` | `false` | The **Desktop companion** master switch |
| `notifications_takeover` | `false` | Show desktop notifications through him instead of the shell's popups |
| `notify_details` | `false` | Show the notification sender and body text (when off, only kind and app) |
| `notify_sound` | `true` | Play a short sound for notifications shown through him |
| `notify_speak` | `["meeting"]` | The kinds of notification he reads out loud (Settings → Look → **Say out loud**) |
| `notify_speak_subject` | `false` | Include the mail subject when speaking mail notifications |
| `ambient_system` | `true` | A mark on his tip when a user service fails, and a glint after each new NixOS generation (local) |
| `ambient_calendar` | `false` | Next calendar item (uses `gog`): ten minutes before, a calendar mark and the title |
| `ambient_weather` | `false` | Weather look (uses omarchy weather): frost on his tips below 0 °C, a slight thaw above 28 °C |
| `look_meeting` | `false` | A tie while you're in a meeting: Meeting Mode, a MeetingAI recording, or a calendar meeting in progress |
| `look_music` | `false` | Headphones while a player is playing |
| `look_beat` | `false` | Pulse to the beat: he listens to what is playing (not your mic) while music plays |
| `look_fullscreen` | `false` | Shades while a window is fullscreen |
| `look_coding` | `false` | Glasses after a minute in a terminal or editor. Only the kind of window is checked, never its title |
| `look_night` | `false` | Wear a nightcap between 23:00 and 05:00 |
| `look_weather` | `false` | Weather above his head: a rain or snow cloud, sun, moon and clouds, and (with a place set) a scarf and beanie when it is cold |
| `look_party` | `false` | A party hat on New Year, Christmas, and birthdays in your calendar (needs the calendar on) |
| `react_load` | `false` | A sweat drop when the CPU works hard for a while; a word when memory runs low |
| `react_break` | `false` | After an hour unlocked he suggests a stretch. A lock of five minutes or more counts as a break |
| `react_welcome` | `false` | After half an hour away: how many notifications came in, and your next meeting if the calendar is on |
| `react_quips` | `false` | Now and then a short line about the weather, the hour or a long session. Never spoken |
| `connectors` | `[]` | With Light mode (`lean`) on, the MCP servers and claude.ai connectors Claude may still load, by the name `claude mcp list` prints (`"claude.ai Spotify"`). Up to 20. Set in Settings → Brain |
| `nixi_lean` | `false` | Nixi mode only: Light mode for the chats nixi's bridge starts (the same few tools, plus the picked `connectors`). From the next new chat. Set in Settings → Brain |

### Connectors in Light mode

Light mode loads no MCP servers or claude.ai connectors. Tick some under Settings → Brain → Connectors in Light mode
and only those load:

- **Size:** each one makes every chat bigger. Spotify adds about 7k tokens, Google Calendar or Drive about 13k, on top
  of Light mode's 16k. Light mode off loads everything, about 49k.
- **Per folder:** the list comes from `claude mcp list` in the chat's project folder. Until it is found for the current
  folder, when it fails, or when it is more than an hour old, no connector loads. A server you add is on the list (and
  so blocked unless you pick it) from the next check, at most an hour later.
- **Trust:** "Ask me first" asks before each connector action runs. "Just do it" runs them without asking.
  "Look, don't touch" never gets them in Light mode.
- **Sign-in** stays with Claude: a connector that shows "needs sign-in" is fixed in Claude Code, not here.

**In Nixi mode** Light mode has its own switch (`nixi_lean`, off by default) at the top of Settings → Brain, with the
same connectors list under it:

- **When:** it applies from your next new chat; a chat that has started keeps its tools.
- **Trust:** at Guide he gets no connectors. At Mechanic they follow your Mechanic setting: he asks first, unless you
  allowed everything.
- **nixi's own desktop control** (`ai-mirror`) is not a connector here: nixi attaches it at Mechanic whatever you pick.
  Its kill switch, **Super+Shift+Esc**, takes control back; with `nixi-companion cancel` bound to the same key it
  also ends his turn.
- **Where:** only the companion's Settings has the switch; nixi's own card starts its chats as before. It needs a nixi
  bridge with Light mode (olafkfreund/nixi-nixarchy#243); an older one ignores it.

### Desktop agent

In Nixi mode, **Settings → Desktop agent** shows a switch per installed desktop agent (`ai-mirror`, Omarchy). It appears
once a conversation has started (after your first message), because the bridge reports it.

- **When:** switching a desktop agent on applies to your next conversation (a running one keeps its tools); switching Omarchy off takes effect as soon as it is saved (while Nixi is answering, the save is refused: switch it off again when the reply ends).
- **Where it lives:** Nixi's bridge keeps the choice, so it survives a restart.
- **While a reply is running:** the switch says "still working on the last one".

### The agent's own desktop

With a nixi bridge that supports it, the agent can work on a desktop of its own and leave yours alone.

- **Asking first.** A card asks "Let the agent use its own desktop?" or "Let the agent control your screen?", and says how long it
  lasts: until the task ends, or for this conversation. Only a click allows it. Super+Shift+Esc takes it back and stops the
  task; he says so if something would not stop. Clicking him while he works ends the task, but not a
  permission given for this conversation.
- **Looking at it.** Say "show me what you're doing" or "show me the agent desktop"; "hide the agent desktop" puts it away. The
  right-click menu has the same switch. He does not show it in a meeting or a call, during do not disturb, on a locked screen or while
  something is full screen.
- **Signing in.** When the agent needs you to log in somewhere, it can ask with a card that shows the app and, when it is known, the
  site. Click **Show me**, sign in on the agent's desktop, then click **Done** or say "I'm done". **Not now** refuses. The check after
  Done skips password and code fields. ai-mirror and a Mechanic shell can still see that window: see the
  [security notes](../SECURITY.md).

## Commands

All subcommands handled by `bin/nixi-companion`:

| command | what it does |
|---|---|
| `nixi-companion` · `nixi-companion toggle` | show or hide the window |
| `nixi-companion show` · `nixi-companion hide` · `nixi-companion quit` | show, hide, or close the window |
| `nixi-companion actions` | open the same action picker as the Nixi Actions launcher entry |
| `nixi-companion listen` | pop up and start listening (bind this to a hotkey) |
| `nixi-companion ptt-down` · `nixi-companion ptt-up` | push-to-talk key press and release |
| `nixi-companion cancel` | stop his turn and his speech from anywhere, without showing him; does nothing if he is idle or not running (bind it next to ai-mirror's kill switch) |
| `nixi-companion hover` · `nixi-companion hover-on` · `nixi-companion hover-off` | toggle, turn on, or turn off hover mode |
| `nixi-companion monitor` | move to another screen (`next`, `prev`, `focused`, or an output name like `DP-1`) |
| `nixi-companion size up\|down\|reset` | change size by 10 percentage points or reset to 75%; bound to SUPER+CTRL+ALT+= → `up`, SUPER+CTRL+ALT+- → `down`, SUPER+CTRL+ALT+0 → `reset` in `nixos_config` (SUPER+ALT+-/= are Omarchy's window nudges) |
| `nixi-companion text up\|down\|reset` | change the size of the card text by 10 percentage points or reset to 100% (Size is Nixi's own size; the window follows the cards). In the page, Ctrl+= / Ctrl+- / Ctrl+0 do the same while Nixi has the keyboard, with or without Shift. From anywhere: SUPER+CTRL+ALT+SHIFT+= / - / 0 (Hyprland binds in `nixos_config`) |
| `nixi-companion attention` | receive a terminal agent alert (`--from claude\|codex\|agy --hook`) |
| `nixi-companion approve` · `nixi-companion result` | agent hooks (`--from codex`): ask for a click and report the result; see "Approve or deny from Nixi" |
| `nixi-companion doctor` | check the window, list your mics, record 3 seconds with a level meter and test the voice |
| `nixi-companion diagnostics` | print a setup report to paste when asking for help |
| `nixi-companion restart` | restart the background server and show him |
| `nixi-companion stop` | stop the background server and close the window |
| `nixi-companion log` | follow the server log (`~/.local/share/nixi-companion/server.log`) |
| `nixi-companion look` · `nixi-companion see` · `nixi-companion live` | screenshot and live-view commands (disabled in nixi mode) |
| `nixi-companion setup` | first-run setup for non-Nix installs (prints a note and exits under Nix) |
| `nixi-companion server` | *(internal)* run the background Python HTTP server |
| `nixi-companion render` | *(internal / troubleshooting)* set WebKit render mode (`default`, `nodmabuf`, `nocomp`) |
| `nixi-companion stress` | *(internal / troubleshooting)* run the voice stutter benchmark |
| `nixi-companion theme-changed` | *(internal)* reload the Omarchy desktop theme colours |

In the typing box: `/new` `/mechanic` `/guide` `/hover` `/voice` `/skin <name>` `/body <colour>` `/eyes <colour|random>`
`/whites <colour|random>` `/pupils <slit|circle|dot>` `/mute` `/stop` `/hide` `/settings` `/status`

## Linux desktops

| desktop | what it is |
|---|---|
| **Wayland with layer-shell**: Hyprland, sway, KDE Plasma, river, niri, Wayfire, labwc, COSMIC… | a true overlay, like a bar or a notification: above every app on every workspace, never tiled, no taskbar entry |
| **GNOME (Wayland)** | no layer-shell, so it runs through XWayland as an always-on-top window on every workspace |
| **X11**: i3, bspwm, Openbox, XFCE, Cinnamon, MATE, KDE on X11… | an always-on-top borderless window on every workspace |

It starts in the bottom-right corner; drag it anywhere and it remembers the spot. To be see-through on a bare X11
window manager you need a compositor running, e.g. `picom`.

**Bind a hotkey** to `nixi-companion listen`:

| desktop | how |
|---|---|
| Hyprland | `bind = SUPER, A, exec, nixi-companion listen` in `~/.config/hypr/hyprland.conf` |
| sway / i3 | `bindsym $mod+a exec nixi-companion listen` in your config |
| GNOME / KDE / XFCE / Cinnamon | Settings → Keyboard → Shortcuts → add a custom shortcut that runs `nixi-companion listen` |

`NIXI_COMPANION_NO_LAYER=1 nixi-companion` skips the overlay and uses a normal always-on-top window.
`NIXI_COMPANION_BROWSER=1 nixi-companion` opens it in a plain browser app window instead (handy if WebKitGTK misbehaves).

### Search Nixi actions from Omarchy

Search for **Nixi Settings**, **Nixi History**, or **Nixi Voice Mute Toggle**
in Omarchy. Their companion shortcuts are **Ctrl+,**, **Ctrl+H**, and
**Ctrl+M**, respectively. The menu opens the native companion if needed.
The type box also offers these actions in browser mode.

The shared Nixarchy configuration can add the rows with
`programs.nixarchy.menu.extraEntries`. For a standalone Omarchy install made
with `./install.sh`, merge these entries into your existing
`~/.config/omarchy/extensions/omarchy-menu.jsonc` object. The marker check
keeps the menu from probing an older launcher.

```json
{
  "setup.nixi-companion": {
    "label": "Nixi Companion",
    "icon": "󰙴"
  },
  "setup.nixi-companion.settings": {
    "label": "Nixi Settings · Ctrl+,",
    "aliases": ["settings", "preferences"],
    "description": "In Nixi: Ctrl+,",
    "when": "test -f \"${XDG_DATA_HOME:-$HOME/.local/share}/nixi-companion/app/desktop-actions-v1\" && \"$HOME/.local/bin/nixi-companion\" action --available",
    "action": "test -f \"${XDG_DATA_HOME:-$HOME/.local/share}/nixi-companion/app/desktop-actions-v1\" && \"$HOME/.local/bin/nixi-companion\" action settings"
  },
  "setup.nixi-companion.history": {
    "label": "Nixi History · Ctrl+H",
    "aliases": ["history", "past chats"],
    "description": "In Nixi: Ctrl+H",
    "when": "test -f \"${XDG_DATA_HOME:-$HOME/.local/share}/nixi-companion/app/desktop-actions-v1\" && \"$HOME/.local/bin/nixi-companion\" action --available",
    "action": "test -f \"${XDG_DATA_HOME:-$HOME/.local/share}/nixi-companion/app/desktop-actions-v1\" && \"$HOME/.local/bin/nixi-companion\" action history"
  },
  "setup.nixi-companion.mute": {
    "label": "Nixi Voice Mute Toggle · Ctrl+M",
    "aliases": ["mute", "unmute", "silence"],
    "description": "In Nixi: Ctrl+M",
    "when": "test -f \"${XDG_DATA_HOME:-$HOME/.local/share}/nixi-companion/app/desktop-actions-v1\" && \"$HOME/.local/bin/nixi-companion\" action --available",
    "action": "test -f \"${XDG_DATA_HOME:-$HOME/.local/share}/nixi-companion/app/desktop-actions-v1\" && \"$HOME/.local/bin/nixi-companion\" action mute"
  }
}
```

## Starting at login

Start it from your session config, for example `exec-once = nixi-companion show` on Hyprland, or `exec nixi-companion show`
on sway / i3. The Nix module does not add a systemd unit or a bind for you.

## Troubleshooting

**Start with `nixi-companion doctor`.** It checks the window, lists your mics, records 3 seconds with a level meter, and
tests the voice. To share a report when asking for help, run `nixi-companion diagnostics`. Logs:
`nixi-companion log`.

Diagnostics includes the running build revision, enabled plugin IDs and versions, and the latest request's input type
and route. Timing is measured from input completion to transcript, first visible result and first audio, as applicable.
The report identifies skipped and unavailable stages. The timing sample stays in memory and contains no prompt or reply.

**Secrets are scrubbed from the report**, both from `nixi-companion diagnostics` and from Settings → More → **Copy
diagnostics**. Each one is replaced in place with `<secret>`, so the line around it stays readable:

- API keys and tokens in the shapes he knows (AWS, GitHub, `sk-…`, Slack, Google), private key headers, and anything
  after `Bearer`;
- the value after `Authorization:`, and after `password`, `passwd`, `token`, `secret`, `api-key` or `x-api-key`
  followed by `=` or `:`. The label stays;
- the `user:password@` part of a URL. The host stays;
- signed URL values: `sig`, `signature`, `token`, `key`, `access_token`, and the `X-Amz-` and `X-Goog-` signature and
  credential fields. The parameter name stays;
- JWTs;
- any other run of 40 or more key-like characters.

Git commit ids, Nix store paths and `sha256-…` hashes are kept, so the report still says which build you run. Your
home folder is shown as `~`. Read the report before you paste it anyway: a secret in a shape he does not know can
get through.

- **It can't hear you:** run `nixi-companion doctor` and keep talking for the 3 seconds. **"NO VOICE … only background
  noise"** means the mic sends no voice: it is muted on the headset, or it is not the mic you are talking into. Pick
  the right one in Settings → Voice.
- **Can't click something under it:** turn on Settings → Look → "Click through around him". In the top bar only the
  area around the eyes takes clicks anyway.
- **The agent doesn't answer:** check that nixi works on its own (`nixi --tui`). A fatal bridge error closes the bridge;
  the next message starts a new one.
- **Speech stutters:** run `nixi-companion stress`. If it says the voice is too slow for the computer, pick a lighter one.
- **It doesn't stay on top / looks like a normal window:** run `nixi-companion doctor`; the first lines say whether it
  is an overlay here and why not. If it can't be an overlay it uses XWayland instead, so XWayland needs to be available.
- **It flashes and disappears:** WebKit is crashing on your GPU driver (common on NVIDIA + Wayland). The launcher
  retries with safer render modes. Pick one yourself with `nixi-companion render nocomp`, or reset with
  `nixi-companion render default`.
- **"camera in use" or "no camera found":** another app holds the webcam (close the call app's camera), or
  `camera_device` points at the wrong device; `v4l2-ctl --list-devices` lists them.
- **Black box around it:** nothing is doing transparency. On a bare X11 window manager start a compositor (`picom`).
- The voice is played by the server straight to PipeWire/Pulse (`paplay` or `aplay`). `"voice_out": "page"` in the
  config plays it in the window instead.

## How it works

```
 your mic ──► speech-to-text ──► nixi bridge ──► the agent ──► its voice ──────► your speakers
              (faster-whisper)   (trust rules)                  (kokoro/piper/
                                                                 espeak/ElevenLabs)
```

The server records the mic itself (PipeWire / Pulse / ALSA), speech-to-text is
[faster-whisper](https://github.com/SYSTRAN/faster-whisper), the local voice is Kokoro, piper or espeak-ng (or
ElevenLabs when enabled), and every request goes to the agent through nixi's bridge on your machine. The bridge's events
(text, tool, permission, notice, done, error, fatal) drive the face. The server only listens on `127.0.0.1` behind a
per-launch token, so nothing else on your network can talk to it.

### The app icon

`app/static/icon.png` is used three times: in desktop notifications (`notify-send -i` in `app/server.py`), as the
launcher icon (`nix/package.nix` installs it as `hicolor/512x512/apps/nixi-companion.png`), and as the page's favicon.
It is a picture of the face drawn by `miniNixi()` in `index.html` with the default look. Nothing updates it
automatically, so if the face changes, render it again: load the page headless, hide everything else, and draw one
face into a 512×512 transparent SVG. The viewBox `-150 -150 300 300` fits the lambdas.

```bash
S=$(mktemp -d); R=$PWD/app/static
sed "s|<head>|<head><base href=\"file://$R/\">|" $R/index.html > $S/icon.html
cat >> $S/icon.html <<'EOF'
<script>setTimeout(()=>{ for(const e of document.body.children) e.style.visibility='hidden';
  document.documentElement.style.background=document.body.style.background='transparent';
  const s=document.createElementNS('http://www.w3.org/2000/svg','svg');
  s.setAttribute('viewBox','-150 -150 300 300'); s.setAttribute('width',512); s.setAttribute('height',512);
  s.style.cssText='position:fixed;left:0;top:0;visibility:visible;z-index:99999';
  document.body.appendChild(s); miniNixi(s,curLook(),false); },500);</script>
EOF
chromium --headless=new --disable-gpu --hide-scrollbars --allow-file-access-from-files \
  --default-background-color=00000000 --window-size=512,512 --virtual-time-budget=3000 \
  --screenshot=$R/icon.png "file://$S/icon.html"
```

---

<p align="center"><a href="../README.md">← Back to the README</a></p>
