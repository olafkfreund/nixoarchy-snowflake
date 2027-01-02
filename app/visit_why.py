"""A fixed question about this machine. The readings, the click and the answer live only here."""
import json
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path

import plugins
import visit_wire as wire
from visit_commands import CLICK_IN, QUIET


def _processes(end):
    out = {}
    for path in Path("/proc").glob("[0-9]*/stat"):
        if time.monotonic() >= end:
            break
        try:
            name, _, fields = path.read_bytes().partition(b"(")[2].rpartition(b")")
            name = name.decode("ascii")
            if wire.PROGRAM.fullmatch(name):
                v = fields.split()
                out[(path.parent.name, v[19], name)] = int(v[11]) + int(v[12])
        except (OSError, ValueError, IndexError):
            pass
    return out


def _collect():
    end = time.monotonic() + 1.25
    cpu, first = plugins._cpu(), _processes(end)
    out = {}
    mem = plugins._mem()
    if mem and mem["total"]:
        out["mem_pct"] = round(100 * (1 - mem["available"] / mem["total"]), 1)
    time.sleep(min(.4, max(0, end - time.monotonic())))
    last, after = _processes(end), plugins._cpu()
    if cpu and after and (total := after[1] - cpu[1]) > 0:
        out["cpu_pct"] = min(100, max(0, round(100 * (after[0] - cpu[0]) / total, 1)))
        busy = {}
        for k in last.keys() & first.keys():
            if last[k] > first[k]:
                name = k[2]
                busy[name] = busy.get(name, 0) + last[k] - first[k]
        top = sorted(busy, key=busy.get, reverse=True)[:3]
        out["programs"] = [{"name": name, "pct": min(100, round(100 * busy[name] / total, 1))} for name in top]
    yield out
    for chip in Path("/sys/class/hwmon").glob("hwmon*"):
        try:
            driver = (chip / "name").read_text().strip()
        except OSError:
            continue
        sensor = ("gpu_c" if driver in ("amdgpu", "nouveau", "nvidia", "i915", "xe") else
                  "cpu_c" if driver in ("coretemp", "k10temp", "zenpower", "cpu_thermal") else None)
        for path in chip.glob("*_input"):
            if time.monotonic() >= end:
                return
            try:
                if sensor and path.name.startswith("temp"):
                    temp = int(path.read_text()) / 1000
                    if 0 <= temp <= 200:
                        out[sensor] = max(out.get(sensor, 0), temp)
                elif path.name.startswith("fan") and len(out.get("fans", [])) < 3:
                    rpm = int(path.read_text())
                    if 0 <= rpm <= 100000:
                        out.setdefault("fans", []).append(rpm)
                else:
                    continue
            except (OSError, ValueError):
                continue
            yield out


def facts():
    """A kernel sensor read can block. Keep the last complete snapshot and reap the reader at the deadline."""
    try:
        r = subprocess.run([sys.executable, "-B", __file__], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, timeout=1.5)
        output = r.stdout
    except subprocess.TimeoutExpired as exc:
        output = exc.stdout or b""
    except OSError:
        return {}
    lines = output.split(b"\n")[:-1]
    return wire.clean_facts(json.loads(lines[-1])) if lines else {}


def words(values):
    rows = []
    for k, label, unit in (("cpu_pct", "CPU", "%"), ("mem_pct", "RAM", "%"), ("cpu_c", "CPU", " °C"), ("gpu_c", "GPU", " °C")):
        if k in values:
            rows.append(f"{label} {values[k]}{unit}")
    rows.extend(f"{rpm} RPM" for rpm in values.get("fans", []))
    rows.extend(f"{p['name']} {p['pct']}%" for p in values.get("programs", []))
    return rows


