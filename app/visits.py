"""Visits between machines (#291): asking another machine's Nixi, and answering one. Nothing here imports the server; it hands in
what this needs. What comes from another machine is checked by visit_wire before anything here uses it."""
import datetime
import fcntl
import http.client
import json
import os
import secrets
import socket
import stat
import sys
import threading
import time
from multiprocessing.pool import ThreadPool
from pathlib import Path

import lang
import peers
import plugins
import visit_wire as wire
from visit_why import words as why_words

ANSWER_IN, ASK_IN, SHOW_EVERY, KEEP = 0.8, 2.0, 60, 5
EVERY, COMMAND_IN = 2.0, 120           # how a command stands is asked this often, and for this long at most
_PARTS = {"built": {}, "load": {"cpu_pct": lambda: plugins._rates()[0], "mem": plugins._mem},
          "ok": {"failed_system": plugins.failed_system, "disks": plugins._disks, "uptime_s": plugins._uptime},
          "version": {"rev": lambda: plugins.rev_built()[0], "built": lambda: plugins.rev_built()[1]}}


def collect(q, wait=ANSWER_IN):
    """The readings for question q. One that is not ready in time, or fails, is null."""
    got = {}

    def read(key, part):
        try:
            got[key] = part()
        except Exception as e:  # noqa: BLE001
            print(f"[nixi] visit reading {key}: {type(e).__name__}", file=sys.stderr)
    ts = [threading.Thread(target=read, args=kv, daemon=True) for kv in _PARTS[q].items()]
    end = time.monotonic() + wait
    for t in ts:
        t.start()
    for t in ts:
        t.join(max(0, end - time.monotonic()))
    try:
        return wire.readings(q, dict(got))
    except (ValueError, TypeError, KeyError):
        return wire.readings(q, {})


