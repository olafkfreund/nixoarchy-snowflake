---
status: approved
issue: 210
author: olafkfreund
---

# Intent: Consent names who receives your data; diagnostics scrub secrets

## Problem

**Nobody is told where a picture of the screen goes.**

- `capture` takes a window, the screen, a region or the clipboard and hands it on (`app/server.py:1550`).
  `capture_camera` does the same for the webcam (`app/server.py:1703`). Neither says which company receives it.
- The agent can start a capture itself during a task (`app/server.py:12469-12471`).
- In Nixi mode the picture goes to the bridge with the prompt (`app/server.py:7959`). Which company that
  reaches depends on the agent chosen (`app/server.py:144`). Changing the agent changes the receiver, silently.
- One receiver is already handled well. The ElevenLabs voice is off until you read a notice and tick "I
  understand" (`app/server.py:224`, `app/static/index.html:1192-1193`). There is nothing like it for pictures.

**"Copy diagnostics" can leak a key.**

- `redact` blanks the home folder, the user name, email addresses and this run's token
  (`app/server.py:11383-11396`). It knows no API key shapes.
- The report ends with the last 60 lines of `server.log` (`app/server.py:11483-11486`). A provider error
  printed there can quote a key, an auth header or a signed URL.
- The shapes are already known elsewhere. `SECRET_LINE` lists them for agent sessions, and drops whole lines
  (`app/server.py:7658-7662`, `:7746-7748`). Diagnostics does not use it.

freefall (MIT) ties consent to the set of receivers and asks again only when that set changes (freefall
`clients/core/src/consent.rs:83-137`). It scrubs key shapes from every error it shows (freefall
`src/freefall/redact.py:51-110`).

## Proposed outcome

- **O1.** Before the first screenshot, camera frame or clipboard picture leaves the machine, a card names each
  company that will receive it. Nothing is captured for sending until you say yes.
- **O2.** If you say no, or do not answer, nothing is sent and Nixi says so.
- **O3.** After a yes, the same receivers are not asked about again, across restarts.
- **O4.** When the set of receivers grows (another agent, another company), the card comes back once and names
  what is new.
- **O5.** Settings shows who receives what today, and lets you take the yes back.
- **O6.** "Copy diagnostics" contains no API keys, auth header values, signed URL queries, passwords inside
  URLs or JWTs. Each is replaced in place, so the rest of the line stays readable.
- **O7.** Git commit ids and Nix store paths stay readable in diagnostics.
- **O8.** The ElevenLabs switch and its notice keep working as they do today.

## Affected users and systems

- **Everyone who lets Nixi look:** "look at this window", the camera, and captures the agent starts.
- **Companion:** `app/server.py` and `app/static/index.html` (olafkfreund/nixoarchy-snowflake).
- **Bridge:** olafkfreund/nixi-nixarchy decides which agent runs. The companion reads that choice; no bridge
  change is expected.
- **People who file bug reports** with "Copy diagnostics" or `nixi-companion diagnostics`.
- **Hosts:** check p620 first. razer deploys via p620. p510 needs the owner's OK.

## Constraints

- **Only the user says yes.** The agent cannot answer the card, and no setting written by an agent counts.
- **Fail closed.** If the receivers cannot be worked out, ask. If the answer cannot be stored, do not send.
- **Name only what we know.** Where the company is not knowable from our settings, say so in plain words.
- **Consent is not control.** It grants no desktop control and no trust level. ai-mirror's grant and the
  bridge's Guide and Mechanic stay as they are.
- **Do not weaken what exists:** the ElevenLabs notice (`app/static/index.html:1192-1193`) and the key file
  checks (`app/eleven.py:36-59`).
- **Scrub without hiding the bug.** Status codes, error names and hosts stay. Over-scrubbing must not eat store
  paths or commit ids, which `PLAIN` already protects for sessions (`app/server.py:7662`).
- **One list of shapes.** Diagnostics and session reading share the same patterns.
- **Tests** use `nixi_env`, never the real HOME. No new dependencies.
- **Licence.** Patterns copied from freefall keep its MIT notice. Patterns written fresh need none.

## Open questions

1. **What counts as "leaving the machine".** Pictures only (screen, camera, clipboard image), or also copied
   text and window text? Every typed or spoken prompt already goes to the agent's company; should the first
   prompt get the card too? Proposed: pictures and captured text, not ordinary prompts.
2. **Naming the company.** Claude means Anthropic and Codex means OpenAI. OpenCode can point at any provider,
   or at a local model. What does the card say then? Proposed: "the provider set in OpenCode", and no card
   only when we can prove nothing leaves.
3. **Direct mode.** Outside Nixi mode the companion runs Claude Code itself (`app/server.py:7437`). Same card,
   naming Anthropic? Proposed: yes.
4. **ElevenLabs.** Keep its own switch and tick as they are, and only list it under O5? Or fold it into the new
   card? Proposed: keep it, list it.
5. **Answering by voice.** When you ask by voice and the window is hidden, may a spoken "yes" accept? A
   speaker could say yes. Proposed: on-screen only; Nixi says he needs your OK on screen.
6. **Pre-accepting in Nix.** May the home-manager module set the accepted receivers? Proposed: no.
7. **Taking it back.** Does withdrawing also delete kept screenshots (`app/server.py:1553` keeps the last 30)?
   Proposed: yes, clear the folder.
8. **How far the scrub reaches.** Diagnostics only, as the issue says, or also `server.log` as it is written
   and error text shown in cards? Proposed: diagnostics now; the rest is a later issue.
9. **Copy or write fresh.** Extend our `SECRET_LINE` shapes and add what is missing (signed URL queries, URL
   passwords, JWTs, more auth schemes), or copy freefall's pattern table with its notice? This repo has no
   `NOTICE` file yet. Proposed: write fresh on top of `SECRET_LINE`.
10. **Phone and WhatsApp.** They have their own switches (`app/server.py:279-280`). Out of scope? Proposed: yes,
    list them under O5 only.

**Team plan (proposal).** Codex: the scrub patterns and their tests (small, tricky regular expressions). agy: the
"who receives what" list in Settings with its page tests (independent of the gate). Manager: the consent record
and the gate in the capture paths, which touch every sender in order. A provider other than the implementer
reviews each diff.

## Decisions

Owner, 2026-12-17: every open question above is settled as its "Proposed" answer.
