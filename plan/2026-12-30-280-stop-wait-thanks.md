---
status: approved
issue: 280
spec: spec/2026-12-30-280-stop-wait-thanks.md
tiers:
  1: "heavy — ends an agent's control, opens the microphone in two new cases, and starts a thread"
  2: "standard — local page logic with a page test"
  3: "light — text in one guide and one setting, checked by test_docs_names.py"
reviewers:
  - codex (plan)   # team default for a plan draft
  - codex (diff)   # team default: a provider other than the one that writes the code
files:
  - plan/2026-12-30-280-stop-wait-thanks.md
  - app/server.py
  - app/static/index.html
  - tests/test_stop_words.py
  - tests/test_stop_all.py
  - tests/test_lang.py
  - tests/voice_fit.mjs
  - docs/GUIDE.md
  - docs/SHOWCASE.md
  - docs/media/coverage.py
  - docs/media/promo/inventory.md
dependencies: []
---

# Plan: "stop", "wait" and "thanks" mean different things (#280)

No coders: the manager does all steps in one session, in order. Line numbers are commit b439d79.

## Approved decisions

1. **Four groups of words**, said alone, in English, Norwegian and Polish; English works in every language. Around them, today's
   "okay", "hey Nixi", "please" and "now". A word may be repeated.
2. **Stop and wait end the task while an agent has control**, silent or talking, through the existing `stop_all()`. Control is
   ai-mirror's owner `agent`, or an `agentDesktop` or `foreground` permission. Being asked, or unknown, does not count.
3. **Without control**, stop ends his speech and wait pauses it. **Hush words** ("thanks", "shh") only ever end speech.
4. **"Go on"** continues a paused answer from the sentence he was in, or one early, never late. While an agent has control it does
   nothing. It never starts a task or gives control.
5. **The microphone** is also open while an agent has control or an answer is paused, only with "Interrupt him by voice" on, and never
   when he is hidden, or in a meeting, a call, a recording or a voice note. If it is open only for this, all other words are dropped;
   that is decided when he starts to hear you and holds to the end.
6. **A pause** ends after two minutes, or with a new question, stop, a hush word, mute or hiding him. The rest is on screen at once.
   Mail, phone announcements and other agents' messages cannot be paused: "wait" ends them.
7. **"Hey Nixi, stop", a click and "stop", and typing it** do the same: the page asks the server first (`/api/word`). "Cancel", "never
   mind" and "forget it" end only the running turn, as today.

## Done when

| Outcome | Proven by | When |
|---|---|---|
| O1 Stop or wait, said alone, ends the task and gives control back, silent or talking | `test_stop_words.py`, `voice_fit.mjs` part "words" | pre-merge |
| O2 Without control, wait pauses his speech and "go on" continues it | `test_stop_words.py`, `voice_fit.mjs` part "words" | pre-merge |
| O3 "Thanks" and "got it" never end a task | `test_hush_words_never_end_a_task` | pre-merge |
| O4 The words inside a longer sentence never end a task | `test_longer_sentences_mean_nothing` | pre-merge |
| O5 English, Norwegian and Polish | the same tables, per language | pre-merge |
| O6 The guide says which word does what, and when he cannot hear you | `test_docs_names.py` and reading it | pre-merge |

## Steps

