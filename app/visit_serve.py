"""The door for visits (#291): the only part of a visit that listens on the tailnet. It checks who is calling and passes one
question, or one command (#298), from a fixed list to the desktop's Nixi through a unix socket. It reads nothing about this machine
and runs nothing itself."""
import argparse
import hmac
import ipaddress
import json
import os
import pwd
import re
import socket
import struct
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import visit_wire as wire

REFUSED = b"Refused\n"
DEADLINE, DESK_WAIT, EVERY, STATUS_EVERY = 2.0, 1.0, 2.0, 1.0


def ask_desk(path, uid, name, q, look):
    return tell_desk(path, uid, {"from": name, "q": q, "look": look}, lambda reply: wire.clean_reply(q, reply))


def tell_desk(path, uid, line, clean):
    """One line to the desktop's Nixi. No socket, or nobody at it: away. There, but no answer to trust in time: slow (it might have said no)."""
    end = time.monotonic() + DESK_WAIT
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(DESK_WAIT)
        try:
            s.connect(str(path))
        except (FileNotFoundError, ConnectionRefusedError):
            return {"state": "away"}
        except OSError:                                   # its queue is full, or no permission: nobody knows what it would say
            return {"state": "slow"}
        if struct.unpack("3i", s.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[1] != uid:
            return {"state": "slow"}
        try:
            s.sendall(json.dumps(line).encode() + b"\n")
            got = b""
            while not got.endswith(b"\n"):
                s.settimeout(max(0.001, end - time.monotonic()))
                more = s.recv(wire.MAX_REPLY)
                got += more
                if not more or len(got) > wire.MAX_REPLY:
                    return {"state": "slow"}
            return clean(json.loads(got))
        except (OSError, ValueError, RecursionError):
            return {"state": "slow"}


class Door(ThreadingHTTPServer):
    def __init__(self, address, callers, desk, uid, commands=None):
        """callers: {address: (name, key)}; commands: {name: (another key, {command: "ask" or "allow"})}"""
        self.callers, self.desk, self.uid, self.commands = callers, desk, uid, commands or {}
        self.slots, self.lock, self.last = threading.BoundedSemaphore(4), threading.Lock(), {}
        super().__init__(address, Handler)

    def verify_request(self, request, client_address):
        return client_address[0] in self.callers          # a stranger is dropped before it can hold a slot or a thread

    def handle_error(self, request, client_address):
        pass                                              # (the default prints the caller and a traceback to the journal)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        def cut():
            try:
                request.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        timer = threading.Timer(DEADLINE, cut)            # the whole request: a socket timeout only bounds silence
        timer.daemon = True
        timer.start()
        try:
            super().process_request_thread(request, client_address)
        finally:
            timer.cancel()
            self.slots.release()

    def too_soon(self, name, every=EVERY):
        now = time.monotonic()
        with self.lock:
            if now - self.last.get(name, -every) < every:
                return True
            self.last[name] = now
            return False


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version = "nixi-visit", ""

    def log_message(self, *args):
        pass

    def reply(self, code, body=REFUSED, content_type="text/plain"):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path not in ("/v1/visit", "/v1/command", "/v1/command/status", "/v1/why", "/v1/why/status"):
            return self.reply(404)
        length = self.headers.get("Content-Length", "")
        if not re.fullmatch(r"[0-9]{1,4}", length) or not 0 < int(length) <= wire.MAX_ASK or self.headers.get("Transfer-Encoding"):
            return self.reply(400)
        name, key = self.server.callers[self.client_address[0]]
        listed = None
        why = self.path.startswith("/v1/why")
        if self.path != "/v1/visit" and not why:
            if name not in self.server.commands:
                return self.reply(403)
            key, listed = self.server.commands[name]
        if not hmac.compare_digest(self.headers.get("Authorization", "").encode("utf-8"), b"Bearer " + key):
            return self.reply(403)
        if why or listed is not None:
            return self.order(name, listed, int(length))
        if self.server.too_soon(name):
            return self.reply(429)
        try:
            q, look = wire.clean_ask(json.loads(self.rfile.read(int(length))))
        except (ValueError, RecursionError):
            return self.reply(400)
        answer = ask_desk(self.server.desk, self.server.uid, name, q, look)
        self.reply(200, json.dumps(answer, separators=(",", ":")).encode(), "application/json")

    def order(self, name, listed, length):
        """A command, or how it stands (#298). Stopping one is never too soon."""
        why = self.path.startswith("/v1/why")
        asks = not self.path.endswith("/status")
        try:
            body = json.loads(self.rfile.read(length))
            if why and asks:
                q, cid, lang, look = wire.clean_why(body)
                line = {"from": name, "why": q, "id": cid, "lang": lang, "look": look}
            elif asks:
                cmd, cid, look = wire.clean_command(body)
                line = {"from": name, "cmd": cmd, "id": cid, "look": look, "policy": listed.get(cmd)}
            else:
                cid, cancel = wire.clean_status(body)
                line = {"from": name, "id": cid, "cancel": cancel}
                if why:
                    line["why_status"] = True
        except (ValueError, RecursionError):
            return self.reply(400)
        if not why and asks and not line["policy"]:
            return self.reply(403)
        if (asks or not cancel) and self.server.too_soon((name, self.path), (60 if why else EVERY) if asks else STATUS_EVERY):
            return self.reply(429)

        def clean(value):
            if why and value != {"state": "foreign"}:
                return wire.clean_why_reply(value)
            return wire.clean_command_reply(value)
        answer = tell_desk(self.server.desk, self.server.uid, line, clean)
        if answer["state"] == "foreign":                  # the id of another machine's command
            return self.reply(403)
        self.reply(200, json.dumps(answer, separators=(",", ":")).encode(), "application/json")

    def __getattr__(self, name):
        if name.startswith("do_"):
            return lambda: self.reply(404)
        raise AttributeError(name)


def read_callers(pairs, keys):
    """["name=address", …] and the folder with a key file per name → {address: (name, key)}; ValueError when they can't be told apart."""
    out = {}
    for pair in pairs:
        name, _, address = pair.partition("=")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,31}", name):
            raise ValueError("a caller's name must be a-z, 0-9 and -")
        address, key = str(ipaddress.IPv4Address(address)), Path(keys, name).read_bytes().strip()
        if len(key) < 16:
            raise ValueError(f"the key of {name} is empty or too short")
        if address in out or name in [n for n, _k in out.values()] or key in [k for _n, k in out.values()]:
            raise ValueError(f"{name} has the name, address or key of another caller")
        out[address] = (name, key)
    return out


