---
status: approved
issue: 189
intent: intent/2026-12-15-189-camera-phrases.md
---

# Spec: Camera: say when it's off, and accept a camera phrase at the start of a longer request

## Design

Everything is in the page, `app/static/index.html`. The server, its checks and nixi do not change.

### Today

- `CAM_SAY(p)` (`:4693`) builds a regex that matches only when the phrase is the whole request, with an optional
  "hey nixi", "please / can you / could you / nixi" before it and "now / please / nixi / today / right now" after.
- `LOOK_CAM` (`:4694`) is `look at me | how do i look | what am i (wearing|holding) | read this`. `LOOK_THIS`
  (`:4695`) is `look at this / that`. `CAMLIVE_ON` / `CAMLIVE_OFF` (`:4696-4697`) start and stop camera live view.
- `send()` attaches the camera only when `info.camera` is on (`:4863`). With it off, the words go to the agent as
  plain text (`:4853-4854` and `:4863` all test `info.camera`), and the agent says it has no camera.

### O1: say the camera is off

In `send()`, inside the `if(!opts.stage){ ... }` phrase block, before the `LIVE_ON` line (`:4855`), add one line:

```js
if(!info.camera && !atts.length && (LOOK_CAM.test(text)||CAMLIVE_ON.test(text))){ capShow(); setYou(text);
  replyLocal(pageLine('page.cam_off',"My camera is off. Turn it on in Settings → Camera.")); poke('wink',1000); return; }
```

- It uses the same local-reply shape as the lines around it, so nothing goes to the agent and no picture is taken.
- `!atts.length`: when the owner has already attached a screenshot or the clipboard, "read this" means that
  attachment, and it goes to the agent as today.
- `LOOK_THIS` is left out, so "look at this" with Camera off still shoots the screen.
- `CAMLIVE_OFF` is left out: "stop watching me" with Camera off goes on as today.
- `pageLine` is how the page's fixed replies are translated, so the line gets a `page.cam_off` key with the
  English text as its fallback, like `page.live_on`. If the page's language files need the key added, the plan
  adds it to the English file only.

### O2 and O3: a camera phrase at the start of a longer request

Add a second builder next to `CAM_SAY` for phrases that may start a longer request:

```js
// (#189) these can only mean the camera, so they may start a longer request; what follows must not turn them into
// another question ("how do I look up a file?", "look at me later")
const CAM_START=(p)=>new RegExp('^(?:hey\\s+nixi[,\\s]+)?(?:(?:please|can you|could you|nixi)[,\\s]+)*(?:'+p+')'
  +'(?:\\s*$|\\s*[,.!?;:\\u2014\\u2013-]|\\s+(?:and|today|now|right now|honestly)\\b)','i');
const LOOK_CAM=new RegExp(CAM_START('look at me|how do i look|what am i (?:wearing|holding)').source+'|'
  +CAM_SAY('read this').source,'i');
```

- The phrase must be followed by the end, punctuation, or one of "and / today / now / right now / honestly". So
  "look at me and tell me what you think of my shirt", "how do I look today, honestly?" and "what am I wearing?
  be honest" take a picture. "how do I look up a file?", "how do I look for large files?" and "look at me later"
  do not.
- "read this" stays whole-request (`CAM_SAY`), as does `LOOK_THIS`, so "read this file" and "look at this stack
  trace" stay text. `CAMLIVE_ON` / `CAMLIVE_OFF` stay whole-request.
- The whole request goes to the agent with the picture: `send()` already sends `text` unchanged next to the camera
  attachment.
- O1 uses the new `LOOK_CAM`, so "look at me and tell me ..." with Camera off also gets the camera-off reply.
- The comment at `:4692` changes to say which phrases may start a longer request.

### Docs

GUIDE's Camera section: the phrases may start a longer request ("look at me and ..."), "read this" must be the
whole request, and with Camera off Nixi says so.

### Revision 2 (after the Codex plan review)

