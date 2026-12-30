---
status: approved
issue: 280
intent: intent/2026-12-30-280-stop-wait-thanks.md
---

# Spec: "stop", "wait" and "thanks" mean different things

## Design

### 1. Four groups of words, kept in one place

`_STOP_WORDS` and `_STOP_EXTRA` in `app/server.py` become four groups. The whole of what he hears must match, with today's optional
"okay", "hey Nixi", "please" and "now" around it. A word may be repeated ("stop, stop"). English works in every language.

| Group | English | Norwegian | Polish |
|---|---|---|---|
| stop | stop, enough, that's enough | stopp, det holder | stop, wystarczy |
| wait | wait, hold on, hang on | vent | czekaj, poczekaj |
| hush | shush, shh, quiet, be quiet, shut up, stop talking, thanks, thank you, got it | vær stille, hysj, takk, ok takk | cicho, ciszej, dzięki, dziękuję |
| go on | go on, carry on, keep going, continue | fortsett, gå videre | kontynuuj, mów dalej |

The first three groups are today's list, split up. Only the "go on" words are new.

### 2. What each group does

| | An agent has control | No agent has control |
|---|---|---|
| stop | his speech ends, and `stop_all()` runs | his speech ends; a pause ends |
| wait | the same as stop | his speech pauses |
| hush | his speech ends, the task goes on | his speech ends; a pause ends |
| go on | nothing | a paused answer continues |

"Has control" is read from what the server already keeps: `Mirror.snapshot()["owner"] == "agent"`, or `agentDesktop` or
`foreground` in `GRANTS.snapshot()`. A permission that is only being asked for does not count. If it is unknown, it does not count.

### 3. Hearing it (`Wake`)

- `should_run()` also says yes when "Interrupt him by voice" is on and an agent has control, or an answer is paused. The checks
  before it stay first: hidden, a meeting, a call, a recording, a voice note or another voice still keep the microphone closed.
- `check()` looks for these words before anything else, also when he is silent.
- If the microphone is open only for this (the wake word is off, he is silent and there is no follow-up window), everything else is
  dropped, "hey Nixi" and "not you" too. It is never sent, shown or logged.
- `stop_all()` runs on its own thread, one at a time, because it can take ten seconds. Its message ("Control is back with you.", or
  what could not be stopped) is the confirmation.

### 4. "Stop" said another way

"Hey Nixi" and then "stop", a click and "stop", or typing it go through the page. `/api/quick` answers stop and wait with the
existing `{"mirror": "off"}` when an agent has control. The page's own shortcut for "stop" during a running turn does the same.

### 5. Pause and "go on" (the page)

There is no new way to pause the sound. "Wait" cuts him off as today, and the page remembers the sentences he had not finished.

- The page keeps the text of each sentence it queued until that sentence has been played. On "wait" it takes the ones left, from
  the sentence he was in, cuts him off, and shows the rest on screen, as today.
- If the answer is still being written, its new sentences join the paused ones instead of being spoken.
- "Go on" queues them again through the same path as any sentence, without captions, because the words are already on screen. All
  checks on speech (mute, quiet, privacy) run again.
- The page tells the server when something is paused (`/api/pause`, for the page only). The server allows "go on" for two minutes.
- A new question, "stop", a hush word, mute, hiding him or two minutes end the pause.
- Not resumable: mail and phone announcements and messages from other agents. For them "wait" ends the speech, as today. They have
  privacy checks tied to the moment they are played.

### 6. Text

The guide gets a table of the words and says when he cannot hear you. The setting "Interrupt him by voice" says that the
microphone is also open while an agent controls the desktop and, for up to two minutes, while an answer is paused.

## Alternatives rejected

- **Use today's one list for tasks too.** "Thanks" would cancel your task.
- **Hold the audio itself** (stop the player process, or stop feeding it). The captions, his face, the voice floor and the wake
  loop all run on the same clock and would drift. It also works differently when the page plays the sound.
- **Let the agent decide what "stop" means.** Too slow, and the agent is what you want to stop.
- **Listen all the time.** Not needed, and the microphone should be open as little as possible.
- **Ask "are you sure?".** A stop that asks first is not a stop.

## Risks

- **A task ends by mistake**: a television, someone else, or his own voice says "stop" alone. Accepted in the intent.
- **He does not hear you**: loud music, a very short "stop", or a second or two of delay while he transcribes. The buttons and
  Super+Shift+Esc remain, and the guide says so.
- **The microphone is open more often when the wake word is off.** Only in the two cases above, and only with "Interrupt him by
  voice" on. The pause case was not in the intent's first answer: approving this spec approves it.
- **"Go on" repeats the start of the sentence he was in**, and sentences already made are made again. With ElevenLabs those
  characters count twice.
- **Two stops at once** (voice and button). `stop_all()` can already be called twice; the voice adds at most one call of its own.
- **An agent that holds control through ai-mirror but not through Nixi is stopped too**, as with the Stop button.

## Verification

- O1: `Wake.check` with stop and wait in three languages, silent and talking, with each kind of control: `stop_all` runs once, off
  the wake thread. Without control it does not run. `should_run` for every mix of settings, hidden, meeting and call. The page and
  `/api/quick` with typed and clicked "stop".
- O2: a page test pauses in the middle of an answer and continues, with the server's voice and the page's voice, and with an answer
  that is still being written. Every sentence is spoken, none is lost, and only the interrupted one is said twice. Two minutes, a new question and mute end the pause.
- O3: every hush word with control: the speech ends and `stop_all` is never called.
- O4: a table of ordinary sentences that contain these words: nothing is stopped.
- O5: the same tables in Norwegian and Polish.
- O6: the guide test, and reading it. After the deploy: "stop" during a silent task on p620, with the wake word on and off.