1. **The server.** `app/server.py`, `tests/test_stop_words.py` (new), `tests/test_stop_all.py`, `tests/test_lang.py:109-112`.
   Tests first. They use `_ServerEnv` and the mocks of `tests/test_heard_counts.py:115` (no microphone, no HTTP listener):
   - `test_words`: the table of 56 phrases, per language; `test_longer_sentences_mean_nothing`: 21 phrases, per language.
   - `test_stop_and_wait_end_a_task`: `Wake.check` for both words, three languages, silent and talking, for each of the three kinds of
     control: `stop_all` is called once, on another thread, and nothing is sent to the page but the end of his speech. Without
     control, with owner `pending`, `off` or unknown: never.
   - `test_hush_words_never_end_a_task`; `test_wait_pauses_and_go_on_resumes` (the events, and "go on" without a pause does nothing).
   - `test_one_stop_at_a_time`: a second "stop" while `stop_all` runs starts no second thread. In `tests/test_stop_all.py`,
     `test_voice_and_button_together`: ai-mirror's control and a permission are on, the fake ai-mirror remembers its owner, and the two
     stops are made to overlap. Both answer `ok`, the bridge acknowledged both and is still alive, and control is off.
   - `test_when_the_mic_is_open`: `should_run` for wake word on and off, "Interrupt him by voice" on and off, control, pause, hidden,
     meeting, call and recording.
   - `test_only_these_words_when_the_wake_word_is_off`: "hey Nixi, what time is it" and "not you" publish nothing and stop nothing, also
     when he starts to talk, or the wake word is switched on, while it is being transcribed. Through `Wake.session` with a fake
     microphone: hiding him, a meeting, the end of control and the end of the pause in the middle of a word throw it away.
   - `test_no_follow_up_while_paused`: `/api/speaking` off before and after `/api/pause`, both orders: no window opens, and "go on" works at once.
   - `test_what_the_transcriber_drops`: through `run_whisper` with a fake model, "stop", "wait", "thanks" and "takk" arrive; "thank you" does not.
   - `test_routes`: `/api/pause` and `/api/word` need the window token; a pause lasts two minutes and ends with off or hiding. `/api/word`:
     stop and wait with control stop; go on resumes only during a pause and without control; "cancel" and everything else answer `{}`.
   - `test_pause_then_control`: pause, control given, "go on" (nothing), "stop" (stops, and the pause is gone), control ends, "go on" (nothing).

   Then replace `_STOP_WORDS`, `_STOP_EXTRA` and `_stop_re` (6168-6178) with:

   ```python
   # what a few words said alone mean (#280): "stop" and "wait" end a task while an agent has control, "hush" only his speech
   VOICE_WORDS = {
       "en": {"stop": r"stop|enough|that's enough", "wait": r"wait|hold on|hang on", "go": r"go on|carry on|keep going|continue",
              "hush": r"shush|shh+|quiet|be quiet|shut up|stop talking|thanks?(?: you)?|got it"},
       "nb": {"stop": r"stopp|det holder", "wait": r"vent", "go": r"fortsett|gå videre", "hush": r"vær stille|hysj|(?:ok )?takk"},
       "pl": {"stop": r"stop|wystarczy", "wait": r"czekaj|poczekaj", "go": r"kontynuuj|mów dalej", "hush": r"cicho|ciszej|dzięki|dziękuję"},
   }


   @lru_cache(maxsize=3)
   def _voice_words_re(lang):
       groups = []
       for kind, en in VOICE_WORDS["en"].items():
           words = en + ("|" + VOICE_WORDS[lang][kind] if lang in VOICE_WORDS and lang != "en" else "")   # (English always works)
           groups.append(rf"(?P<{kind}>(?:{words})(?:\W+(?:{words}))*)")
       return re.compile(_STOP_WRAP + "(?:" + "|".join(groups) + ")" + _STOP_TAIL)


   def voice_word(said, lang):
       """"stop", "wait", "hush" or "go" when that is all that was said, else None."""
       m = _voice_words_re(lang).fullmatch((said or "").strip(" .,!?").replace("\u2019", "'").casefold())
       return m and m.lastgroup
   ```

   In `Wake`: `paused_until = 0.0`, `stopping = None`, and

   ```python
   @staticmethod
   def controlled():
       """An agent holds the desktop: through ai-mirror, or by a permission given in Nixi mode."""
       g = GRANTS.snapshot()
       return Mirror.snapshot()["owner"] == "agent" or g["agentDesktop"] or g["foreground"]

   @classmethod
   def paused(cls):
       return time.monotonic() < cls.paused_until

   @classmethod
   def stop_task(cls):
       """stop_all() off the wake loop (it can take ten seconds), one at a time."""
       if not (cls.stopping and cls.stopping.is_alive()):
           cls.stopping = threading.Thread(target=stop_all, daemon=True)
           cls.stopping.start()
       cls.paused_until = 0.0

   @classmethod
   def only_words(cls):
       """The mic is open just to hear "stop" or "go on": everything else is dropped."""
       return not (CFG.get("wake_word") or cls.speaking() or cls.window_open())
   ```

   `should_run()` (6460) ends with
   `return bool(CFG.get("wake_word") or CFG.get("barge_in") and (cls.controlled() or cls.paused())) or time.monotonic() < cls.follow_until`.

   `session()` sets `only = cls.only_words()` where a word starts (6540), passes it to both `check()` calls, and its loop condition (6489)
   gets `and not only` in the part that lets you finish. `window_open()` and `in_window()` are false while paused, and `talking_until()`
   opens no window then.

   `check(cls, pcm, started, only=False)`: right after `phrase` is made (6568) and before the "not you" test:

   ```python
   if only and not cls.should_run():        # hidden, a meeting, or nothing left to stop or resume
       return
   talking, held, kind = cls.speaking(), cls.controlled(), voice_word(phrase, stages.lang_active())
   if held and kind in ("stop", "wait"):
       if talking:
           BUS.pub(t="barge", listen=False, text="")
           cls.hush()
       cls.stop_task()
       return
   if cls.paused() and not held and kind in ("go", "stop", "hush"):
       BUS.pub(t="resume" if kind == "go" else "unpause")
       if kind == "go" or not talking:
           return
   if talking and kind in ("stop", "wait", "hush"):
       BUS.pub(t="barge", listen=False, text="", **({"pause": True} if kind == "wait" else {}))
       cls.hush()
       return
   if only:
       return
   ```

   The old stop test (6584-6588) goes. Next to `/api/speaking` (14735), neither in `TOOL_PATHS`:
   - `/api/pause`: `{"on": true}` sets `Wake.paused_until` to now + 120 s and closes the follow-up window; anything else sets it to 0.
     `/api/sleep` with `on` also sets it to 0.
   - `/api/word`: `voice_word` of the text. Stop or wait with `Wake.controlled()`: `Wake.stop_task()` and `{"do": "stop"}` (the page hears
     the result from the `stop_all` event). Go with `Wake.paused()` and no control: `{"do": "resume"}`. Else `{}`.
   → verify by `python3 -B .github/ci/run_tests.py test_stop_words.py test_lang.py test_heard_counts.py test_stop_all.py test_situation.py test_floor_wiring.py test_phone.py test_whatsapp.py test_mic_choice.py`
   Deps: none
   Traps: tests must not import the server under the real HOME (`_ServerEnv` does it right). New names in `server.py` must not exist
   already: `grep -nE '^(def |class )?(VOICE_WORDS|_voice_words_re|voice_word)\b' app/server.py` before adding. Never the live ai-mirror.
   Skills: none