class Desk:
    """This machine's side: the socket the door asks on. It listens as long as Nixi runs, also with visits off, to say no."""

    def __init__(self, folder, allowed, look, held, show, commands=None):
        """allowed(name) → may this machine visit; look() → how he looks now; held() → a reason to show nothing, or None (asked only
        after the answer is sent: it can be slow); show(event) → puts it on the page; commands: what another machine may start (#298)."""
        self.why = None
        self.path = Path(folder, "nixi.sock")
        self.allowed, self.look, self.held, self.show, self.commands = allowed, look, held, show, commands
        self.busy, self.slots, self.lock, self.stopping = threading.Lock(), threading.BoundedSemaphore(4), threading.Lock(), threading.Event()
        self.sock = self.made = self.thread = self.waiter = self.guard = None
        self.shown, self.kept, self.notes = {}, [], {}

    # ---- the socket
    def start(self):
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def stop(self):
        self.stopping.set()
        if self.why:
            self.why.dismiss()
        with self.lock:
            s, self.sock = self.sock, None
        if s:
            try:
                s.shutdown(socket.SHUT_RDWR)              # (wakes accept(); close() alone does not)
            except OSError:
                pass
            s.close()
            try:
                st = os.lstat(self.path)
                if (st.st_dev, st.st_ino) == self.made:   # only the one made here
                    os.unlink(self.path)
            except OSError:
                pass
        self._free()
        if self.thread:
            self.thread.join(2)

    def _free(self):
        fd, self.guard = self.guard, None
        if fd is not None:
            os.close(fd)

    def _open(self):
        """Listen, unless another Nixi does already. True when listening. The lock file is held as long as the socket is: two that start
        together must not take each other's away."""
        self._free()
        fd = os.open(self.path.with_name("nixi.lock"), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if self._listen():
                with self.lock:
                    if not self.stopping.is_set():
                        self.guard, fd = fd, None
                return fd is None
            return False
        except BlockingIOError:                           # another Nixi has it
            return False
        finally:
            if fd is not None:
                os.close(fd)

    def _listen(self):
        try:
            st = os.lstat(self.path)
        except OSError:
            st = None
        if st:
            if not stat.S_ISSOCK(st.st_mode) or st.st_uid != os.getuid():
                return False
            with socket.socket(socket.AF_UNIX) as probe:
                probe.settimeout(0.5)
                try:
                    probe.connect(str(self.path))
                    return False                          # someone answers: it is another Nixi's
                except ConnectionRefusedError:
                    pass
                except OSError:
                    return False
            os.unlink(self.path)
        with self.lock:                                   # (stop() either sees the finished socket, or this sees the stop)
            if self.stopping.is_set():
                return False
            s = socket.socket(socket.AF_UNIX)
            try:
                s.bind(str(self.path))
                os.chmod(self.path, 0o660)
                st = os.lstat(self.path)
                s.listen(8)
            except OSError:
                s.close()
                raise
            self.sock, self.made = s, (st.st_dev, st.st_ino)
        return True

    def _run(self):
        said = False
        while not self.stopping.is_set():
            try:
                ready = self.path.parent.is_dir() and self._open()
            except OSError:
                ready = False
            if not ready:
                if self.path.exists() and not said:
                    said = True
                    print("[nixi] visits: another Nixi answers for this machine", file=sys.stderr)
                self.stopping.wait(30)
                continue
            if self.commands:
                self.commands.start()
            s = self.sock
            while not self.stopping.is_set():
                try:
                    c, _ = s.accept()
                except (OSError, AttributeError):
                    break
                if not self.slots.acquire(blocking=False):
                    c.close()
                    continue
                threading.Thread(target=self._one, args=(c,), daemon=True).start()

    def _one(self, c):
        seen = None
        try:
            with c:
                c.settimeout(0.5)
                line = b""
                while not line.endswith(b"\n"):
                    more = c.recv(4096)
                    line += more
                    if not more or len(line) > 4096:
                        return
                b = json.loads(line)
                if not isinstance(b, dict):
                    return
                name = b.pop("from")
                if not isinstance(name, str) or not 0 < len(name) <= 32:
                    return
                if "why" in b or "why_status" in b:
                    if "why" in b:
                        if "q" in b:
                            return
                        b["q"] = b.pop("why")
                        reply = self.why.order(name, *wire.clean_why(b))
                    elif b.pop("why_status") is True:
                        reply = self.why.status(name, *wire.clean_status(b))
                    else:
                        return
                    if reply["state"] not in ("foreign", "no"):
                        reply = {**reply, "look": wire.clean_look(self.look())}
                    c.sendall(json.dumps(reply, ensure_ascii=False).encode() + b"\n")
                    return
                if "id" in b:
                    c.sendall(json.dumps(self.command(name, b)).encode() + b"\n")
                    return
                q, look = wire.clean_ask(b)
                answer = self.answer(name, q)
                c.sendall(json.dumps(answer).encode() + b"\n")
                seen = answer["state"] == "answer" and (name, q, look)
        except (OSError, ValueError, KeyError, AttributeError, RecursionError):
            return
        finally:
            self.slots.release()
        if seen:
            self._show(*seen)

    def answer(self, name, q):
        if not self.allowed(name):
            return {"state": "no"}
        if not self.busy.acquire(blocking=False):
            return {"state": "busy"}
        try:
            return {"state": "answer", "look": wire.clean_look(self.look()), "readings": {} if q == "built" else collect(q)}
        finally:
            self.busy.release()

    def command(self, name, b):
        """A command, or how one stands (#298). The door has looked at its list; whether visits are on is asked again."""
        if not self.commands:
            raise ValueError("no commands here")
        if "cmd" in b:
            policy = b.pop("policy")
            cmd, cid, look = wire.clean_command(b)
            if policy not in wire.COMMANDS[cmd]:
                raise ValueError("policy")
            state = self.commands.order(name, cmd, cid, look, policy)
        else:
            state = self.commands.status(name, *wire.clean_status(b))
        return {"state": state, **({} if state in ("no", "foreign") else {"look": wire.clean_look(self.look())})}

    # ---- what this machine's own page shows
    def did(self, name, cmd, look):
        self._show(name, "cmd_" + cmd, look, every=0)

    def _show(self, name, q, look, every=SHOW_EVERY):
        hold, now = self.held(), time.time()
        with self.lock:
            note = q == "built"
            key = (name, q) if note else name
            if (note or not hold) and now - self.shown.get(key, 0) < every:
                return
            if hold and note:
                self.notes[name] = {"from": name, "q": q, "look": look}
            elif hold:
                self.kept = [*self.kept, {"from": name, "q": q, "at": now}][-KEEP:]
            if hold:
                if not (self.waiter and self.waiter.is_alive()):
                    self.waiter = threading.Thread(target=self._wait, daemon=True)
                    self.waiter.start()
                return
            if note:
                self.notes.pop(name, None)
            self.shown[key] = now
        self.show({"from": name, "q": q, "look": look})

    def _wait(self, every=5):
        """Until the hold ends; then the lines kept meanwhile, once."""
        while not self.stopping.wait(every):
            if not self.held():
                with self.lock:
                    notes, self.notes = self.notes, {}
                    for name in notes:
                        self.shown[name, "built"] = time.time()
                    lines, self.kept, self.waiter = self.kept, [], None
                for ev in notes.values():
                    self.show(ev)
                if lines:
                    self.show({"lines": lines})
                return


def _door(peer, q, look):
    """→ (case, reply or None). The cases: answer, busy, no, away, slow, key, unreadable, and gone when nothing answered at all."""
    case, reply = _post(peer, "visit_key_file", "/v1/visit", {"q": q, "look": wire.clean_look(look)}, lambda b: wire.clean_reply(q, b))
    if q == "built" and case in ("hung", "slow", "unreadable"):
        return "unsure", None
    return {"hung": "key"}.get(case, case), reply         # (hung up without a word: this machine is not on its list)


def _post(peer, key_file, path, body, clean):
    """One request to a machine's door → (its state, the reply) or (what went wrong, None): gone and away before anything was sent; key, busy,
    unreadable, slow and hung after."""
    try:
        key = Path(peer[key_file]).read_text().strip()
    except (OSError, UnicodeError):
        key = ""
    if not key:
        return "key", None
    end = time.monotonic() + ASK_IN - 0.2                 # connecting counts too
    conn = http.client.HTTPConnection(peer["address"], peer["visit_port"], timeout=1.0)
    timer = None
    try:
        try:
            conn.connect()
        except ConnectionRefusedError:
            return "away", None                           # the machine is there, the door is not
        except OSError:
            return "gone", None
        sock, late = conn.sock, threading.Event()

        def cut():
            late.set()
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        timer = threading.Timer(max(0.01, end - time.monotonic()), cut)        # all of it: the socket's timeout only bounds silence
        timer.daemon = True
        timer.start()
        sock.settimeout(ASK_IN)
        try:
            conn.request("POST", path, json.dumps(body), {"Authorization": "Bearer " + key})
            r = conn.getresponse()
            if r.status == 400 and body.get("q") == "built":
                return "old", None
            if r.status == 404 and path == "/v1/why":
                return "old", None
            if r.status != 200:
                return {403: "key", 429: "busy"}.get(r.status, "unreadable"), None
            got = r.read(wire.MAX_REPLY + 1)
            if len(got) > wire.MAX_REPLY:
                raise ValueError("size")
            reply = clean(json.loads(got))
            return reply["state"], reply
        except (ValueError, UnicodeError, RecursionError):
            return "slow" if late.is_set() else "unreadable", None
        except (OSError, http.client.HTTPException):
            return "slow" if late.is_set() else "hung", None
    finally:
        if timer:
            timer.cancel()
        conn.close()


def ask(peer, q, look):
    """→ {"case": …, "look", "readings"}. Only a machine whose Nixi is away, or that has no door, is asked for numbers another way: after "no",
    or when nobody knows what its Nixi would say, that would be going round it."""
    door = bool(peer.get("visit_port"))
    case, reply = _door(peer, q, look) if door else ("gone", None)
    if case == "answer":
        return {"case": case, "look": reply["look"], "readings": reply["readings"]}
    if q != "built" and (case == "away" or not door):
        try:
            status = peers.fresh(peer)
            if status:
                return {"case": "away", "readings": wire.readings(q, status)}
        except (ValueError, TypeError, KeyError):
            return {"case": "unreadable"}
    return {"case": case}


def _awake():
    """Seconds since the start of the computer, sleep included: a laptop's 24 hours are 24 hours."""
    return time.clock_gettime(time.CLOCK_BOOTTIME)


class Watch:
    """Probe without a key or a request. Each new wait replaces the previous entry by identity."""
    def __init__(self, held, call):
        self.held, self.call = held, call
        self.entries, self.lock, self.stopping = {}, threading.Lock(), threading.Event()

    @staticmethod
    def probe(peer, door=False):
        port = peer.get("visit_port") or peer["port"]
        try:
            with socket.create_connection((peer["address"], port), timeout=1):
                return True
        except ConnectionRefusedError:
            return not door
        except OSError:
            return False

    def add(self, peer):
        now, name = _awake(), peer["name"]
        entry = {"peer": peer, "until": now + 86400, "next": float("inf"), "door_until": None}
        with self.lock:
            self.entries[name] = entry
        there = self.probe(peer)
        with self.lock:
            if self.entries.get(name) is entry:
                if there:
                    del self.entries[name]
                else:
                    entry["next"] = now + 30
        return "already" if there else "waiting"

    def cancel(self, name=None):
        with self.lock:
            if name is None:
                self.entries.clear()
            else:
                self.entries.pop(name, None)

    def round(self):
        with self.lock:
            entries = list(self.entries.items())
        for name, entry in entries:
            peer, now = entry["peer"], _awake()
            with self.lock:
                if self.entries.get(name) is not entry:
                    continue
                if now >= entry["until"]:
                    del self.entries[name]
                    continue
            if now < entry["next"]:
                continue
            if entry["door_until"] is None:
                entry["next"] = now + 30
                if not self.probe(peer):
                    continue
                entry["door_until"] = now + 120
            entry["next"] = now + 10
            if peer.get("visit_port") and now < entry["door_until"] and not self.probe(peer, door=True):
                continue
            entry["door_until"] = 0       # once the door is ready, only the hold and last presence check remain
            if self.held():
                continue
            if not self.probe(peer):
                entry.update(door_until=None, next=now + 30)
                continue
            with self.lock:
                if self.entries.get(name) is entry and not self.stopping.is_set():
                    del self.entries[name]
                    if _awake() < entry["until"] and self.call(peer) is False:
                        self.entries[name] = entry        # another request started during the last probe

    def run(self):
        while not self.stopping.wait(1):
            try:
                self.round()
            except Exception as e:  # noqa: BLE001
                print(f"[nixi] waiting for a machine: {type(e).__name__}", file=sys.stderr)      # (the other waits go on)

    def stop(self):
        self.stopping.set()
        self.cancel()


SHOWN = 30       # seconds the page gets to tell an answer


class Asker:
    """The asking side: one visit at a time, named by the page's own id. An ended visit's answer is dropped."""

    def __init__(self, look, publish, state_file, tell=dict):
        """tell(result) → the event for the page; it may take its time, so it is asked outside the lock."""
        self.pool = None
        self.look, self.publish, self.state, self.tell = look, publish, Path(state_file), tell
        self.lock, self.notes, self.current, self.ended = threading.Lock(), threading.Lock(), None, []

    def _last(self, name, now=None):
        """When a machine last answered; with `now`, note it. One at a time: a replaced visit's thread still finishes."""
        with self.notes:
            return self._note(name, now)

    def _note(self, name, now):
        try:
            seen = json.loads(self.state.read_text())
            seen = {k: v for k, v in seen.items() if isinstance(v, (int, float))}
        except (OSError, ValueError, AttributeError):
            seen = {}
        if now is None:
            return seen.get(name)
        seen[name] = round(now)
        tmp = self.state.with_name(self.state.name + ".new")
        try:
            self.state.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(json.dumps(seen))
            tmp.replace(self.state)
        except OSError:
            pass

    def start(self, vid, peer, q, *, idle=False, opened=None):
        """Ask in the background; the answer goes to the page. False: that visit was ended before it began."""
        return self._begin(vid, self._run, vid, peer, q, idle=idle, opened=opened)

    def command(self, vid, peer, cmd):
        """Ask for one of the four commands (#298). Never sent twice; what became of it is asked about until it is known."""
        return self._begin(vid, self._poll, peer, cmd)

    def why(self, vid, peer, q):
        return self._begin(vid, self._poll, peer, q, lang.active, question=True)

    def free(self, vid, peers, local):
        first = {"kind": "free", "id": vid, "seq": 0, "title": lang.t("visit.free"), "label": lang.t("visit.least"),
                 "source": lang.t("visit.card_at", time=datetime.datetime.now().strftime("%H:%M")),
                 "hosts": [{"name": name, "case": "pending", "reason": lang.t("visit.pending")} for name in [local, *(p["name"] for p in peers)]]}
        self._begin(vid, self._compare, first, peers)
        return first

    def _compare(self, me, first, peers):
        frame, ranks = dict(first), {}
        look = wire.clean_look(self.look())

        def read(i, peer):
            if me["stop"].is_set():
                return
            try:
                got = ask(peer, "load", look) if peer else {"case": "answer", "readings": collect("load"), "look": look}
            except Exception:
                got = {"case": "unreadable"}
            name, case, r = first["hosts"][i]["name"], got["case"], got.get("readings")
            host = {"name": name, "case": case}
            if "look" in got:
                host["look"] = {k: v for k, v in got["look"].items() if k != "voice"}
            if r:
                host["meters"] = load_meters(r)
            if case != "answer" or not r or r["cpu_pct"] is None:
                host["reason"] = lang.t("visit." + (case if case != "answer" else "none"), machine=shown(name))
            with self.lock:
                if self.current is not me:
                    return
                hosts = list(frame["hosts"])
                hosts[i] = host
                frame.update(seq=frame["seq"] + 1, hosts=hosts)
                if r and r["cpu_pct"] is not None:
                    ranks[i] = (r["cpu_pct"], -(r["mem"]["available"] if r["mem"] else -1), i)
                if frame["seq"] == len(hosts):
                    if ranks:
                        cpu, _, best = min(ranks.values())
                        frame["best"] = best
                        frame["say"] = lang.t("visit.winner", machine=shown(hosts[best]["name"]), cpu=round(cpu))
                    else:
                        frame["say"] = lang.t("visit.incomparable")
                    me["until"] = time.monotonic() + SHOWN
                self.publish(dict(frame))

        with self.lock:
            if self.current is not me:
                return
            if self.pool is None:
                self.pool = ThreadPool(4)
            for i, peer in enumerate([None, *peers]):
                self.pool.apply_async(read, (i, peer))

    def close(self):
        with self.lock:
            self._over()
            pool, self.pool = self.pool, None
        if pool:
            pool.close()
            pool.join()

    def _begin(self, vid, run, *args, idle=False, opened=None, question=False):
        with self.lock:
            if vid in self.ended or (idle and self.busy()):
                return False
            self._over()
            self.current = {"id": vid, "stop": threading.Event(), "question": question}
            if opened:
                opened()
            if run in (self._poll, self._compare):
                args = (self.current, *args)
        threading.Thread(target=run, args=args, daemon=True).start()
        return True

    def busy(self):
        """Something runs, or its answer came so recently that the page may still be telling it. The page may be gone: it ends by itself."""
        me = self.current
        return me is not None and time.monotonic() < me.get("until", float("inf"))

    def _over(self):
        """Whatever runs is over (under the lock); a command that still waits is called off by its own thread."""
        if self.current and "stop" in self.current:
            self.current["stop"].set()
            if "cancel" in self.current:                  # (its own thread may be waiting for an answer: not after that)
                threading.Thread(target=self.current["cancel"], daemon=True).start()
        self.current = None

    def _poll(self, me, peer, q, language=None):
        cid = secrets.token_hex(16)
        if language is None:
            path, key, clean = "/v1/command", "command_key_file", wire.clean_command_reply
            body, render, limit = {"cmd": q}, commanded, COMMAND_IN
        else:
            path, key, clean = "/v1/why", "visit_key_file", wire.clean_why_reply
            body, render, limit = {"q": q, "lang": language}, explained, 110

        def post(suffix, data):
            return _post(peer, key, path + suffix, {"id": cid, **data}, clean)

        def cancel():
            post("/status", {"cancel": True})
        said, lost, end, notes = None, 0, time.monotonic() + limit, {}

        def tell(state, more=False):
            event = render({"id": me["id"], "machine": peer["name"], **body, "state": state, "said": said, "guest": "look" in me, "more": more,
                            "reply": reply, **({"look": me["look"]} if "look" in me else {}), **notes})
            with self.lock:
                if not more:                              # over: nothing left to call off
                    me.pop("cancel", None)
                    me["until"] = time.monotonic() + SHOWN
                if self.current is me:
                    self.publish(event)
        try:
            look = wire.clean_look(self.look())
            with self.lock:
                if me["stop"].is_set():                   # stopped before anything was sent
                    return
                me["cancel"] = cancel
            case, reply = post("", {**body, "look": look})
        except Exception as e:  # noqa: BLE001
            print(f"[nixi] {path}: {type(e).__name__}", file=sys.stderr)
            case, reply = "slow", None
        if case == "gone":
            notes["last"] = self._last(peer["name"])
        else:
            self._last(peer["name"], time.time())
        state = case if reply or case in ("gone", "away", "key", "busy", "old") else None      # None: nobody knows; it may have arrived
        if state == "slow":
            state = None
        while True:
            if reply and "look" in reply:
                with self.lock:
                    me["look"] = reply["look"]            # (guest() reads it for the voice)
            if state in ("asking", "running"):
                lost = 0
                if state != said:
                    tell(state, more=True)
                    said = state
            elif state:
                return tell(state)
            else:
                lost += 1
            # a restart takes a while, and nobody answers during it; otherwise three silent rounds are enough
            if time.monotonic() > end or lost >= (15 if (said, q) == ("running", "restart-nixi") else 3):
                return tell("unknown")
            if me["stop"].wait(EVERY if state else 1.1):
                cancel()                                  # (again: the first one can have been faster than the command itself)
                return
            case, reply = post("/status", {"cancel": False})
            state = reply["state"] if reply else state if case == "busy" else None      # (busy without a reply: asked too soon)
            if state in ("away", "slow"):
                state = None

    def _run(self, vid, peer, q):
        try:
            got = ask(peer, q, self.look())
        except Exception as e:  # noqa: BLE001
            print(f"[nixi] visit: {type(e).__name__}", file=sys.stderr)
            got = {"case": "unsure" if q == "built" else "unreadable"}
        if got["case"] == "gone":
            got["last"] = self._last(peer["name"])
        elif got["case"] in ("answer", "busy", "no", "away", "slow"):
            self._last(peer["name"], time.time())
        event = self.tell({"id": vid, "machine": peer["name"], "q": q, **got})
        with self.lock:
            if not self.current or self.current["id"] != vid:
                return
            self.current.update(got, until=time.monotonic() + SHOWN)
            self.publish(event)      # (inside the lock: nothing after an end)

    def guest(self, vid):
        """The look the other machine gave for this visit; None when it isn't the one running (or has no Nixi to show)."""
        with self.lock:
            return self.current.get("look") if self.current and self.current["id"] == vid else None

    def end(self, vid=None, *, question=False):
        """End this visit, or whichever runs. An id nobody has seen yet is remembered: the page can end one before it starts."""
        with self.lock:
            if vid is not None:
                self.ended = [*self.ended, vid][-20:]
            if self.current and vid in (None, self.current["id"]) and (not question or self.current["question"]):
                self._over()
                return True
            return False


# ---- what is said about it: every sentence is a template of this machine, in its own language
def shown(machine):
    return machine[:1].upper() + machine[1:]


def _date(day):
    return lang.t("visit.date", day=day.day, month=lang.t("visit.months").split()[day.month - 1])


def _ok(r):
    if all(v is None for v in r.values()):
        return [lang.t("visit.none")]
    failed, disk, up = r["failed"], r["disk_pct"], r["uptime_s"]
    if failed is None:
        out = [lang.t("visit.ok_unknown")]
    else:
        n, names = failed["count"], ", ".join(failed["names"])
        out = [lang.t("visit.ok_fine" if not n else "visit.ok_count" if n > len(failed["names"]) else "visit.ok_one" if n == 1 else "visit.ok_some", count=n, names=names)]
        if n > len(failed["names"]) > 0:
            out[0] += " " + names + "."
    if disk is None:
        out.append(lang.t("visit.disk_unknown"))
    elif disk > 90:
        out.append(lang.t("visit.disk", disk=disk))
    if up is None:
        out.append(lang.t("visit.up_unknown"))
    else:
        unit, n = ("day", up // 86400) if up >= 86400 else ("hour", up // 3600)
        out.append(lang.t("visit.up_new" if not n else f"visit.up_{unit}" if n == 1 else f"visit.up_{unit}s", n=n))
    return out


def answer_lines(q, r, rev=None):
    """The answer as sentences. rev: this machine's own version. What could not be read is said, never as zero."""
    if q == "built":
        return [lang.t("visit.note_ack")]
    if q == "ok":
        return _ok(r)
    if q == "load":
        cpu, mem = r["cpu_pct"], r["mem"]
        slots = {"cpu": cpu is not None and round(cpu), **({"free": round(mem["available"] / 2 ** 30), "total": round(mem["total"] / 2 ** 30)} if mem else {})}
        return [lang.t("visit.none" if cpu is None and not mem else "visit.load_no_cpu" if cpu is None else "visit.load" if mem else "visit.load_no_mem", **slots)]
    # (a version built from uncommitted work is not the same as another one of that name)
    same = r["rev"] == rev if r["rev"] and rev and "-dirty" not in r["rev"] + rev else None
    how = {True: "same", False: "other", None: ""}[same]
    if r["built"] is None:
        return [lang.t("visit." + (how or "none"))]
    return [lang.t("visit.built" + ("_" + how if how else ""), date=_date(datetime.date.fromisoformat(r["built"])))]


def load_meters(r):
    mem = r["mem"]
    return [{"label": lang.t("visit.card_cpu"), "pct": r["cpu_pct"]},
            {"label": lang.t("visit.card_mem"), "pct": round(100 * (1 - mem["available"] / mem["total"])) if mem else None}]


def card(machine, q, r, now):
    """The same reading as a gauge card, with its time."""
    meters, badges = [], []
    if q == "load":
        meters = load_meters(r)
    elif q == "ok":
        failed = r["failed"]
        meters = [{"label": lang.t("visit.card_disk"), "pct": r["disk_pct"]}]
        badges = [{"k": lang.t("visit.card_failed"), "v": str(failed["count"]) if failed else "—", **({"tone": "bad" if failed["count"] else "ok"} if failed else {})}]
    else:
        badges = [{"k": lang.t("visit.card_built"), "v": r["built"] or "—"}, {"k": lang.t("visit.card_rev"), "v": (r["rev"] or "—")[:8]}]
    return {"v": 1, "kind": "gauges", "title": shown(machine), "source": lang.t("visit.card_at", time=now.strftime("%H:%M")),
            "hosts": [{"name": machine, "state": "up", "meters": meters, "badges": badges, "lists": []}]}


def told(ev, rev=None, now=None):
    """The page's event for a visit's result: its lines, who says each (the guest, or your own Nixi), and the card."""
    now = now or datetime.datetime.now()
    name, case, r = shown(ev["machine"]), ev["case"], ev.get("readings")
    lines = []
    if case == "gone" and ev.get("last"):
        last = datetime.datetime.fromtimestamp(ev["last"])
        lines = [lang.t("visit.gone_at", machine=name, time=last.strftime("%H:%M")) if last.date() == now.date() else lang.t("visit.gone_on", machine=name, date=_date(last))]
    elif case != "answer":
        lines = [lang.t("visit." + case, machine=name)]
    lines = [{"who": "me", "text": x} for x in lines] + [{"who": "guest" if case == "answer" else "me", "text": x} for x in (answer_lines(ev["q"], r, rev) if r is not None else [])]
    out = {"id": ev["id"], "machine": ev["machine"], "name": name, "q": ev["q"], "case": case, "lines": lines}
    if case == "answer":
        out["look"] = {k: v for k, v in ev["look"].items() if k != "voice"}
    if r:
        out["card"] = card(ev["machine"], ev["q"], r, now)
    return out


_MINE = ("withdrawn", "unknown", "gone", "away", "no", "key", "busy")       # said by this machine's own Nixi; the rest by the visitor


def commanded(ev, now=None):
    """The page's event for how a command stands (#298): what will be done, then how it went. `more`: another one follows."""
    now, name, cmd, state = now or datetime.datetime.now(), shown(ev["machine"]), ev["cmd"], ev["state"]
    if state in ("gone", "away", "no"):
        return told({"id": ev["id"], "machine": ev["machine"], "q": cmd, "case": state, "last": ev.get("last")}, now=now)
    keys = []
    if state == "running" or state in ("done", "failed") and ev.get("said") != "running" and cmd != "suspend":
        keys.append("will_" + cmd)
    if state != "running":
        keys.append({"done": "done_" + cmd, "failed": "failed_" + cmd, "key": "not_allowed", "busy": "busy_command"}.get(state, state))
    guest = ev["guest"] and state not in _MINE
    out = {"id": ev["id"], "machine": ev["machine"], "name": name, "q": cmd, "case": "answer" if guest else state, "more": ev["more"],
           "lines": [{"who": "guest" if guest else "me", "text": lang.t("visit." + k, machine=name)} for k in keys]}
    if guest:
        out["look"] = {k: v for k, v in ev["look"].items() if k != "voice"}
    return out


def explained(ev):
    state, name = ev["state"], shown(ev["machine"])
    out = {"id": ev["id"], "machine": ev["machine"], "name": name, "q": "why_" + ev["q"], "case": state, "more": ev["more"]}
    if state not in wire.WHY_STATES:
        return told({**out, "last": ev.get("last")})
    guest = state in ("asking", "running", "answer") and ev["guest"]
    out["lines"] = [{"who": "guest" if guest else "me", "text": lang.t("visit.why_" + state, machine=name)}]
    if guest:
        out["look"] = {k: v for k, v in ev["look"].items() if k != "voice"}
    if state == "answer":
        reply = ev["reply"]
        at = datetime.datetime.now() - datetime.timedelta(seconds=reply["age_s"])
        out["card"] = {"kind": "why", "title": lang.t("visit.why_title", machine=name), "text": reply["text"],
                       "rows": why_words(reply["readings"]), "source": lang.t("visit.card_at", time=at.strftime("%H:%M"))}
    return out


def visited(ev):
    """The page's event for a visit here: one line about who asked what. The ones kept during a hold share a line, the latest by name."""
    kept = ev.get("lines")
    last = kept[-1] if kept else ev
    line = lang.t("visit.asked_" + last["q"], machine=shown(last["from"]))
    if not kept:
        return {"name": shown(ev["from"]), "line": line, "look": {k: v for k, v in ev["look"].items() if k != "voice"}}
    more = f" +{len(kept) - 1}" if len(kept) > 1 else ""
    return {"line": f"{datetime.datetime.fromtimestamp(last['at']).strftime('%H:%M')} {line}{more}"}
