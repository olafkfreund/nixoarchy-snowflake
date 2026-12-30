---
status: draft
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
  - tests/test_lang.py
  - tests/voice_fit.mjs
  - docs/GUIDE.md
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
4. **"Go on"** continues a paused answer from the sentence he was in. It never starts a task or gives control.
5. **The microphone** is also open while an agent has control or an answer is paused, only with "Interrupt him by voice" on, and never
   when he is hidden, or in a meeting, a call, a recording or a voice note. If it is open only for this, all other words are dropped.
6. **A pause** ends after two minutes, or with a new question, stop, a hush word, mute or hiding him. The rest is on screen at once.
   Mail, phone announcements and other agents' messages cannot be paused: "wait" ends them.
7. **"Hey Nixi, stop", a click and "stop", and typing it** do the same.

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

1. **The server.** `app/server.py`, `tests/test_stop_words.py` (new), `tests/test_lang.py:109-112`.
   Tests first. They use `_ServerEnv` and the mocks of `tests/test_heard_counts.py:115` (no microphone, no HTTP listener):
   - `test_words`: the table of 56 phrases, per language; `test_longer_sentences_mean_nothing`: 21 phrases, per language.
   - `test_stop_and_wait_end_a_task`: `Wake.check` for both words, three languages, silent and talking, for each of the three kinds of
     control: `stop_all` is called once, on another thread, and nothing is sent to the page but the end of his speech. Without
     control, with owner `pending`, `off` or unknown: never.
   - `test_hush_words_never_end_a_task`; `test_wait_pauses_and_go_on_resumes` (the events, and "go on" without a pause does nothing).
   - `test_one_stop_at_a_time`: a second "stop" while `stop_all` runs starts no second thread. `test_voice_and_button_together`: two
     `stop_all()` calls overlap on the fake bridge of `tests/test_stop_all.py`; both return, and control is off.
   - `test_when_the_mic_is_open`: `should_run` for wake word on and off, "Interrupt him by voice" on and off, control, pause, hidden,
     meeting, call and recording.
   - `test_only_these_words_when_the_wake_word_is_off`: "hey Nixi, what time is it" and "not you" publish nothing and stop nothing.
   - `test_pause_route` (window token only, two minutes, off, and hiding ends it); `test_quick`: "stop" and "wait" with control stop,
     also when the text would match music or memory; "go on" answers `resume` only during a pause; without either, the old answer.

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
   ```

   `should_run()` (6460) ends with
   `return bool(CFG.get("wake_word") or CFG.get("barge_in") and (cls.controlled() or cls.paused())) or time.monotonic() < cls.follow_until`.

   In `check()`, right after `phrase` is made (6568) and before the "not you" test:

   ```python
   talking, kind = cls.speaking(), voice_word(phrase, stages.lang_active())
   if kind in ("stop", "wait") and cls.controlled():
       if talking:
           BUS.pub(t="barge", listen=False, text="")
           cls.hush()
       cls.stop_task()
       return
   if talking and kind in ("stop", "wait", "hush"):
       BUS.pub(t="barge", listen=False, text="", **({"pause": True} if kind == "wait" else {}))
       cls.hush()
       return
   if not talking and cls.paused() and kind and kind != "wait":
       BUS.pub(t="resume" if kind == "go" else "unpause")
       return
   if not (talking or follow or CFG.get("wake_word")):      # the mic was open only for these words
       return
   ```

   The old stop test (6584-6588) goes. `/api/pause` next to `/api/speaking` (14735): `{"on": true}` sets `Wake.paused_until` to now +
   120 s, anything else to 0; it is not in `TOOL_PATHS`. `/api/sleep` with `on` sets it to 0.
   `/api/quick` (14533), before anything else reads the text: stop or wait with `Wake.controlled()` runs the stop that "take control
   back" runs today (14557-14558, moved into a small function that both use); go with `Wake.paused()` returns
   `{"handled": True, "resume": True}`.
   → verify by `python3 -B .github/ci/run_tests.py test_stop_words.py test_lang.py test_heard_counts.py test_stop_all.py test_situation.py test_floor_wiring.py test_phone.py test_whatsapp.py test_mic_choice.py`
   Deps: none
   Traps: tests must not import the server under the real HOME (`_ServerEnv` does it right). New names in `server.py` must not exist
   already: `grep -nE '^(def |class )?(VOICE_WORDS|_voice_words_re|voice_word)\b' app/server.py` before adding. Never the live ai-mirror.
   Skills: none

2. **The page.** `app/static/index.html`, `tests/voice_fit.mjs`.
   Test first, a new part "words" in `voice_fit.mjs`, once with the server's voice and once with the page's voice: a three-sentence
   answer is paused in its second sentence; "go on" speaks the second and third again, in order, once, without writing the captions
   twice. The same while the answer is still arriving, with a fourth sentence that comes during the pause and a fifth after "go on".
   A new question, stop, a hush word, mute, hiding him and two minutes (faked clock) end the pause and tell the server. A message from
   another agent (`strict`) is not kept. During the pause a recording started by his name does not end it. Typed "stop" while an agent
   has control posts `/api/mirror/off` during a running turn, and without control `/api/stop` as today.
   Then:
   - `enqueue()` (3321): unless `o.strict`, push `v={text,o:{follow:o.follow,reply},end:0}` on `voiceQ`, dropping entries already
     played; put `v` on the `spkMap` entry or the queue item. When a sentence starts (the `spk` event, 3702, or `src.start`, 3476) set
     `v.end` to when it will be over. A skipped or failed sentence (`spk_skip`, `spk_done` with an id, a null item) sets `v.end=1`.
   - `pauseVoice()`: take the entries with no `end` or an `end` still to come, then `agentStop()`. If there are any:
     `PAUSED={items,reply}` with the last entry's reply, a two-minute timer to `dropPause()`, and `/api/pause` on.
   - `dropPause()`: clear it, and `/api/pause` off. The two posts go through one promise chain, as `floorPage()` does, so they arrive in order.
   - `resumeVoice()`: `dropPause()`, `RESUMED={reply,ep:sayEpoch}`, then `enqueue()` each item without a caption.
   - `flush` in `send()` (5490): `cut` is also false when `RESUMED` is this reply and `sayEpoch` has not moved since. If it is cut and
     `PAUSED` is this reply, the sentence is written on screen as today and also added to `PAUSED.items`.
   - `onEvent`: `barge` with `pause` calls `pauseVoice()`, `barge` with `listen` keeps a pause, any other `barge` ends it; `resume` calls
     `resumeVoice()`; `unpause` calls `dropPause()`.
   - `dropPause()` also in `replyLocal` (5421), before the `shush()` of a new question (5482), in `steerNow`, `toggleMute`, `interrupt`,
     the click that shushes him (7229), new chat (6935) and hiding (3963). Not in `shush()` itself: `startRec` calls it.
   - `send()` (5426): with `steerRid`, `STOP_ONLY` and `mirScreen()||GR.agentDesktop`, call `mirRevoke()`; otherwise as today. In the
     quick answer: `if(q.resume){ resumeVoice(); return; }`.
   → verify by `python3 -B .github/ci/run_tests.py test_voice_fit.py test_steer_fit.py test_mirror_fit.py test_grant_fit.py test_agent_voice_fit.py test_cancel_fit.py test_heard_fit.py`
   Deps: 1
   Traps: headless Chromium with `--disable-gpu` only. `test_mirror_fit.py` fails now and then without this change (#289).
   Skills: none

3. **The text.** `docs/GUIDE.md:50`, `app/static/index.html:1256`.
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

None yet.

## Evidence

## Review triage
