---
status: draft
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

While something holds it (`visit_hold()`), it waits in `Desk.kept`. Plain visits make room for a note, never the other way round. The answer to the sender is the same in both cases, so it
doesn't reveal a meeting. When the answer is lost, Nixi says "I don't know whether razer got it" and doesn't send again. An older machine refuses the unknown question, which
arrives as `unreadable`; for this one question the sentence is "razer can't do that yet, or its answer was broken."

**Free.** `/api/quick` recognises the sentence and starts one request in `Asker` (`_begin`, so Stop, closing and a newer visit end it). It asks every machine in `PEERS` the
question `load` with `ask()`, at most four at a time, and reads this machine with `collect("load")`. `ask()` keeps its rule: after "no" a machine isn't asked another way.
The page first gets the list of names (small windows that are still dark), and then each answer as it arrives. Order of the result: lowest processor use, then most free memory, then the
order in the configuration. Without a processor reading a machine can't win. Nixi says one sentence: "razer is the least busy: 4 percent." When nobody can be compared: "I couldn't compare them."

The page draws a new card kind `free`: a grid of small windows (`nw`), each with the machine's name on the plate, its Nixi's head (`miniNixi()`, or `plainMachine()` when there is none), and two
meters. The best one has the bright edge **and** the words "least busy". Dark windows say why. Nothing moves except the windows opening.

**Back.** `visits.Watch` keeps `{machine: until}` in memory and one thread. Every 30 seconds it tries to connect to the machine's visit port, or else its status port: connected or refused means the
machine is there, anything else means it isn't. Nothing is sent and no key is used. When asked: if it is there already, he says so and doesn't wait. When it is back: wait until
`card_hold()` is empty, check once more that it is still there, then start a normal visit with the question `ok` and tell the page to open it, with the sentence "razer is back." If its Nixi isn't up yet within two minutes,
the visit shows what visits show then. One wait for each machine; asking again starts the 24 hours again.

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

- O1: `test_visit_ask.py`-style tests with fake doors: order, equal values, no reading, "no", too slow, more than four, Stop and a newer visit in between; a page test in both themes with long names and six machines.
- O2: two desks in one test: shown; held and then shown after a full list of kept visits; twice in a minute shown once; scene off; lost answer.
- O3, O4: fake clock and a fake connect: there already, back after some rounds, gone again before it is shown, held, cancelled, 24 hours, visits off. One test with a real local port: refused counts as there.
- O5: phrases in three languages with the names used today; the texts of a visit appear in no conversation.
- O6: a desk with the old question list.
