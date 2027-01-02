"""What another machine may start here (#298): one command from a fixed list at a time, each id once, and with a click where the door's
list says so. Nothing here imports the server or runs a program by itself; the server hands in how each command is done."""
import json
import os
import re
import secrets
import sys
import threading
import time
from pathlib import Path

CLICK_IN, QUIET, ANSWER_IN, KEEP = 60, 6, 0.6, 200
GOING = 4                     # suspend and restart wait this long at most for the other side to hear of it
OPEN = ("asking", "authorised")


class Commands:
    def __init__(self, folder, allowed, held, show, do, clock=time.monotonic):
        """allowed(name) → may this machine ask now; held() → a reason why nobody can click, or None (may be slow); show(event) → the page;
        do: {command: function → True when it is seen to be done}."""
        self.log, self.ids = Path(folder, "visit_commands.json"), Path(folder, "visit_command_ids")
        self.allowed, self.held, self.show, self.do, self.clock = allowed, held, show, do, clock
        self.cond = threading.Condition()
        self.question, self.expire = None, lambda: None     # the other kind of card, and what ends it when its time is over (visit_why)
        self.items, self.used, self.live, self.broken = [], set(), {}, False      # live: what is known of the open one only: deadline, seen, told
        self._recover()

    def start(self):
        """Called when this Nixi has the socket, and so is the only one that uses the record: read again (another one may have added to it),
        and what became of the last run's commands is written down."""
        with self.cond:
            if self.live:
                return
            self.items, self.used, self.broken = [], set(), False
            self._recover()
            if self.items and not self.broken:
                self._save()

    # ---- the record
    def _recover(self):
        try:
            if self.log.exists():
                self.items = json.loads(self.log.read_text())
                if not isinstance(self.items, list) or not all(isinstance(e, dict) and {"id", "from", "cmd", "state", "at"} <= set(e) for e in self.items):
                    raise ValueError("not a record")
            if self.ids.exists():
                lines = self.ids.read_text().split("\n")
                if lines.pop() or not all(re.fullmatch(r"[0-9a-f]{32}", x) for x in lines):
                    raise ValueError("not a list of ids")
                self.used = set(lines)
            if not {e["id"] for e in self.items} <= self.used:      # ids are missing: which others ran already, nobody can say
                raise ValueError("ids are missing")
            for e in self.items:
                if e["state"] == "asking":                # its card is gone with the Nixi that showed it
                    e["state"] = "withdrawn"
                elif e["state"] == "authorised":          # a restart was this very command; what became of any other nobody knows
                    e["state"] = "done" if e["cmd"] == "restart-nixi" and 0 <= time.time() - e["at"] < 120 else "unknown"
        except (OSError, ValueError, TypeError) as e:
            self.items = []
            self._break(e)

    def _break(self, e):
        self.broken = True
        print(f"[nixi] the record of other machines' commands can't be used, so none will run: {type(e).__name__}", file=sys.stderr)

    def _save(self):
        """On the disk before anything starts. False: it isn't."""
        try:
            self.log.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.log.with_name(self.log.name + ".new")
            with open(tmp, "w", opener=lambda p, f: os.open(p, f, 0o600)) as f:
                json.dump(self.items, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.log)
            return True
        except OSError as e:
            self._break(e)
            return False

    def _use(self, cid):
        try:
            self.ids.parent.mkdir(parents=True, exist_ok=True)
            with open(self.ids, "a", opener=lambda p, f: os.open(p, f, 0o600)) as f:
                f.write(cid + "\n")
                f.flush()
                os.fsync(f.fileno())
            self.used.add(cid)
            return True
        except OSError as e:
            self._break(e)
            return False

    def _find(self, cid):
        return next((e for e in reversed(self.items) if e["id"] == cid), None)

    def _settle(self, e, state):
        """An end for e (under the lock). The card goes, whoever waits hears."""
        was, e["state"] = e["state"], state
        live = self.live.pop(e["id"], None)
        self._save()
        self.cond.notify_all()
        if was == "asking":
            self.show({"gone": live["key"]})

    def recent(self, n=20):
        with self.cond:
            return [{k: e[k] for k in ("from", "cmd", "state", "at")} for e in self.items[-n:]][::-1]

    # ---- the other machine's side
    def _said(self, e):
        return ("sleeping" if e["cmd"] == "suspend" else "running") if e["state"] == "authorised" else e["state"]

    def order(self, name, cmd, cid, look, policy):
        """A command from the door → how it stands after a moment."""
        with self.cond:
            e = self._find(cid)
            if e:
                return self._said(e) if e["from"] == name else "foreign"
            if self.broken:
                return "failed"
            if cid in self.used:                          # its entry is gone, that it ran is not forgotten
                return "unknown"
            if not self._use(cid):
                return "failed"
            self.expire()
            state = "no" if not self.allowed(name) or cmd not in self.do else "busy" if self.live or self.question else "authorised" if policy == "allow" else "asking"
            e = {"id": cid, "from": name, "cmd": cmd, "state": state, "at": round(time.time())}
            self.items.append(e)
            while len(self.items) > KEEP:                 # the oldest goes, but never the one that is open
                self.items.remove(next(x for x in self.items if x["id"] not in self.live))
            if not self._save():
                e["state"] = "failed"
                return "failed"
            if state in ("no", "busy"):
                return state
            now = self.clock()
            self.live[cid] = {"until": now + CLICK_IN, "seen": now, "told": None, "look": look, "card": None, "key": secrets.token_hex(16)}
            threading.Thread(target=self._run if state == "authorised" else self._ask, args=(e,), daemon=True).start()
            self.cond.wait_for(lambda: e["state"] not in OPEN, ANSWER_IN)
            return self._said(e)

    def status(self, name, cid, cancel=False):
        with self.cond:
            e = self._find(cid)
            if not e:
                return "unknown"
            if e["from"] != name:
                return "foreign"
            live = self.live.get(cid)
            if e["state"] == "asking" and self._late(e):  # too late for a sign of life
                self._settle(e, self._late(e))
            elif live:
                live["seen"] = self.clock()
                if e["state"] == "authorised" and live["told"] is None:
                    live["told"] = self.clock()
                    self.cond.notify_all()
            if cancel and e["state"] == "asking":
                self._settle(e, "withdrawn")
            return self._said(e)

    # ---- here
    def _late(self, e):
        """Why an open card no longer counts, or None (under the lock)."""
        live, now = self.live[e["id"]], self.clock()
        return "failed" if self.broken else "expired" if now >= live["until"] else "withdrawn" if now - live["seen"] > QUIET else None if self.allowed(e["from"]) else "no"

    def _ask(self, e):
        hold = self.held()
        with self.cond:
            if e["state"] != "asking":
                return
            if hold:
                return self._settle(e, "held")
            live = self.live[e["id"]]
            live["card"] = {"ask": live["key"], "from": e["from"], "cmd": e["cmd"], "look": live["look"]}
            self.show(live["card"])
            while e["state"] == "asking":
                late = self._late(e)
                if late:
                    return self._settle(e, late)
                self.cond.wait(0.25)

    def card(self):
        """The open card, for a page that has just loaded, or None."""
        with self.cond:
            return next((x["card"] for i, x in self.live.items() if x["card"] and self._find(i)["state"] == "asking"), None)

    def dismiss(self):
        """Stop, pressed here: what waits for a click is answered with no, also when its card isn't drawn yet."""
        with self.cond:
            for e in [e for e in self.items if e["state"] == "asking"]:
                self._settle(e, "refused")

    def answer(self, key, yes):
        """The card's button; the caller has checked that a yes is a real click. True when it counted."""
        with self.cond:
            cid = next((i for i, live in self.live.items() if live["card"] and live["key"] == key), None)
            if cid is None:
                return False
        hold = yes and self.held()                        # (may be slow: not under the lock)
        with self.cond:
            e = self._find(cid)
            if not e or e["state"] != "asking":
                return False
            end = self._late(e) or ("refused" if not yes else "held" if hold else None)
            if end:
                self._settle(e, end)
                return end == "refused"
            e["state"] = "authorised"
            if not self._save():
                self._settle(e, "failed")
                return False
            self.show({"gone": key})
            self.cond.notify_all()
            threading.Thread(target=self._run, args=(e,), daemon=True).start()
            return True

    def _run(self, e):
        """Only ever started once per entry, by whoever wrote "authorised" to the disk."""
        with self.cond:
            live = self.live[e["id"]]
        if e["cmd"] in ("suspend", "restart-nixi"):       # afterwards nobody can say it any more: let the other side hear first
            with self.cond:
                until = self.clock() + GOING
                self.cond.wait_for(lambda: live["told"] is not None, GOING)
                pause = min(2.0, until - self.clock())
            time.sleep(max(0, pause))
        try:
            ok = self.do[e["cmd"]]()
        except Exception as x:  # noqa: BLE001
            print(f"[nixi] {e['cmd']} for another machine: {type(x).__name__}", file=sys.stderr)
            ok = False
        if ok and e["cmd"] == "restart-nixi":             # the new Nixi writes "done"; still here after this, it did not work
            time.sleep(30)
            ok = False
        with self.cond:
            if e["state"] == "authorised":
                self._settle(e, "failed" if not ok else "sleeping" if e["cmd"] == "suspend" else "done")
        if e["state"] == "done":
            self.show({"did": e["cmd"], "from": e["from"], "look": live["look"]})      # (may be slow: not under the lock)


# ---- the four, each told how to run a program: run(argv) → (exit code, output)
def lock(run, locked, wait=3.0):
    run(["loginctl", "lock-session"])
    end = time.monotonic() + wait
    while not locked():                                   # (None, when Hyprland doesn't answer, is not a yes)
        if time.monotonic() > end:
            return False
        time.sleep(0.1)
    return True


def pause(run):
    code, out = run(["playerctl", "-a", "pause"])
    if code and "No players found" not in out:
        return False
    for _ in range(10):
        code, out = run(["playerctl", "-a", "status"])
        if code and "No players found" not in out:
            return False
        if "Playing" not in out.split():
            return True
        time.sleep(0.1)
    return False


def suspend(run):
    return run(["systemctl", "suspend"])[0] == 0
