---
status: approved
issue: 292
intent: intent/2027-01-01-292-visit-everyday.md
---

# Spec: visits for every day

## Design

**The note is a fourth question.** `visit_wire.QUESTIONS` gets `built`; its readings are an empty object. So it goes through the door, the socket, the key, the
limits and the switches that exist (`app/visit_serve.py`, `Desk._one`), and razer's Nixi turns up and says "I'll put it on the desk." On razer `Desk` handles it like a visit, with three differences:

- It collects nothing.
- It is shown also when a visit was shown less than a minute ago. The same note from the same machine within a minute is answered the same and shown once.
- It is shown also when the scene is switched off (`visit_scene`): then as the small line that kept visits use.

While something holds it (`visit_hold()`), it waits in a list of its own, `Desk.notes` (one entry for each machine, so a second one only renews the first). When the hold ends, every note is shown
with its own line, before the one line for kept visits, and it isn't counted in that line's "+1". The switch for the scene is looked at where a *scene* is published, not where a note is. The answer to the sender is the same in both cases, so it
doesn't reveal a meeting. When the connection ends after the request was sent, nobody knows whether it arrived: for a note `hung`, `slow` and a reply that can't be read all become the case `unsure`, "I don't know whether razer got
it", and nothing is sent again. A note never falls back to the status service: that only gives readings. An older door refuses the unknown question with HTTP 400 before it reaches its desktop: for a
note that is the case `old`, "razer can't do that yet." A new door in front of an old desktop hangs up: `unsure`. The door's own limit (one request in 2 seconds, HTTP 429) stays and says "busy".

**Free.** `/api/quick` recognises the sentence and starts one request in `Asker` (`_begin`, so Stop, closing and a newer visit end it). It asks every machine in `PEERS` the
question `load` with `ask()`, through one pool of four threads that all comparisons share, so a second one never makes it eight; a job whose request has ended returns before it asks anything, and reads this machine with `collect("load")`. `ask()` keeps its rule: after "no" a machine isn't asked another way.
Every event is the whole picture so far (all machines, each with its state), with a counting number: the page draws the newest and can miss any of the others. `/api/quick` returns the first one.
The card belongs to the request: closing it, or putting another card in its place, ends the request with the same call that ends a visit; an event for an ended id is dropped and never opens the card
again. Showing the card itself doesn't end its own request (today every card but a visit ends the visit, `index.html:4726`). Order of the result: lowest processor use, then most free memory, then the
order in the configuration. Without a processor reading a machine can't win. Nixi says one sentence: "razer is the least busy: 4 percent." When nobody can be compared: "I couldn't compare them."

The page draws a new card kind `free`: a grid of small windows (`nw`), each with the machine's name on the plate, its Nixi's head (`miniNixi()`, or `plainMachine()` when there is none), and two
meters. The best one has the bright edge **and** the words "least busy". Dark windows say why. Nothing moves except the windows opening.

**Back.** `visits.Watch` keeps `{machine: until}` in memory and one thread. Every 30 seconds it tries to connect to the machine's visit port, or else its status port: connected or refused means the
machine is there, anything else means it isn't. Nothing is sent and no key is used. When asked: if it is there already, he says so and doesn't wait. When it is back:

1. For up to two minutes the watcher asks, every 10 seconds, whether the visit port *accepts* (its Nixi's door is up). A machine without a door skips this. After two minutes it goes on anyway.
2. It waits until `card_hold()` is empty and no other visit, comparison or command is running.
3. It looks once more that the machine is there. If not, the wait goes on as before.
4. Under the watcher's lock it takes the entry out of the list, if it is still the same entry. Only who took it may start the visit. Cancelling, asking again, or switching visits off replaces or removes the
   entry, also while step 3 is running, and then nothing opens.
5. It starts a normal visit with the question `ok`, and the event `visit_call` makes the page open it, with the sentence "razer is back."

Two machines that return together come one after the other (step 2). Switching visits off empties the list at once, in the settings route. One wait for each machine; asking again starts the 24 hours again.

**Sentences** (`visit_phrase()`, whole sentences only, in `app/lang/*.json`, with two or three variants each):

| | English | Norwegian | Polish |
|---|---|---|---|
| free | which machine is free | hvilken maskin er ledig | który komputer jest wolny |
| note | tell {machine} the build is done | si til {machine} at bygget er ferdig | powiedz {machine} że kompilacja się skończyła |
| back | tell me when {machine} is back | si fra når {machine} er tilbake | daj znać kiedy {machine} wróci |
| stop | stop waiting for {machine} | slutt å vente på {machine} | przestań czekać na {machine} |

With visits off, or a machine that isn't set up, the sentences go where they go today.

## Alternatives rejected

- **A new request and key for notes.** The note is one fixed sentence; the existing path already has the limits.
- **Free text.** Then another machine could put any words on the screen.
- **Waiting through the status round** (`peers.on_round`). It needs the status key and the switch for remarks, and it calls a wrong key "down".
- **Remembering a wait over a restart.** One more file, for a wait that is at most a day. He says it when he begins.

## Risks

- A machine with a closed port that drops instead of refusing looks away until its Nixi is up. Both of the owner's have the port open.

## Verification

- O1: fake doors: order, equal values, no reading, "no", too slow. First four answers held, then a second comparison: never more than four open, and no queued job of the first one asks. Page: two answers before
  `/api/quick` returns; the card closed before the third: it doesn't come back and nothing is said. Both themes, long names, six machines.
- O2: a real door and desk: shown; held, then a plain visit, then released with the scene off: the note is shown once, as itself; a second one after 3 seconds shown once, and after 1 second "busy"; a door that
  accepts and hangs up: one POST, no request to the status service, "I don't know".
- O3, O4: fake clock and connect: there already; back after some rounds; a door that opens after 40 seconds, and one that never does; gone again; held; the last look paused while it is cancelled, renewed, or visits go
  off and on: nothing opens, or only the new one; two at once: one after the other; 24 hours. A real local port: refused counts as there. A page test: `visit_call` opens the visit by itself.
- O5: phrases in three languages with the names used today; for the note, the comparison and the return, nothing reaches the history or an agent's turn (as `tests/test_visit_phrases.py:198`).
- O6: the HTTP handler with the old question list (400): "can't do that yet", and `load` still works; the same for an old desktop behind a new door: "I don't know".