These replace the matcher and the O1 condition above where they differ.

- **Keep every whole-request match.** `LOOK_CAM` is the old whole-request matcher (`CAM_SAY` with all four
  phrases, so "look at me please" and "what am I holding Nixi?" still count) **or** the new longer-request
  matcher. The longer one only adds matches.
- **Tighter continuation.** Punctuation counts only when a space or the end follows it, so "look at me.txt in the
  project" stays text. A continuation word counts only when a space, punctuation or the end follows it, so "how
  do I look today's orders up?" stays text:
  ```js
  +'(?:\\s*[,.!?;:\\u2014\\u2013-](?=\\s|$)|\\s+(?:and|today|now|right now|honestly)(?=[\\s,.!?;:]|$))'
  ```
- **Follow-ups.** Speech right after Nixi answers reaches `send()` with `follow:true` and no "hey Nixi"
  (`app/static/index.html:3565`). The server takes the picture before the agent can answer `[ignore]` for a remark
  that wasn't meant for Nixi (`app/server.py:12724`, `:12875`). So on a follow-up only the whole-request match
  opens the camera (as today), and the camera-off reply is not given: the request goes to the agent as today,
  which can ignore it.
- **O3 means "no camera".** "look at this stack trace" still matches the screen phrases and shoots the window, as
  today. The check asserts no camera attachment, and the screen attachment as it is today.

## Alternatives rejected

- **Any request that contains a camera phrase.** "Can you look at me and the logs" is fine, but "how do I look at
  memory usage" and "they look at me funny" would open the camera. A picture taken by mistake is a privacy cost,
  so the phrase must start the request.
- **A list of words that may not follow ("up", "for", "into").** Open-ended: every new phrasal verb is a picture
  taken by mistake. A short list of words that may follow fails safe.
- **Let "read this" start a longer request too.** "read this file", "read this page" and "read this error" are
  common requests about the screen or files.
- **Let the agent ask for a picture.** Rejected in #187: the camera opens only on the owner's request.
- **Answer "camera off" from the server.** The page decides whether a request is a camera request, so it is the
  only place that knows; the server never sees a camera attachment when the setting is off.

## Risks

- **A picture taken by mistake** if a longer request starts with a camera phrase but means something else, for
  example "look at me and the screen". The picture is still only sent to the agent the owner is talking to and
  deleted after the reply. The page test pins the cases above both ways.
- **A camera-off reply where the owner meant something else** ("what am I holding up in this queue?" with Camera
  off). The reply says what happened and how to change it, so the owner can rephrase.
- p620 only, after a deploy; no server or nixi change.

## Verification

- O1 (r2: also asserts the reply names Settings → Camera, the attached ask keeps its attachment, and a follow-up
  "look at me" with Camera off goes to the agent):
  `tests/camera_fit.mjs` (run by `tests/test_camera_fit.py`, headless Chromium with `--disable-gpu`). With
  Camera off: "look at me", "how do I look?", "read this", "watch me" and "look at me and tell me about my shirt"
  each send nothing to the agent and take no picture; "look at this" still shoots the window; "read this" with an
  attachment goes to the agent with it.
- O2: the same test, Camera on: "look at me and tell me what you think of my shirt", "how do I look today,
  honestly?", "what am I wearing? be honest" and "Hey Nixi, look at me, what do you think?" each send one camera
  attachment and the whole text.
- O3 (r2: adds "look at me.txt in the project", "how do I look today's orders up?" and a follow-up "look at me
  and tell me about my shirt"; "look at me please" and "what am I holding Nixi?" still take a picture): the same
  test, Camera on: "how do I look up a file?", "how do I look for large files?", "look at me later",
  "read this file please" and "look at this stack trace" go to the agent as text with no camera; the existing
  list stays.
- O4: post-merge on p620, by the owner: Camera on, "look at me and tell me what you think of my shirt" gets a
  reply about the shirt; Camera off, "look at me" gets the camera-off reply.
