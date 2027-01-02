# A tour of Nixi

Nixi is a small snowflake that sits on your desktop. You talk to him or type to him, and he passes your words to his agent (in Nixi mode, the agent behind nixi's bridge). He also keeps you posted: he can read the time, set timers, control your music, show notifications, and tell you when a long task has finished.

This page walks through what he can do: his faces, the features, the example plugins, how speech works and everything you can say, the ai-mirror desktop control, the keys, and the settings. It is written from the code on `main`. The [Nixi guide](GUIDE.md) has the full setup and troubleshooting, and the [README](../README.md) has the first steps.

**Nixi mode.** Most of this page applies to every build. Where a feature is limited in Nixi mode (the build that talks to the agent only through nixi's bridge), the text says so. The main limits there are: no live view of your screen, no whole-screen pictures, no model picker, none of the companion's own trust or root modes (nixi's Guide and Mechanic apply instead), no switching project folders, and no listing or forgetting of memory by voice.

## Faces

Nixi is a snowflake by default. You can pick any of twelve characters in Settings → Look → Character (`look.character`). Each has its own picture below. Not every skin or prop fits every character: the Robot, for example, fits halo, bow, scarf, tie, headphones, shades, glasses and plugin props, but not the crown or the sprout.

### Characters

**Snowflake** (`snowflake`, the default): a six-armed snowflake with two big eyes in the middle.

![Snowflake](media/char-snowflake.png)

**Terminal** (`terminal`): a green-screen computer terminal on a stand.

![Terminal](media/char-terminal.png)

**Robot** (`robot`): a boxy robot head with an antenna on top.

![Robot](media/char-robot.png)

**Devil** (`devil`): a round red devil with horns and a pitchfork.

![Devil](media/char-devil.png)

**Einstein** (`einstein`): a round head with white hair and a moustache.

![Einstein](media/char-einstein.png)

**Skull** (`skull`): a cartoon skull.

![Skull](media/char-skull.png)

**Moth** (`moth`): a moth with a dark, coal-grey body.

![Moth](media/char-moth.png)

**Deep-Sea Diver** (`deep-sea-diver`): a diver with a brass-coloured body.

![Deep-Sea Diver](media/char-deep-sea-diver.png)

**Pocket Storm** (`pocket-storm`): a small storm in slate grey.

![Pocket Storm](media/char-pocket-storm.png)

**Porcelain Ghost** (`porcelain-ghost`): a ghost in ivory porcelain.

![Porcelain Ghost](media/char-porcelain-ghost.png)

**Ember** (`ember`): a glowing ember with a dark coal body.

![Ember](media/char-ember.png)

**Wax Seal** (`wax-seal`): a wax seal.

![Wax Seal](media/char-wax-seal.png)

### Moods and face tags

A mood is the look he has while a state holds: idle, listening, working and so on. A face tag is a short mood the agent adds to a reply to show how he says a sentence.

**Moods.** Set by what Nixi is doing. The mood key is what the page uses.

| Mood | What he looks like |
|---|---|
| `idle` | At rest. The default when nothing is happening. |
| `listening` | Eyes wide and tilted a little, while he listens to you. |
| `thinking` | Eyes up and to the side, while he works something out. |
| `reading` | Eyes sweep along lines of text. |
| `editing` | Squinting, concentrating. |
| `working` | An agent is at work. Calm and focused, no sweat. |
| `running` | Watching a terminal run something. |
| `searching` | Darting about, looking for something. |
| `looking` | Studying a screenshot or a picture you showed him. |
| `pleading` | Puppy eyes: asking whether he can. |
| `talking` | Speaking. |
| `worried` | Uneasy, for example while an agent holds your desktop. |
| `happy` | Smiling eyes. |
| `excited` | Star-shaped pupils, eyes a little bigger. |
| `love` | Heart-shaped pupils. |
| `wink` | One eye shut. |
| `curious` | One brow up, head tilted. |
| `surprised` | Wide eyes with dot pupils. |
| `confused` | Uneven brows and a tilted head. |
| `error` | Something went wrong. |
| `annoyed` | Heavy lids and a sideways look. |
| `sleepy` | Eyes shut to arcs. |
| `joy` | Beaming, with eyes like `^ ^`. |
| `sad` | Droopy, with a tear rolling down. |
| `scared` | Huge round eyes and trembling pupils. |
| `bored` | Half-lidded, glancing away. |
| `shy` | Bashful, looking down. |
| `purr` | Being petted, with eyes like `^ ^`. |

**Face tags.** The agent can put one of these tags in a reply, such as `[happy]`. Nixi strips the tag from the caption and uses it as the face for that sentence.

| Tag | Face while he says the sentence |
|---|---|
| `neutral` | The plain explaining face. |
| `happy` | Smiling. |
| `proud` | Smiling, then `^ ^` at the end of the sentence. |
| `excited` | Wide-eyed. |
| `laugh` | Smiling, with a small bounce and a brief `^ ^`. |
| `warm` | Kind and gentle. |
| `curious` | One brow up, head tilted. |
| `unsure` | A little hesitant, head tilted. |
| `thinking` | Looks up and away for a moment. |
| `surprised` | An "oh!" look with a small jolt. |
| `sorry` | Apologetic. |
| `serious` | Looks straight at you. For careful or bad news. |

Without a tag, the face follows each sentence: a question looks curious, an apology sorry, an exclamation excited, good news happy, a warning serious, and a few words of doubt unsure.

### Skins and props

**Skins** sit on his head. Pick one in Settings → Look → Skin (`look.skin`).

| Skin | What it is |
|---|---|
| `none` | Nothing on his head. The default. |
| `halo` | A ring above the head. |
| `crown` | A small crown. |
| `sprout` | A sprout with two leaves. |
| `bow` | A bow. |

Plugins can add more skins, written `plug:<id>`, such as `plug:night-shift` and `plug:party-hat-plus`. See [Plugins](#plugins).

**Props** are things he wears or has around him that appear by themselves when a state holds. Each one is a setting that is off by default.

| Prop | Setting | When it appears |
|---|---|---|
| `beat` | `look_beat` | He pulses to the beat of the music playing. He listens to what is playing, not your microphone. |
| `coding` | `look_coding` | Glasses after a minute in a terminal or editor. Only the kind of window is checked, never its title. |
| `fullscreen` | `look_fullscreen` | Shades while a window is fullscreen. |
| `meeting` | `look_meeting` | A tie while you are in a meeting. |
| `music` | `look_music` | Headphones while a player is playing. |
| `night` | `look_night` | A nightcap between 23:00 and 05:00. |
| `party` | `look_party` | A party hat on New Year, Christmas and birthdays in your calendar. Needs the calendar on. |
| `weather` | `look_weather` | A rain or snow cloud, sun, moon or clouds above his head. With a place set, a scarf and beanie when it is cold. |

## Features by area

Most features have a setting, and the defaults are in the [settings](#settings) section below.

### Presence and window

- **Orb or bar.** `presence` is `orb` (a floating character) or `bar`, a black notch on a screen edge with just his eyes showing. Drop him at a screen edge to make the bar. `bar_edge` picks the edge.
- **Hover mode.** He becomes your mouse cursor until you call him. Turn it on from the menu, Settings → Look, `nixi-companion hover`, or `/hover` in the type box.
- **Idle.** `idle_mode` decides what he does when nothing is going on: stay (`off`), shrink into the nearest edge and peek (`shrink`), or doze.
- **Step aside and click-through.** `step_aside` slides him out of the way while his card is open. `click_through` lets clicks on the transparent space reach the window behind.
- **Following focus.** `follow_focus` moves him to whichever monitor has the focused window. You can also say "come here" or "move to the other screen" (see [Screens, apps and projects](#screens-apps-and-projects)).
- **Parking.** Drag him anywhere; he remembers the spot.

### Answers and captions

- **Captions.** `full_text` shows everything you said, wrapped, instead of one cut-off line. `card_text` sets the text size from 0.6 to 2.0.
- **Answer window.** `answer_stages` opens a window beside him with the commands, the facts or what else he looked up. Off means captions only.
- **Code panel.** `code_panel` shows a mini terminal while the agent works. `code_face` picks which way it faces you.
- **Spoken summaries.** Terminal agents can send a short spoken summary of a long turn through `agent-say`. `agent_voice_mute` silences the agents you name.

### Agents and terminals

- **Agent alerts.** Claude Code, Codex and agy can tell him when they need you or when they finish, through `nixi-companion attention`. The guide has the hook setup for each.
- **Approve or deny from Nixi.** Codex can ask in Nixi's card instead of in its terminal. A yes there is always a click on the card: keys and your voice never approve. It is off until you turn it on in Settings → Agents. Claude Code and agy keep asking in their own terminals.
- **Approving his own agent's steps.** In Mechanic mode, unless you told nixi not to ask, a card asks before a risky step. Say "yes" or "no", click, or press Y or N. Cards that send something, such as text to another session, need a click. A spoken yes must be the whole answer: "yes" or "yes please" approves, "she said yes, I think" does not. "Always" is a button only.
- **When clicks are off.** After his page reloads, or when a second program asks for his click key, everything that needs a click stays off until he restarts. A notice says so and has a **Restart Nixi** button. It asks first if a task is running, because the restart ends it. The notice is hidden in the notch, hover and calm modes. The guide says [when to restart him from a terminal](GUIDE.md#approve-or-deny-from-nixi-codex) instead.
- **Workflow controls.** Type `/` in the type box, or run `nixi-companion actions` (the same picker as the Nixi Actions launcher entry), to pick an action with the arrow keys.
- **MeetingAI handoff.** Optional. It needs the local MeetingAI CLI, and it adds a calendar cue in Settings.

### Messages and notifications

- **Taking over notifications.** `notifications_takeover` shows desktop notifications through him instead of the shell's popups. Click a message, or his bubble for it, to open it.
- **Details and sound.** `notify_details` shows the sender and body; when off, only the kind and app show. `notify_sound` plays a short sound.
- **Answering mail.** In Nixi mode, with Mail and answer boards on, he shows your mail on a board. A reply you write there is sent only when you click **Send**.
- **Reading aloud.** `notify_speak` lists the kinds he reads out loud (default `["meeting"]`). `notify_speak_subject` adds the mail subject.
- **Long tasks.** `notify_done` shows a notification when a long task finishes while he is hidden. `popup_done` pops him back up instead.
- **Quiet.** He goes quiet in meetings and calls. See [Quiet rules](#quiet-rules).

### Music

Say "pause", "play", "next song" or "what's this song" and he controls the player (see [Volume, music and brightness](#volume-music-and-brightness)). While music plays, the music chip opens a Now Playing card with the title and artist. `look_music` adds headphones and `look_beat` pulses him to the beat.

### Day, calendar and reactions

- **Day desk.** Say "what's next" for the next item on your day.
- **Mail board.** Say "read my mail", "any new email" or "check my email" for the mail board.
- **System.** `ambient_system` puts a mark on his tip when a user service fails, and a glint after each new NixOS generation.
- **Calendar.** `ambient_calendar` shows the next calendar item ten minutes before it starts, with a mark and its title. It uses `gog`.
- **Weather.** `ambient_weather` puts frost on his tips below 0 °C and a slight thaw above 28 °C. It uses omarchy's weather.
- **Reactions.** `react_load` gives a sweat drop when the CPU works hard for a while, and a word when memory runs low. `react_break` suggests a stretch after an hour unlocked. `react_welcome` says how many notifications came in after half an hour away. `react_quips` adds a short line now and then. Those lines are never spoken.

### Other machines

With `peers_on` on (the **Other machines** switch in the Plugins tab), plugins can show the status of your other machines. The `nix-status` plugin reads that peer status too.

**Nixi visits.** Ask "which machine is free" to compare load, "tell razer the build is done" to leave a note or "tell me when razer is back" to wait for a visit. Say "stop waiting for razer" to cancel the wait.

Say "ask razer what the load is", "is razer ok" or "which version is razer on". That machine's own Nixi turns up in a lit window beside yours, answers in its own voice, leans out over the frame and hands you the gauge. On its own screen your Nixi looks in for six seconds, without a sound. If nobody is there, the window stays dark and he says when that machine last answered. `visits_on` turns it on; the [guide](GUIDE.md#nixi-visits) has the setup.

Say "ask razer why its fan is loud". Razer shows what Claude would receive and waits for someone there to click **Allow**. The visitor says “I've written it down” and leaves a card with Claude's answer, the readings and their time.

**Asking another machine to do something.** "Ask razer to lock its screen", "pause the music on razer", "restart nixi on razer" or "put razer to sleep". Razer's Nixi turns up, says what it will do, does it and says how it went. Razer's own setup decides which of the four it takes, and whether somebody there has to click Allow first; until then nothing works. Settings on razer lists who asked for what. The [guide](GUIDE.md#asking-another-machine-to-do-something) has the setup and the limits.

## Speech

Speak, and your words go to speech-to-text on your machine. The text reaches the agent (through nixi's bridge in Nixi mode), and the reply comes back as captions and as speech in the voice you pick. The local voices run on your machine. ElevenLabs is the one optional cloud voice; see [Voices](#voices).

Some phrases are handled by Nixi itself rather than sent to the agent: volume, music, brightness, timers, time, screens and apps, sessions, phone and WhatsApp. A look at the camera or the screen takes a picture first, and then the agent answers about it. Everything else goes to the agent. The lists are under [Things you can say](#things-you-can-say).

### Wake word

Say **"Hey Nixi"** to wake him. The greeting is optional (`hey`, `hi`, `hay`, `okay`, `ok`, `yo`, `oi`, `hei`, `hallo`, `hej` or `cześć`). Speech-to-text spells his name in a few ways, and each counts: `nixi`, `nixi's`, `nixie`, `nixy`, `nixey`, `nixee`, `nicksy`, `nicksie` and `niksi`. "Hey Nixi, run the tests" works in one go. `wake_word` turns this on, and it is on by default. `listen_on_show` starts listening as soon as the window appears.

### Push to talk

Hold **Space** in the window, or hold **Ctrl+Alt+Space** anywhere (`ptt_hotkey`). He listens while you hold the key and sends when you let go. The turn-taking waits below do not apply to push to talk. On desktops where a key can only press and not hold, bind `nixi-companion listen` instead.

### Speech-to-text

Speech-to-text is Whisper, running locally.

- `whisper_model` is `auto` by default: `small.en` on an NVIDIA GPU and `base.en` on the CPU. You can pin `tiny.en`, `base.en`, `small.en` or `medium.en`.
- `whisper_device` set to `cpu` keeps it on the CPU. Anything else uses an NVIDIA GPU when there is one.
- `whisper_beam` is the decoding beam size (5).
- `stt_prewarm` loads the model when he starts, so the first word is not slow.
- `stt_hint` is a vocabulary hint. The folders of running herdr agents, saved projects and fleet peers are added on their own. Add other names there, such as "Claude".
- `language` is `en` (English, the default), `nb` (Norsk) or `pl` (Polski).

### Voices

`tts` picks the voice engine. `auto` tries kokoro, then piper, then espeak. You can also pick `kokoro`, `piper`, `espeak`, `elevenlabs`, or `off` for no speech at all.

The `voice` presets are below. Kokoro is used when it is installed, otherwise piper. Norwegian and Polish have piper voices only.

| Preset | Kokoro voice | Piper voice |
|---|---|---|
| `girl` (the default) | `af_heart` | `en_US-amy-medium` |
| `cute` | `af_bella` | `en_US-amy-medium` |
| `guy` | `am_michael` | `en_US-ryan-medium` |
| `deep` | `am_onyx` | `en_US-ryan-medium` |
| `british` | `bm_george` | `en_GB-alan-medium` |
| `story` | `bm_fable` | `en_GB-alan-medium` |
| `robot` | none (espeak) | none |

`voice_by_character` gives one character its own preset. `voice_by_lang` remembers the preset you picked in each language. `piper_voice` and `espeak_voice` pick the exact piper or espeak voice. `tts_fallback` is the local engine that takes over when ElevenLabs fails or hits its daily limit. `speak_max_chars` caps how many characters of a reply he speaks (600 by default). `sfx` plays the interface sounds.

**ElevenLabs is off by default.** When `eleven_on` is on, the text he speaks is sent to ElevenLabs. `eleven_voice` picks the voice, and `eleven_daily_chars` (20000 by default) is the daily character limit. The API key is read from a file managed by agenix, not from the config.

### Turn-taking

After you stop talking, he waits before he sends what you said.

- `turn_wait` is `normal` by default: about 1.2 seconds of quiet. `relaxed` waits about 1.6 seconds, and `quick` about 0.8. `quick` answers sooner, but a pause to think can cut you off mid-sentence.
- `follow_up` is 4 seconds by default. After he finishes, he keeps listening that long without needing "Hey Nixi".
- `stt_early` starts transcribing during a short pause, so the text can be ready sooner. `auto` turns it on only with an NVIDIA GPU.
- `noise_escape` is off. Turn it on if a fan or hum keeps him waiting, because it can end your turn in steady background noise.
- `barge_in` is on by default: you can interrupt him by voice.
- `mic_auto` keeps your voice at a level he hears well. `mic_device` picks the microphone, `mic_cmd` names your own recorder.

### Stopping and steering

- **Stopping him.** While he talks, say "stop", "enough" or "that's enough", or "thanks", "thank you", "got it", "shush", "shh", "quiet", "be quiet", "shut up" or "stop talking". He stops talking (with `barge_in` on).
- **Pausing him.** Say "wait", "hold on" or "hang on" while he talks. Then "go on", "carry on", "keep going" or "continue" within two minutes, and he goes on with his answer.
- **Stopping an agent by voice.** While an agent controls your desktop, "stop" or "wait" alone ends its task and gives you the desktop back, also when he is silent. "Thanks" only ends his speech. The Stop button and Super+Shift+Esc are the sure ways.
- **Cancelling.** Click him, or tap Space, while he works or talks. That cancels the agent's turn. From any window, Super+Shift+Esc stops everything (see [Keys](#keys)).
- **A task that will not stop.** A task that has not ended three seconds after you stop it is ended by force, with everything it started. In Nixi mode, your next question then starts a fresh conversation. A program that has detached itself from the agent can survive.
- **Steering.** In Nixi mode, if the agent supports it, what you say while he is working goes to the running task and is not a new request. Things he does himself, such as "volume up", still work as usual. A bare "stop", "cancel", "never mind" or "forget it" stops the turn. If the agent never answers a steer, he says so rather than guessing.

### Quiet rules

- **Meetings and calls.** He goes quiet on his own when any of four things is on: Meeting Mode, a MeetingAI recording (even paused), a calendar meeting in progress (with calendar awareness on), or a phone or hands-free call. Only sound stops. His replies, notifications, reminders and agent summaries still appear as text.
- **Do not disturb, a locked screen and fullscreen.** These hold things back. A summary or reminder waits while one of them is on, shows as text, and is not spoken later. Notification rows still show during do-not-disturb, without sound. On a locked screen nothing shows at all.
- **The camera and the screen look.** Neither takes a picture while the screen is locked, during a meeting or call, or while phone messages are on screen. The screen look also refuses while his mail board or a reply draft is up.

### Things you can say

The examples are English, and each one is a phrase the code recognises. Words in quotes are what you say. Most phrases here are handled by Nixi himself; a few (marked) only add a reaction and still go to the agent. Anything not listed here goes to the agent.

#### Volume, music and brightness

- **Volume:** "volume up", "make it louder", "volume down", "quieter", "set volume to 40", "volume up by 10", "mute", "unmute", "what's the volume?" and "how loud is it?"
- A volume word about you does not change the volume: "make your voice louder" goes to the agent.
- **Music** (through the player controls): "pause", "pause for a second", "play", "resume", "next song", "skip this song", "previous song", "go back" and "what's this song?"
- **Brightness:** "brightness up", "brighter", "dimmer", "dim the screen", "brightness down" and "set brightness to 50".

#### Timers, reminders and time

- **Timers:** "timer 10 minutes", "ten minute timer" and "remind me in 20 minutes to stretch". When a timer ends, he gives a spoken ping and a notification.
- **Reminders at a time:** "remind me at 5 to call mom".
- **Time left:** "how long is left" and "any timers?"
- **Cancelling:** "cancel my timers" and "clear the reminders".
- **The time and date:** "what time is it?", "what's the time?", "what's the date?" and "what day is it?"

#### Screens, apps and projects

- **Opening apps and moving between screens:** "open firefox" or "launch the terminal" opens an installed app. "come here" and "move to my focused screen" bring him to the screen you are on. "move to the other screen" and "go to the left screen" move him to another monitor. Opening an app does not work when the sentence names a file, folder, project, repo, "this", "that", "it" or "my".
- **Locking:** "lock my screen" and "lock the computer now".
- **Asking for a key:** "which key closes a window?" and "what's the shortcut for full screen?" He looks in your live key list and says the key and its description. If nothing fits, the agent gets the question.
- **Workspaces:** "go to workspace 3", "next workspace", "previous workspace" and "last workspace" for the one you came from.
- **Windows:** "move this window to workspace 3", "make this window full screen", "leave full screen", "float this window" and "tile this window". This is the window you used last, never Nixi himself. He doesn't close windows.
- **Switching project:** "switch to the nixi project", "go to my repo", "work on the docs" and "cd to the api folder". He finds the saved project and switches to it. **Nixi mode:** refused ("Folders are nixi's job here"); nixi picks where its agent works.
- **Showing a session:** "show me the api session" opens that session.
- **Remembering a project:** "remember my nixi project is in ~/code/nixi". He saves where the project lives.

#### Agents and sessions

- **Sending to a session:** "tell the api session: run the tests". Your text is typed into that session as you said it, with its case and punctuation. It can be up to 500 characters.
- **Checking a session:** "how is the api session doing?" and "status of the api session". Without the word "session", "status of the api" only answers if it matches a session.
- **Handing over to Nixi's card:** "open nixi and ask him what changed", or "continue this in nixi" to move the current conversation to Nixi's card. **Nixi mode only:** elsewhere these sentences go to the agent as ordinary text.

#### Phone and calls

Phone is off until you turn it on in Settings → Phone (`phone_on`) and pair a phone through Flux. The words "phone", "my phone", "mobile", "cell", "cell phone", "tablet" and "device" all mean your phone in the phrases below.

- **Finding your phone:** "where's my phone?", "find my phone" and "ring my phone" make it ring.
- **Sending to your phone:** "send this to my phone" and "send the clipboard to my phone" send the clipboard. "send a screenshot to my phone" sends a screenshot.
- **Status:** "how's my phone?", "is my phone charged?" and "phone battery".
- **Texts and notifications:** "read my texts", "any new messages" and "show my phone notifications". Notifications that can be answered get a Reply button.
- **Replying:** "reply to Sam, see you at six" and "text Sam running late". Say "text message" or "sms" to send it as an SMS.
- **Answering a notification:** "answer Sam on my phone: sounds good".
- **A note to the phone:** "tell my phone the build is ready" and "send my phone a note: call back".
- **Operating the phone's screen:** "open Spotify on my phone", "what's on my phone screen", "go home on my phone", "go back on my phone", "scroll down on my phone", "scroll up on my phone", "is my phone locked?" and "what's open on my phone?" This has its own switch in Settings → Phone. It needs an Android device set up with Omarchy Phone, and works without Flux. By voice he only looks and moves around: he never types, taps or opens a link. A phone locked with a PIN stays locked.
- **Several phones and tablets:** "open Spotify on the Pixel". Say the model, or a name you gave the device in Settings → Phone. With several devices and no name, he lists them and asks which one. A name he does not know is not a phone command, and goes on as an ordinary request.
- **A note when the work is done:** "tell my phone when this is done" and "ping my phone when you're done". He sends one note when the current turn ends.
- **Calling:** "call Sam", "ring up Sam" and "dial 555 0100" place a call through the phone, when the phone is linked over Bluetooth. A call word followed by "the", "this", "back" or another everyday word is not a call: "call the function" is left to the agent.
- **Incoming calls:** a retro handset pops up beside him when a call comes in. He goes quiet during the call.

#### WhatsApp

WhatsApp is off until `whatsapp_on` is on and the nixi module option is set. In the Home Manager module, that is `services.nixi.companion.whatsapp.enable = true;`. He reads your WhatsApp chats as a linked device of your phone.

- **Reading:** "read my whatsapp", "my whatsapp messages", "any new whatsapp messages" and "open whatsapp".
- **Opening a chat:** "whatsapp Sam" and "open whatsapp chat with Sam".
- **Replying:** "reply to Sam on whatsapp saying I'll be late", "message Sam on whatsapp: on my way" and "send a whatsapp to Sam, dinner at eight".
- **Sending a file:** "send a file to Sam on whatsapp" and "share a file with Sam on whatsapp".
- **Summarising:** "summarise my whatsapp with Sam". In Nixi mode the summary is a separate, tool-less Claude call with no session.

Each phrase above names WhatsApp, so a sentence without the word does not match them.

#### Camera and screen look

The camera is off by default (`camera`). Turn it on in Settings → Camera. Nixi never takes a picture on its own. Before the first picture leaves your machine, a card names who will receive it, and nothing is taken until you click **Yes**. A spoken yes is not enough for this card: he asks you to click. While he looks, a CAM tag shows. Each picture is deleted from your machine straight away.

- **One picture:** "look at me", "how do I look?", "what am I wearing?", "what am I holding?", "read what I'm holding" and "look at what I'm showing you".
- **A note or a thing:** "read this" is held up to the camera. "look at this" goes to the camera when it is on, and to a screen look when it is off. "read this file" stays a normal question.
- **Screen words:** outside Nixi mode, a sentence about the screen, such as "my screen", "this screen", "screenshot" or "what am I looking at", takes a picture of the focused window before he answers. The whole screen is taken when the sentence says "whole screen" or "all my monitors".
- **Camera live view:** "watch me" or "camera on" keeps the camera live for ten minutes, with a fresh picture for each thing you say. "stop watching me" or "camera off" ends it early.
- **The screen, one window or region:** "look at this window" and "what's on my screen" send the focused window once, after the consent card. "look at this region" lets you select a rectangle.
- **Asking whether he can see:** **Nixi mode:** "can you see my screen?", "take a screenshot" and "what am I looking at?" get "I didn't get a picture of your screen. Describe what you want me to look at." Ask for a window or a region instead.
- **Live view of the screen:** "watch my screen", "live view" and "keep an eye on my screen" start it. "stop watching my screen" ends it. **Nixi mode:** live view is refused there ("I can't watch your screen in Nixi mode").
- **The whole screen:** "look at the whole screen" takes all your monitors. **Nixi mode:** the whole screen is not offered, and only a window or a region is.
- **The clipboard:** "what I copied" and "this error I copied" take a picture of the clipboard. **Nixi mode:** the guide lists clipboard pictures among what a build without nixi's bridge covers, and does not list them for Nixi mode.

Before any screen look, the [privacy check](#ai-mirror) has Hyprland draw a black box over a password manager, a private browsing window, a one-time code or a banking page, and the rest of the picture stays useful. He refuses when Hyprland can't do that, when the window you chose is itself private, when a credential prompt is visible, or when a pop-up, notification or other overlay covers the area. It needs Hyprland. He also refuses when he cannot tell whether the screen is locked, or which Hyprland session he is in: restart him from the session you use.

Outside Nixi mode, a screenshot on Hyprland gets the window check too. You may still take one with a notification showing or in a meeting; the agent may not. On other desktops private windows can't be checked: your own picture is taken with a note that says so, and the agent's is refused.

#### Privacy and consent

- **Saying yes to a card:** "yes", "yeah", "sure", "go ahead", "do it", "allow" and "approve" do not answer the consent card: while it waits, he says "I need your OK on screen — click Yes or No." Who may see a picture is always a click. Escape answers no.

#### Memory

- **Adding a note:** "remember that I prefer short answers", "don't forget the deploy is on Fridays" and "make a note that the staging key is in agenix". In Nixi mode the note goes to Nixi's learned facts.
- **Forgetting a note:** "forget that I like tea" and "forget about the deploy". This works outside Nixi mode. In Nixi mode, forgetting by voice is not available yet.
- **A note for one app:** "in GIMP, remember I export with Ctrl+Shift+E" and "for this app, remember I use the dark theme". He uses it only when that app is the window you last used, or when you name the app.
- **What he won't remember:** passwords, PINs, card numbers, access keys and tokens. "Remember my PIN is 4821" is refused, and nothing is saved. This is a help, not a guarantee: he goes by their shape and by English phrases, so he misses some, and now and then refuses a harmless note.
- **Asking what he remembers:** "what do you remember about me?" In Nixi mode this opens the memory panel, since the facts live in Nixi's own store.
- **Tidying up:** "tidy up", "clean up your memory" and "compact your context" tidy the memory and the chat context.

#### Little things

- **Praise:** "thanks", "thank you", "good job", "well done", "nice work", "love you", "you're the best", "good boy" and "cutie". He reacts with his face: a shy look if the words include "cute" or "love", and a loving look otherwise. The words still go to the agent, which answers as usual.

## Plugins

Plugins add to Nixi without changing his code. There are six kinds: quips (extra lines for his little jokes), prop (something he wears), character (a whole body), notifications (what counts as chat or mail), reactions (a notice or music cue for an app or host), and stage (a program that fills a board beside him). The example plugins below are in `plugins/examples/`.

| Plugin | Kind | What it does | How to use it |
|---|---|---|---|
| **CI Watch** (`ci-watch`) | stage, network | The latest GitHub Actions run for a push to Nixi's main branch. | Say "check CI". Add `examples.ci-watch` in Nix. It needs `pasta` for the network. |
| **Element chat** (`element-chat`) | notifications | Element notifications count as chat. | Turn it on. It matches the `element` and `element-desktop` apps and `app.element.io`. |
| **News** (`news`) | stage, network | The top stories from your RSS and Atom feeds. The defaults are BBC News, The Guardian and Hacker News. | Say "news", "the news", "what's the news", "headlines" or "the headlines". Change the feeds in its config file under `~/.config/nixi-companion/plugin-config/`. |
| **Night Shift** (`night-shift`) | prop | A small lantern with warm amber glass, at his base. | Settings → Look → Skin as `plug:night-shift`. |
| **Nix status** (`nix-status`) | stage, no network | A live board of this computer: CPU, memory, disks, network, the running generation and failed services. It also reads peer status. | Say "nixi status" or "system status". |
| **Party hat plus** (`party-hat-plus`) | prop | A striped party hat with a pom-pom, on his head. | Settings → Look → Skin as `plug:party-hat-plus`. |
| **Pirate quips** (`pirate-quips`) | quips | He talks like a pirate. Its lines are added to his little jokes. | Turn it on. |
| **RSS headlines** (`rss-headlines`) | stage, network | The top five headlines of the feed in `config.json`. | Say "rss headlines" or "rss feed". |

### Installing a plugin

There are two ways.

- **In Nix:** add it to `services.nixi.companion.plugins`, for example `examples.party-hat-plus` from this flake, or a folder built with `mkCompanionPlugin`.
- **By copying:** put the plugin folder in `~/.local/share/nixi-companion/plugins/<id>/`.

Every plugin starts off. Turn it on in Settings → Plugins. A stage plugin that runs a program asks your permission there. A plugin in a copied folder is checked by a hash of its files. If the files change, it turns off and says "Changed — check it again" until you allow it again. A deploy does not update copies in that folder. Nixi never downloads plugins. A stage program runs in a bubblewrap sandbox, and a network plugin also needs `pasta`.

### Making a plugin

A plugin folder has a `plugin.json` with `"api": 1`, an `id`, a `name`, a `version` and an optional `description`, plus any of the six parts. The step-by-step guide is in [AGENTS.md](../AGENTS.md#make-your-own-plugin), with the template in `skills/nixi-plugin/`. Check a folder with `python3 app/plugins.py --check <folder>`, or with `nix build --no-link` inside the folder. A private character, which must never be named in Nix, is described in the [guide's Plugins section](GUIDE.md#plugins).

## ai-mirror

[ai-mirror](https://github.com/olafkfreund/ai-mirror) is a separate tool. It lets an agent drive your real desktop: the mouse, the keyboard, screenshots and the accessibility tree. Nixi does not contain it. Nixi only checks whether ai-mirror is installed and reads what it is doing.

What it gives Nixi:

- **Desktop agent.** In Nixi mode, Settings → Desktop agent has a switch per installed desktop agent (ai-mirror, Omarchy) once a conversation has started. Switching one on applies to your next conversation, switching Omarchy off takes effect as soon as it is saved (while Nixi is answering, the save is refused: switch it off again when the reply ends), and the bridge keeps the choice across a restart.
- **The mark.** The character shows a mark while ai-mirror is busy: an amber ring while an agent asks for control, a red ring with a pointer while an agent holds control, and an eye when it has just read the screen.
- **The agent's own desktop.** With a nixi bridge that supports it, the agent can work on a separate desktop and leave yours alone. Say "show me what you're doing" or "show me the agent desktop" to look at it, and "hide the agent desktop" to put it away.
- **Asking first.** A card asks before the agent may use its own desktop, or control your screen. Only a click allows it. **Super+Shift+Esc** takes it back and stops the running task, and he says so if something would not stop.
- **Signing in for the agent.** When the agent needs you to log in somewhere, it can ask with a card that shows the app and, when it is known, the site. Click **Show me**, sign in on the agent's desktop, then click **Done** or say "I'm done". The check after Done skips password and code fields. Other tools that can see your screen, such as ai-mirror, are not covered: see the [security notes](../SECURITY.md).
- **Taking control back.** Say "take control back", "stop the agent", "revoke control" or "give me my desktop back".
- **The kill switch.** Super+Shift+Esc takes control back from any window, and it also cancels his turn.
- **Nixi's own control.** In Nixi mode, nixi attaches its own ai-mirror desktop control at Mechanic trust. It is never offered or denied as a connector.

**The screen-look privacy check.** `app/privacy.py` vendors ai-mirror's window privacy check from ai-mirror commit `704616b` under the MIT licence; the visible-window filter and the overlay (layer) check are Nixi's own additions. Before a screen look takes a picture, it checks the windows over the area. A password manager, a private browsing window, a password or one-time-code window and a banking page get Hyprland's property `no_screen_share` for the time of the picture: Hyprland draws them black, wherever they are at that moment. Only when Hyprland confirms it, before and after the picture, is there a picture. It refuses otherwise, for a credential prompt, and when a pop-up, notification or other overlay covers the area. It checks again just after the picture, and throws the picture away if the windows changed. The refusal names the kind of window and never its title. The check is a heuristic: it matches on window class and title, so it misses things and it misfires. Nothing here makes a screen safe to photograph.

## Keys

| Key | What it does |
|---|---|
| **Ctrl+Alt+Space**, held (anywhere) | Push to talk. He listens while it is held and sends on release. Set by `ptt_hotkey`. |
| **Super+Alt+H** (anywhere) | Show or hide him. |
| **Super+Alt+Shift+S** (anywhere) | Listen. |
| **Super+Shift+Esc** (anywhere) | The kill switch. Stops everything: takes ai-mirror's desktop control back and cancels his turn. |
| **Super+Ctrl+Alt** with `-`, `=` or `0` | Smaller, bigger or normal size. |
| **Ctrl+N** | Starts a new chat. |
| **Space**, held (in the window) | Push to talk. A tap while he works or talks cuts him off and cancels the agent's turn. |
| **Enter** | Sends what you typed. On a focused button, presses it. On the Settings window's corner, resets its size. |
| **Esc** | Steps back one level: closes menus, then cancels listening, stops the agent, shushes him, and hides him. On a consent card, answers no. On a password prompt, cancels it. |
| **/** | In the type box, opens the command list. While a consent card waits, the card keeps Space, Enter and `/` for its buttons. |
| **↑** and **↓** | Pick a row in the `/` menu. On the Settings window's corner, resize it in steps of 16 pixels (64 with Shift). |
| **←** and **→** | Move between tabs in the Settings tab row. On the Settings window's corner, resize it. |
| **Home** and **End** | In the Settings tab row, go to the first or the last tab. |

You can also search for **Nixi Settings**, **Nixi History** and **Nixi Voice Mute Toggle** in the Omarchy menu, once the entries are added. The guide shows [how to add them](GUIDE.md#search-nixi-actions-from-omarchy).

The typing box also takes these commands: `/new`, `/mechanic`, `/guide`, `/hover`, `/voice`, `/skin <name>`, `/body <colour>`, `/eyes <colour|random>`, `/whites <colour|random>`, `/pupils <slit|circle|dot>`, `/mute`, `/stop`, `/hide`, `/settings` and `/status`. The [guide's commands table](GUIDE.md#commands) lists the `nixi-companion` command-line commands.

## Settings

Settings are in Nixi's own window, in tabs such as Voice, Look, Camera, Plugins, Phone and Brain. They are saved in `~/.config/nixi-companion/config.json`. The defaults below are from `DEFAULTS` in `app/server.py`. The [guide's settings reference](GUIDE.md#settings-reference) has the same table with more detail, and the NixOS module options are in the guide too.

### Listening and turns

| Key | Default | What it does |
|---|---|---|
| `wake_word` | `true` | Listens for "Hey Nixi". |
| `listen_on_show` | `false` | Starts listening as soon as the window appears. |
| `barge_in` | `true` | Lets you interrupt him by voice with "stop" or "Hey Nixi". |
| `follow_up` | `4` | Seconds after he finishes that he still listens without "Hey Nixi". `0` turns it off. |
| `turn_wait` | `"normal"` | How long a pause ends your turn: `relaxed`, `normal` or `quick`. |
| `stt_early` | `"auto"` | Transcribes during a short pause, so the text is ready sooner. `auto` only uses it with an NVIDIA GPU. |
| `noise_escape` | `false` | Ends the turn when only steady noise, such as a fan, is left after you spoke. |
| `ptt_hotkey` | `"Ctrl+Alt+Space"` | The hold-to-talk key. |
| `mic_auto` | `true` | Boosts a quiet voice and undoes clipping, so he hears you well. |
| `mic_device` | `""` | The microphone. Empty is automatic: the system's default, but not a Bluetooth headset's when there is another. `nixi-companion doctor` lists them. |
| `mic_cmd` | `""` | Your own recorder. It must write raw s16le, 16 kHz, mono to stdout. |

### Speech to text

| Key | Default | What it does |
|---|---|---|
| `whisper_model` | `"auto"` | The speech model: `auto`, or pin `tiny.en`, `base.en`, `small.en` or `medium.en`. |
| `whisper_device` | `"auto"` | `cpu` keeps it on the CPU. Anything else uses an NVIDIA GPU when there is one. |
| `whisper_beam` | `5` | The beam size for decoding. |
| `stt_prewarm` | `true` | Loads the speech model at start, not at your first word. |
| `stt_hint` | `"Hey Nixi, Claude, ..."` | Vocabulary hint for Whisper. Running agent folders and saved projects are added on their own. |

### Voice

| Key | Default | What it does |
|---|---|---|
| `language` | `"en"` | The spoken and interface language: `en`, `nb` or `pl`. |
| `tts` | `"auto"` | The voice engine: `auto` (kokoro, then piper, then espeak), `kokoro`, `piper`, `espeak`, `elevenlabs` or `off`. |
| `tts_fallback` | `"auto"` | The local engine used when ElevenLabs fails or hits its daily limit. |
| `voice` | `"girl"` | The voice preset: `girl`, `cute`, `guy`, `deep`, `british`, `story` or `robot`. |
| `voice_by_lang` | `{}` | The preset you picked in each language. |
| `voice_by_character` | `{}` | A preset for one character, such as `{"robot": "robot"}`. |
| `piper_voice` | `""` | An exact piper voice file or name. It overrides the preset. |
| `espeak_voice` | `"en-us"` | The voice name passed to espeak-ng. |
| `eleven_on` | `false` | Sends his spoken replies to ElevenLabs. |
| `eleven_voice` | `""` | The ElevenLabs voice ID. |
| `eleven_daily_chars` | `20000` | The daily character limit for ElevenLabs (1000 to 500000). |
| `speak_max_chars` | `600` | How many characters of a reply he speaks at most. |
| `full_text` | `true` | Shows everything you said in the caption, not one cut-off line. |
| `sfx` | `true` | Plays the interface sound effects. |
| `agent_voice_mute` | `[]` | Terminal agents whose spoken summaries are muted: `claude`, `codex` or `agy`. |

### Camera and port

| Key | Default | What it does |
|---|---|---|
| `port` | `47777` | The local port of the companion's HTTP server on `127.0.0.1`. |
| `camera` | `false` | Lets him take a webcam picture when you ask. Only a JSON `true` turns it on. |
| `camera_device` | `"/dev/video0"` | The webcam, as `/dev/videoN` or a `/dev/v4l/by-id/…` path. It is this machine only. |


### Window and look

| Key | Default | What it does |
|---|---|---|
| `presence` | `"orb"` | `orb` is the floating character. `bar` is the screen-edge notch. |
| `bar_edge` | `"top"` | The screen edge for the notch: `top`, `bottom`, `left` or `right`. |
| `hover` | `false` | Hover mode: he becomes the mouse cursor until called. |
| `card_text` | `1.0` | The text size on his cards, from 0.6 to 2.0. |
| `click_through` | `false` | Clicks on the transparent space around him reach the window behind. |
| `follow_focus` | `false` | Moves him to whichever monitor has the focused window. |
| `step_aside` | `true` | Slides him out of the way while his card is open. |
| `idle_mode` | `"shrink"` | What he does when idle: `off`, `shrink` (peek at the edge) or `doze`. |
| `look` | `{}` | The Look settings object (character, body, pupils, whites, skin, colours, random and follow-theme). Set in Settings → Look. |
| `eye_color` | `"#3e5993"` | The default pupil colour. |
| `eye_white` | `"#ffffff"` | The default eye-white colour. |
| `pupil_style` | `"slit"` | The pupil shape: `slit`, `circle` or `dot`. |
| `code_panel` | `true` | Shows the mini terminal while the agent works. |
| `code_face` | `"you"` | Which way the terminal faces: `you` (readable) or `him` (mirrored). |
| `answer_stages` | `true` | A window beside him with the commands, the facts or what else he looked up. Off means captions only. |
| `cpu_split` | `true` | Runs his face and his voice and brain on separate CPU cores. Needs four or more cores. |

### Phone and messages

| Key | Default | What it does |
|---|---|---|
| `phone_on` | `false` | Your phone on Nixi: calls, messages and notifications. |
| `phone_screen_on` | `false` | Operates the phone's screen through Omarchy Phone. |
| `mail_on` | `false` | Shows your mail on a board and answers it, in Nixi mode. |
| `agent_approvals` | `false` | Approves other agents' commands in Nixi, click only. |
| `whatsapp_on` | `false` | WhatsApp on Nixi. It needs the nixi module option first. |
| `peers_on` | `false` | Lets plugins show your other machines' status. |
| `visits_on` | `false` | Ask another machine's Nixi, and let other machines ask this one. |
| `visits_off` | `[]` | The machines that may not ask this one. |
| `visit_scene` | `true` | Shows the visiting characters; off means only the words and the card. |
| `notify_done` | `true` | A desktop notification when a long task finishes while he is hidden. |
| `popup_done` | `false` | Pops him back up when a long task finishes while he is hidden. |
| `proactive` | `false` | The Desktop companion master switch. |
| `notifications_takeover` | `false` | Shows desktop notifications through him instead of the shell's popups. |
| `notify_details` | `false` | Shows the sender and body of a notification. Off shows only the kind and app. |
| `notify_sound` | `true` | Plays a short sound for notifications shown through him. |
| `notify_speak` | `["meeting"]` | The kinds of notification he reads aloud. |
| `notify_speak_subject` | `false` | Includes the mail subject when he speaks a mail notification. |

### Ambient looks and reactions

| Key | Default | What it does |
|---|---|---|
| `ambient_system` | `true` | A mark on his tip when a user service fails, and a glint after each new NixOS generation. |
| `ambient_calendar` | `false` | Ten minutes before the next calendar item: a mark and its title. Uses `gog`. |
| `ambient_weather` | `false` | Frost below 0 °C and a slight thaw above 28 °C. Uses omarchy's weather. |
| `look_meeting` | `false` | A tie while you are in a meeting. |
| `look_music` | `false` | Headphones while a player is playing. |
| `look_beat` | `false` | Pulses him to the beat of the music. |
| `look_fullscreen` | `false` | Shades while a window is fullscreen. |
| `look_coding` | `false` | Glasses after a minute in a terminal or editor. |
| `look_night` | `false` | A nightcap between 23:00 and 05:00. |
| `look_weather` | `false` | Weather above his head, and a scarf and beanie when it is cold. |
| `look_party` | `false` | A party hat on New Year, Christmas and birthdays in your calendar. |
| `react_load` | `false` | A sweat drop when the CPU works hard for a while, and a word when memory is low. |
| `react_break` | `false` | Suggests a stretch after an hour unlocked. |
| `react_welcome` | `false` | After half an hour away: how many notifications came in, and your next meeting. |
| `react_quips` | `false` | Now and then a short line about the weather, the hour or a long session. Never spoken. |

### Brain and connectors

| Key | Default | What it does |
|---|---|---|
| `connectors` | `[]` | With Light mode on, the MCP servers and claude.ai connectors Claude may still load, by name. Up to 20. Set in Settings → Brain. |
| `nixi_lean` | `false` | Nixi mode only: Light mode for the chats nixi's bridge starts. It applies from the next new chat. Set in Settings → Brain. |
