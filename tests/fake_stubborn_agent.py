"""A stand-in for Claude that does not listen to Stop (#267). `fake_stubborn_agent.py READY [child] [polite] [leave]`:
it ignores SIGTERM and writes its pids to the file READY once every handler is in place.
child: start a child in the same group that also ignores SIGTERM and holds our output. polite: exit one second after the
first SIGTERM. leave: exit at once, so only the child is left."""
import os
import signal
import sys
import time

ready, opts = sys.argv[1], sys.argv[2:]
told = []
signal.signal(signal.SIGTERM, lambda *_: told.append(1))
pids = [os.getpid()]
if "child" in opts:
    r, w = os.pipe()
    pid = os.fork()
    if not pid:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        os.write(w, b"x")
        time.sleep(300)
        os._exit(0)
    os.read(r, 1)
    pids.append(pid)
sys.stdin.read()
with open(ready + ".tmp", "w") as f:
    f.write(" ".join(map(str, pids)))
os.replace(ready + ".tmp", ready)
if "leave" in opts:
    os._exit(0)
end = time.monotonic() + 300
while time.monotonic() < end:
    if told and "polite" in opts:
        time.sleep(1)
        sys.exit(0)
    time.sleep(0.05)
