---
status: approved
issue: 298
intent: intent/2026-12-31-298-visit-commands.md
---

# Spec: run a command from a fixed list on another machine

Below, razer asks and p620 runs. Any two machines work the same way.

## Design

### 1. The commands

Four, fixed in the code. The asking machine sends only a name; what it does is written on the machine that runs it.

| Name | What p620 does | It counts as done when |
|---|---|---|
| `lock` | `loginctl lock-session` | the screen is seen to be locked within 3 seconds |
| `pause` | pauses every player | no player is playing |
| `restart-nixi` | Nixi's own restart | the new Nixi is running and finds the request in its record |
| `suspend` | `systemctl suspend`, 2 seconds after answering | never claimed: razer says "p620 is going to sleep" |

### 2. Who allows what

`services.nixi-visit.callers.*.commands` on p620 says, per machine, `ask` or `allow` for each name. It is empty by default, and then
nothing can run. `restart-nixi` and `suspend` accept only `ask`; the build fails otherwise. The list is part of the NixOS configuration, so
changing it needs a deploy. It reaches the door as arguments, not through a file that Nixi or an agent could change.

A caller with commands also has a second key, `commandKeyFile`. The build fails when it is missing or the same path as another key, and
the door does not start when two keys have the same content.

Settings can only make it stricter: visits off, or off for that machine, stops its commands too.

### 3. The path

Two new requests on the door, both checked against the command key:

- `POST /v1/command` with a name, a random id and the visitor's look.
- `POST /v1/command/status` with the id, and `cancel` to withdraw. razer asks every 2 seconds until there is a result.

The door refuses a name that is not on that caller's list. It passes the rest, with `ask` or `allow`, to Nixi through the socket visits use.
Requests keep the limits visits have; status requests have a limit of their own, one per second. One command runs at a time.

**An id runs once.** Nixi writes it to the record before it starts. The same id again gets the recorded result, also after a restart.

### 4. On p620

- **`allow`:** Nixi does it, and p620's scene says "Razer locked this screen."
- **`ask`:** a card: "Razer wants to put this computer to sleep", with Allow and No. Allow needs a real mouse, pen or touch click with
  the click key, as other protected cards do. Voice, the keyboard and an agent can't approve it. After 60 seconds it counts as No.
- **Locked, in a meeting or hidden:** a command that needs a click is refused at once with "nobody can click there now". The two
  allowed ones still run.
- **razer goes quiet:** no status request for 6 seconds withdraws the card. "Stop" on razer withdraws it at once.

**The record** is a file of p620's Nixi: time, machine, command, result, for the last 200. Settings shows the last 20 under visits.

### 5. On razer

- Phrases in English, Norwegian and Polish: "lock p620", "ask p620 to lock its screen", "pause the music on p620", "restart Nixi on
  p620", "put p620 to sleep". Only a full match counts, and only with a machine that has a command key.
- They start from your words, typed or spoken, never from an agent's reply or another machine's answer. No tool is added for agents.
- Nixi never tries again by itself. When the answer is lost it says "I don't know whether p620 did it."
- The scene is the one for visits. p620's Nixi says what it did; every sentence is razer's own template.

### 6. The settings around it

`nixi-nixarchy` gets `peers.*.commandKeyFile`, and `nixos_config` gets the key and the list. Each is its own small change after this one.

## Alternatives rejected

- **Your own commands in the list.** Useful, but each needs its own words, result and check. Better once these four are proven.
- **Commands over SSH.** That key would open a whole shell, which is what O2 rules out.
- **One request that waits for the click.** It would hold one of the door's four places for a minute.
- **The same key as for questions.** A stolen one would then do more than show numbers.

## Risks

- **An agent on razer runs as you**, so it could read the command key and send a request itself. It gets no further than locking the
  screen or pausing the music; the other two need the click on p620.
- **Misheard words** could lock or pause the wrong machine. Both are easy to undo.
- **A suspended p620 can't be woken from razer** through Nixi. The card says so.
- **Suspend stops running work**, such as builds and other agents. The card names how many Nixi tasks run, but doesn't know about others.

## Verification

- O1: two test Nixis on one computer run all four, with stand-ins for lock, pause, restart and suspend; then once each on the real machines.
- O2: unknown names, extra fields and a name missing from the list are refused at the door; no request text reaches a process argument.
- O3: `ask` without a click, with a spoken yes, with the keyboard and with a wrong click key runs nothing; the module check refuses `allow`
  for `suspend`.
- O4: with no `commands`, both new requests are refused and the existing visit tests pass unchanged.
- O5: the record holds each case, including refused and withdrawn ones; the same id sent twice, also across a restart, runs once.
- O6: the question key gets 403 on both new requests, and the command key gets 403 on a visit.