class Why:
    def __init__(self, allowed, held, show, run, clock=time.monotonic, *, commands, available):
        self.allowed, self.held, self.show, self.run, self.clock = allowed, held, show, run, clock
        self.commands, self.cond, self.available = commands, commands.cond, available
        self.items = {}
        commands.expire = self._expire

    def _expire(self):
        """A question past its time makes room, also when its watcher hangs on a sensor. Called with the lock held."""
        e = self.commands.question
        late = e and self._late(e)
        if late:
            self._finish(e, late)

    def order(self, name, q, cid, lang, look):
        with self.cond:
            previous = self.items.get(cid)
            if previous and self.clock() >= previous.get("forget", float("inf")):
                del self.items[cid]
            if cid not in self.items:
                if not self.allowed(name):
                    return {"state": "no"}
                self._expire()
                if self.commands.live or self.commands.question:
                    return {"state": "busy"}
                now = self.clock()
                e = {"id": cid, "from": name, "state": "asking", "key": secrets.token_hex(16), "card": None,
                     "seen": now, "until": now + CLICK_IN, "stop": None}
                self.commands.question = self.items[cid] = e
                threading.Thread(target=self._watch, args=(e, q, lang, look), daemon=True).start()
                return {"state": "asking"}
        return self.status(name, cid)

    def _finish(self, e, state):
        if e["card"]:
            self.show({"gone": e["key"]})
        if e["stop"]:
            e["stop"]()
        e.update(state=state, card=None, stop=None, forget=self.clock() + 60)
        if state != "answer":
            for k in ("readings", "text"):
                e.pop(k, None)
        if self.commands.question is e:
            self.commands.question = None
        self.cond.notify_all()

    def _late(self, e):
        if not self.allowed(e["from"]):
            return "no"
        now = self.clock()
        if e["state"] == "asking" and now >= e["until"]:
            return "expired"
        if e["state"] in ("asking", "running") and now - e["seen"] >= QUIET:
            return "withdrawn"

    def _watch(self, e, q, lang, look):
        try:
            available = self.available()
            with self.cond:
                if e["state"] == "asking" and not available:
                    self._finish(e, "unavailable")
                prepare = e["state"] == "asking"
            if prepare:
                readings = wire.clean_facts(facts())
                at = self.clock()
                hold = self.held()
                with self.cond:
                    if e["state"] == "asking":
                        late = self._late(e) or ("held" if hold else "unavailable" if not readings else None)      # (nothing to ask about)
                        if late:
                            self._finish(e, late)
                        else:
                            e.update(readings=readings, at=at, lang=lang, card={"ask": e["key"], "from": e["from"], "why": q, "look": look, "rows": words(readings)})
                            self.show(e["card"])
            check = self.clock() + 1
            while True:
                with self.cond:
                    if e["state"] not in ("asking", "running", "answer"):
                        break
                    if e["state"] == "answer" and self.clock() >= e["forget"]:
                        break
                    late = self._late(e)
                    if late:
                        self._finish(e, late)
                        break
                    self.cond.wait(.25)
                if self.clock() >= check:
                    hold = self.held()
                    check = self.clock() + 1
                    with self.cond:
                        if hold and e["state"] in ("asking", "running", "answer"):
                            self._finish(e, "held")
        except Exception:
            with self.cond:
                if e["state"] in ("asking", "running", "answer"):
                    self._finish(e, "unavailable")
        with self.cond:
            while self.clock() < e["forget"]:
                self.cond.wait(min(1, e["forget"] - self.clock()))
            if self.items.get(e["id"]) is e:
                del self.items[e["id"]]

    def status(self, name, cid, cancel=False):
        with self.cond:
            e = self.items.get(cid)
            if not e or self.clock() >= e.get("forget", float("inf")):
                return {"state": "unknown"}
            if e["from"] != name:
                return {"state": "foreign"}
            if e["state"] in ("asking", "running", "answer"):
                late = self._late(e) or ("withdrawn" if cancel else None)
                if late:
                    self._finish(e, late)
                else:
                    e["seen"] = self.clock()
            if e["state"] != "answer":
                return {"state": e["state"]}
        hold = self.held()
        with self.cond:
            if e["state"] == "answer":
                late = self._late(e) or ("held" if hold else None)
                if late:
                    self._finish(e, late)
                elif self.clock() < e["forget"] and self.clock() - e["at"] <= 120:
                    return {"state": "answer", "readings": e["readings"], "text": e["text"], "age_s": int(self.clock() - e["at"])}
                else:
                    return {"state": "unknown"}
            return {"state": e["state"]}

    def card(self):
        with self.cond:
            e = self.commands.question
            return e and e["card"]

    def answer(self, key, yes):
        with self.cond:
            e = self.commands.question
            if not e or not e["card"] or e["key"] != key:
                return False
        hold = yes and self.held()
        with self.cond:
            if e["state"] != "asking":
                return False
            late = self._late(e) or ("held" if hold else None)
            if late or not yes:
                self._finish(e, late or "refused")
                return not late
            self.show({"gone": key})
            e.update(state="running", card=None)
            threading.Thread(target=self._write, args=(e,), daemon=True).start()
            return True

    def _write(self, e):
        def started(stop):
            with self.cond:
                if e["state"] != "running":
                    stop()
                else:
                    e["stop"] = stop
        try:
            with self.cond:
                if e["state"] != "running":
                    return
                readings = e["readings"]
            text = wire.clean_text(self.run(e["lang"], readings, started))
            hold = self.held()
        except Exception:
            text, hold = "", False
        with self.cond:
            if e["state"] == "running":
                e["stop"] = None
                e["text"] = text
                self._finish(e, self._late(e) or ("held" if hold else "answer" if text else "unavailable"))

    def dismiss(self):
        with self.cond:
            for e in self.items.values():
                if e["state"] in ("asking", "running", "answer"):
                    self._finish(e, "withdrawn")


if __name__ == "__main__":
    for snapshot in _collect():
        print(json.dumps(snapshot), flush=True)
