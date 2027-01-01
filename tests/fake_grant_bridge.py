"""A fake nixi bridge with real pipes for #253 (not collected: no test_ prefix).

Run as NIXI_BRIDGE='["python3", "<this file>", "<config.json>"]'. Config keys, all optional:
  grants        value of ready.grants: true, "yes", ...; the key absent means ready has no grants field
  ready         more fields for the "ready" line, merged last (ready.signin, #195)
  ready_delay   seconds to wait before "ready"
  ready_gate    file that must exist before emitting the startup event
  startup       event replacing "ready" (for example, a fatal)
  starts        file each process writes its PID to before waiting for readiness
  idle          events emitted right after "ready", before any stdin is read
  turn          events emitted for each "prompt" (default [{"type": "done"}])
  ack           true: answer every message that has an "id" (and "stop") with {type:"ack", of, id, ok:true}
  ack_delay     {id: seconds} delay before that id's ack, each on its own thread (so acks can arrive out of order)
  reply         {message type: event}: the event emitted when a message of that type is read (an ack, a fatal, ...)
  ack_fields    {message type: fields} merged into that type's ack (a stop's parts, forced, ...)
  on            {message type: [events]} emitted as soon as a message of that type is read, before anything else
  log           file each stdin line is appended to
  grandchild    file the pid of a child left running in our process group is written to
  detached      file the pid of a child in its own session is written to; it holds our output open, not our input (#267)
  read_stdin    false: never read stdin (the pipe fills up); default true
  deaf_after    message type: after reading one message of that type, never read stdin again (#267)
  on_delay      {message type: seconds} to wait before that type's `on` events (#267)
  turn_delay    seconds before a turn's events, or a list with one number per prompt; we go on reading meanwhile (#267)
  transcript    a recorded bridge's lines: its first line replaces "ready"; each message read then emits the next
                lines up to and including a done, ack, error or fatal
"""

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

conf = json.loads(Path(sys.argv[1]).read_text())
out_lock = threading.Lock()


def emit(event):
    with out_lock:
        print(json.dumps(event), flush=True)


def turn_events(wait):
    time.sleep(wait)
    for event in conf.get("turn", [{"type": "done"}]):
        emit(event)


def ack(msg):
    time.sleep(conf.get("ack_delay", {}).get(str(msg.get("id")), 0))
    emit({"type": "ack", "of": msg["type"], "id": msg.get("id"), "ok": True, **conf.get("ack_fields", {}).get(msg["type"], {})})


if conf.get("grandchild"):
    child = subprocess.Popen(["sleep", "300"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)   # same group as us
    Path(conf["grandchild"]).write_text(str(child.pid))
if conf.get("detached"):
    child = subprocess.Popen(["sleep", "300"], stdin=subprocess.DEVNULL, start_new_session=True)
    Path(conf["detached"]).write_text(str(child.pid))
script = [json.loads(line) for line in Path(conf["transcript"]).read_text().splitlines()] if conf.get("transcript") else []
if conf.get("starts"):
    with open(conf["starts"], "a") as f:
        print(os.getpid(), file=f)
if conf.get("ready_gate"):
    while not Path(conf["ready_gate"]).exists():
        time.sleep(0.01)
time.sleep(conf.get("ready_delay", 0))
ready = {"type": "ready", **({"grants": conf["grants"]} if "grants" in conf else {}), **conf.get("ready", {})}
emit(script.pop(0) if script else conf.get("startup", ready))
for event in conf.get("idle", []):
    emit(event)
if conf.get("read_stdin", True) is False:
    while True:
        time.sleep(60)
for line in sys.stdin:
    if conf.get("log"):
        with open(conf["log"], "a") as f:
            f.write(line)
    if not line.strip():
        continue
    msg = json.loads(line)
    if msg.get("type") == "close":
        break
    time.sleep(conf.get("on_delay", {}).get(msg.get("type"), 0))
    for event in conf.get("on", {}).get(msg.get("type"), []):
        emit(event)
    if script:
        while script:
            event = script.pop(0)
            emit(event)
            if event.get("type") in ("done", "ack", "error", "fatal"):
                break
    elif msg.get("type") == "prompt":
        wait = conf.get("turn_delay", 0)
        wait = wait.pop(0) if isinstance(wait, list) else wait
        if wait:
            threading.Thread(target=turn_events, args=(wait,), daemon=True).start()
        else:
            turn_events(0)
    elif msg.get("type") in conf.get("reply", {}):
        emit(conf["reply"][msg["type"]])
    elif conf.get("ack") and ("id" in msg or msg.get("type") == "stop"):
        threading.Thread(target=ack, args=(msg,), daemon=True).start()
    if msg.get("type") == conf.get("deaf_after"):
        while True:
            time.sleep(60)
