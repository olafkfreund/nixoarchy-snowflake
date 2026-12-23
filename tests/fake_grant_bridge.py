"""A fake nixi bridge with real pipes for #253 (not collected: no test_ prefix).

Run as NIXI_BRIDGE='["python3", "<this file>", "<config.json>"]'. Config keys, all optional:
  grants        value of ready.grants: true, "yes", ...; the key absent means ready has no grants field
  ready_delay   seconds to wait before "ready"
  idle          events emitted right after "ready", before any stdin is read
  turn          events emitted for each "prompt" (default [{"type": "done"}])
  ack           true: answer every message that has an "id" (and "stop") with {type:"ack", of, id, ok:true}
  ack_delay     {id: seconds} delay before that id's ack, each on its own thread (so acks can arrive out of order)
  log           file each stdin line is appended to
  grandchild    file the pid of a child left running in our process group is written to
  read_stdin    false: never read stdin (the pipe fills up); default true
"""

import json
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


def ack(msg):
    time.sleep(conf.get("ack_delay", {}).get(str(msg.get("id")), 0))
    emit({"type": "ack", "of": msg["type"], "id": msg.get("id"), "ok": True})


if conf.get("grandchild"):
    child = subprocess.Popen(["sleep", "300"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)   # same group as us
    Path(conf["grandchild"]).write_text(str(child.pid))
time.sleep(conf.get("ready_delay", 0))
emit({"type": "ready", **({"grants": conf["grants"]} if "grants" in conf else {})})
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
    if msg.get("type") == "prompt":
        for event in conf.get("turn", [{"type": "done"}]):
            emit(event)
    elif conf.get("ack") and ("id" in msg or msg.get("type") == "stop"):
        threading.Thread(target=ack, args=(msg,), daemon=True).start()