def read_commands(pairs, callers, keys):
    """["name=lock:allow,suspend:ask", …] and the same folder, a caller's second key in <name>.command → {name: (key, {command: policy})}."""
    out, used = {}, [k for _n, k in callers.values()]
    for pair in pairs:
        name, _, listed = pair.partition("=")
        if name not in [n for n, _k in callers.values()] or name in out:
            raise ValueError("commands are for one caller each")
        allowed = dict(item.partition(":")[::2] for item in listed.split(","))
        if not all(policy in wire.COMMANDS.get(cmd, ()) for cmd, policy in allowed.items()):
            raise ValueError(f"{name} has a command that can't be allowed like that")
        key = Path(keys, name + ".command").read_bytes().strip()
        if len(key) < 16 or key in used:
            raise ValueError(f"the command key of {name} is too short, or another key too")
        used.append(key)
        out[name] = (key, allowed)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--address", required=True, type=ipaddress.IPv4Address)
    parser.add_argument("--port", required=True, type=int)
    parser.add_argument("--caller", required=True, action="append", metavar="NAME=ADDRESS")
    parser.add_argument("--commands", default=[], action="append", metavar="NAME=COMMAND:ask|allow,…")
    parser.add_argument("--user", required=True, help="the desktop user whose Nixi answers")
    parser.add_argument("--desk", default="/run/nixi-visit", help="the folder of its socket")
    args = parser.parse_args(argv)
    try:
        callers = read_callers(args.caller, os.environ["CREDENTIALS_DIRECTORY"])
        commands = read_commands(args.commands, callers, os.environ["CREDENTIALS_DIRECTORY"])
        uid = pwd.getpwnam(args.user).pw_uid
    except (KeyError, OSError, ValueError) as e:
        parser.error(str(e))
    threading.stack_size(256 * 1024)
    with Door((str(args.address), args.port), callers, Path(args.desk, "nixi.sock"), uid, commands) as door:
        print(f"nixi-visit listening on {args.address}:{args.port}", file=sys.stderr, flush=True)
        door.serve_forever()


if __name__ == "__main__":
    main()