2. **The page.** `app/static/index.html`, `tests/voice_fit.mjs`.
   Test first, a new part "words" in `voice_fit.mjs`, once with the server's voice and once with the page's voice. The answer comes
   through `send()` with several sentences in one piece, and the test reads what is really played:
   - Paused in the second of three sentences, "go on" speaks from the second (at the earliest the first), in order, nothing missing, and
     the captions are not written twice. The same while the answer still arrives, with a sentence during the pause and one after "go on".
   - `/api/say/stop` is held back while "go on" is said: the resumed sentences are still played.
   - "Go on" says nothing after: a new question, `/new`, `/cd`, "continue this chat", stop, a hush word, mute, a click that interrupts,
     hiding, quiet, a call, a `stop_all` event, two minutes (faked clock). Also with a sentence still being made at that moment.
   - Another agent's message (`strict`) is not kept. A recording started by his name does not end the pause.
   - Typed "stop" with control only the server knows of is answered by `/api/word` and never becomes `/api/stop` or a question, also
     with the camera on or something attached. "Cancel" during a turn still posts `/api/stop`. If `/api/word` fails, all goes as today.

   Then:
   - `enqueue()` (3321): unless `o.strict`, push `v={text,o:{follow:o.follow,reply},start:0,dur:0}` on `voiceQ`, and put `v` on the
     `spkMap` entry or the queue item. When it starts (the `spk` event, 3702, or `src.start`, 3476) set `start` and `dur`. A skipped or
     failed one is taken out, and so is one that is over when the next is added.
   - `shush()` (3488) empties `voiceQ`, and makes `sayChain` wait for the `/api/say/stop` it sends, so nothing said later can be wiped by it.
   - `pauseVoice()`: copy the entries that are not over, then `agentStop()`. The one being played is split at its sentence ends, and
     sentences that ended before 90 % of the time passed (by length) are left out. If anything is left:
     `PAUSED={items,reply}` with the last entry's reply, a two-minute timer to `dropPause()`, and `/api/pause` on.
   - `dropPause()`: clear it, and `/api/pause` off. These posts go through one promise chain, as in `floorPage()`.
   - `resumeVoice()`: `dropPause()`, `RESUMED={reply,ep:sayEpoch}`, then `enqueue()` each item without a caption.
   - `flush` in `send()` (5490): `cut` is also false when `RESUMED` is this reply and `sayEpoch` has not moved since. If it is cut and
     `PAUSED` is this reply, the text is written on screen as today and also added to `PAUSED.items`.
   - `onEvent`: `barge` with `pause` calls `pauseVoice()`, with `listen` keeps a pause, any other ends it; `resume` calls
     `resumeVoice()`; `unpause` and `stop_all` call `dropPause()`.
   - `send()`: after `steerRid` is decided (5424) and before `STOP_ONLY`, for a text of at most five words that is no stage or action:
     ask `/api/word`; `stop` returns, `resume` calls `resumeVoice()` and returns. After that, every message calls `dropPause()`: this
     covers questions, quick answers, steering and slash commands.
   - `dropPause()` also in `nixiHidden` (6985), `onSituation` where it shushes (3963), `toggleMute`, `interrupt`, and "continue this
     chat" (5677).
   → verify by `python3 -B .github/ci/run_tests.py test_voice_fit.py test_steer_fit.py test_mirror_fit.py test_grant_fit.py test_agent_voice_fit.py test_cancel_fit.py test_heard_fit.py test_remember_fit.py`
   Deps: 1
   Traps: headless Chromium with `--disable-gpu` only. `test_mirror_fit.py` fails now and then without this change (#289). `send()` now
   waits for one more local answer: `timing` and `steerRid` must be decided before it, and `current()` asked after it.
   Skills: none

3. **The text.** `docs/GUIDE.md:50`, `app/static/index.html:1256`, and the showcase: its list of stop words (`docs/SHOWCASE.md:256`), and
   `docs/media/coverage.py` with its inventory, which look for the old name `_STOP_WORDS`.
   The guide's "Interrupting" paragraph becomes a table of the words and what they do with and without an agent in control, in three
   languages, and says: say the word alone; a television or his own voice can set it off; it takes a second or two and loud
   music can drown it; it does not work when he is hidden, or in a meeting, call, recording or voice note; the sure ways are the Stop
   button and Super+Shift+Esc; "go on" works for two minutes; when the microphone is open with the wake word off.
   The setting's small text: `Say “stop” or “wait” while he talks. While an agent controls your desktop, or an answer is paused, the mic listens for these words too, even with “hey Nixi” off.`
   → verify by `python3 -B .github/ci/run_tests.py test_docs_names.py test_settings_fit.py`
   Deps: 1, 2
   Traps: text that is too long can break the Settings size test.
   Skills: none

## Post-merge

1. After the next deploy, on p620, with the owner: "stop" during a silent task, with the wake word on and off; "wait" and "go on".

## Tests

The commands above, then the full suite. All pass, apart from #289. The new tests fail on the old code.

## Rollback

Revert the merge. Nothing is stored and no setting changes.

## Deviations

- Steps 1 and 2 also change `tests/camera_fit.mjs` and `tests/stages_fit.mjs`: short messages now ask `/api/word` first, and these tests listed every request or expected the next one at once.
- The server cuts his speech itself, before it ends the task, also for a typed stop (GitHub review F1).
- "Go on" uses the word times the voice gives, and guesses by length only when there are none (diff review F5).

## Evidence

- 1 red: `nix develop -c python3 -B .github/ci/run_tests.py test_stop_words.py` → FAILED (errors=15) on the old server
- 1: `python3 -B .github/ci/run_tests.py test_stop_words.py test_lang.py test_heard_counts.py test_stop_all.py test_situation.py test_floor_wiring.py test_phone.py test_whatsapp.py test_mic_choice.py` → 9/9 files passed; six deliberate breakages are each caught
- 2 red: `nix develop -c python3 -B .github/ci/run_tests.py test_voice_fit.py` → FAILED on the old page (it has no pause: `dropPause is not defined`)
- 2: `python3 -B .github/ci/run_tests.py test_voice_fit.py test_steer_fit.py test_grant_fit.py test_agent_voice_fit.py test_cancel_fit.py test_heard_fit.py test_remember_fit.py` → 7/7 files passed; nine deliberate breakages are each caught. `test_mirror_fit.py` failed once under load and passed when run again (#289)
- 3: `python3 -B .github/ci/run_tests.py test_docs_names.py test_settings_fit.py` → 2/2 files passed
- all: the full suite in 12 parts at 031e088 → 157 of 159 files passed; `test_camera_fit.py` and `test_stages_fit.py` did not expect the page's new question to the server, and pass after the change under Deviations
- 3 (after merging main): `python3 docs/media/coverage.py` → no FAIL line; `test_showcase.py` passes

## Review triage

Codex, plan review, 2026-12-30 (model not reported): NOT READY, 9 findings. All were right. F3, F6 and F8 also changed the spec.

- codex-plan r1: 9 findings
- codex-plan r1 F1 [blocker] what is heard only for these words can be taken for a question, or outlive a meeting starting => fixed (plan/2026-12-30-280-stop-wait-thanks.md)
- codex-plan r1 F2 [blocker] a pause can open the follow-up window => fixed (plan/2026-12-30-280-stop-wait-thanks.md)
- codex-plan r1 F3 [blocker] the page can miss a stop it does not know of yet, or treat "cancel" as one => fixed (spec/2026-12-30-280-stop-wait-thanks.md)
- codex-plan r1 F4 "go on" works under an agent's control, and a pause survives a stop => fixed (plan/2026-12-30-280-stop-wait-thanks.md)
- codex-plan r1 F5 old sentences can join a later pause or another chat => fixed (plan/2026-12-30-280-stop-wait-thanks.md)
- codex-plan r1 F6 one queued piece can hold several sentences => fixed (spec/2026-12-30-280-stop-wait-thanks.md)
- codex-plan r1 F7 a late "stop speaking" can wipe what "go on" queued => fixed (plan/2026-12-30-280-stop-wait-thanks.md)
- codex-plan r1 F8 "thank you" and "dziękuję" are dropped as noise before the check => fixed (spec/2026-12-30-280-stop-wait-thanks.md)
- codex-plan r1 F9 the test of two stops at once can pass on a failed stop => fixed (plan/2026-12-30-280-stop-wait-thanks.md)

Codex, diff review, 2026-12-30 (model not reported): NOT READY, 8 findings. Six were right; two ask for something the approved spec decides otherwise.

- codex-diff r1: 8 findings
- codex-diff r1 F1 [blocker] a bare "stop" ends a task although "Interrupt him by voice" is off => fixed (app/server.py)
- codex-diff r1 F2 [blocker] a spoken mail notice can be paused and replayed => fixed (app/static/index.html)
- codex-diff r1 F3 [blocker] typed "go on" reaches the agent while it has control => rejected: spec section 4 says anything but a paused answer goes on as today, and "continue" is a real message to an agent; the guide now says so
- codex-diff r1 F4 [blocker] a meeting or hiding him during transcription does not stop the stop => fixed (app/server.py)
- codex-diff r1 F5 a long number makes "go on" skip words => fixed (app/static/index.html)
- codex-diff r1 F6 two stops at the same moment both run => fixed (app/server.py)
- codex-diff r1 F7 a quick typed "go on" overtakes the pause => fixed (app/static/index.html)
- codex-diff r1 F8 a typed stop of more than five words is a message => rejected: the five-word limit is in spec section 4
- codex-github r1: 1 finding
- codex-github r1 F1 a typed stop can cut off its own "Control is back with you" => fixed (app/server.py)
