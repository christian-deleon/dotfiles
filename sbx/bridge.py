#!/usr/bin/env python3
"""Host bridge for wto's Docker sandboxes (docs/sandbox.md).

The tmux and wto shims inside a sandbox call it over the sandbox proxy. It
runs only the tmux commands the dotfiles hooks use, aimed at the caller's own
pane, and `wto claim` for a worktree of the caller's projects.

Claim notes carry the holder's pid, which a waiter checks with kill -0. A pid
from inside a sandbox means nothing on the host and the reverse, so a claim a
sandbox takes is held under this bridge's pid and freed when the sandbox
process dies, and the sandbox is shown only pids it can check.
"""

import argparse
import hmac
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

STATES = {"starting", "idle", "working", "blocked", "exited"}
CLAIM_SUBS = {"take", "free", "check", "wait", "status", "define"}
PID_RE = re.compile(r"pid=(\d+)")
PANE_RE = re.compile(r"%(\d+)")


def log(msg):
    sys.stderr.write(f"{time.strftime('%F %T')} {msg}\n")
    sys.stderr.flush()


def pid_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def tmux_commands(argv, pane):
    """argv split at ';' into tmux commands, or None unless every one is a
    form the hooks use, aimed at pane."""
    cmds, cur = [], []
    for a in argv + [";"]:
        if a == ";":
            if cur:
                cmds.append(cur)
            cur = []
        else:
            cur.append(a)
    if not cmds:
        return None
    for c in cmds:
        verb, rest = c[0], c[1:]
        flags, target, pos, i = set(), None, [], 0
        while i < len(rest):
            a = rest[i]
            if a.startswith("-") and len(a) > 1 and not pos:
                letters = a[1:]
                if "t" in letters:
                    if not letters.endswith("t") or i + 1 >= len(rest):
                        return None
                    target = rest[i + 1]
                    i += 1
                flags |= set(letters) - {"t"}
            else:
                pos.append(a)
            i += 1
        if target != pane:
            return None
        if verb in ("set-option", "set"):
            if not pos:
                return None
            opt, vals = pos[0], pos[1:]
            if opt == "@ai_state" and flags == {"p"} and len(vals) == 1 and vals[0] in STATES:
                continue
            if opt == "@ai_state_at" and flags == {"p"} and len(vals) == 1 and vals[0].isdigit():
                continue
            if opt == "@ai_waiting" and flags == {"w"} and vals == ["1"]:
                continue
            if opt == "@ai_waiting" and flags == {"w", "u"} and not vals:
                continue
            return None
        if verb in ("display-message", "display") and flags == {"p"} and pos == ["#S"]:
            continue
        return None
    return cmds


class Bridge:
    def __init__(self, state, wto, rev):
        self.state = Path(state)
        self.wto = wto
        self.rev = rev
        self.lock = threading.Lock()
        self.leases_file = self.state / "leases.json"
        try:
            self.leases = json.loads(self.leases_file.read_text())
        except (OSError, ValueError):
            self.leases = []

    def save(self):
        tmp = self.leases_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.leases))
        tmp.replace(self.leases_file)

    def sandbox_of(self, token):
        if not token:
            return None
        for f in self.state.glob("*/token"):
            try:
                if hmac.compare_digest(f.read_text().strip(), token):
                    return f.parent.name
            except OSError:
                pass
        return None

    def roots(self, name):
        try:
            lines = (self.state / name / "projects").read_text().splitlines()
        except OSError:
            return []
        return [os.path.realpath(r) for r in lines if r]

    def pane_ok(self, name, pane):
        m = PANE_RE.fullmatch(pane or "")
        if not m:
            return False
        try:
            return (self.state / "panes" / m.group(1)).read_text().strip() == name
        except OSError:
            return False

    def run_wto(self, argv, cwd, timeout=900):
        try:
            r = subprocess.run([self.wto, "claim", *argv], cwd=cwd, capture_output=True,
                               text=True, timeout=timeout)
        except (OSError, subprocess.TimeoutExpired) as e:
            return 1, "", f"wto: bridge could not run wto claim: {e}\n"
        return r.returncode, r.stdout, r.stderr

    def tmux(self, name, pane, argv):
        cmds = tmux_commands(argv, pane)
        if cmds is None or not self.pane_ok(name, pane):
            return None
        full = [shutil.which("tmux") or "tmux"]
        for i, c in enumerate(cmds):
            full += ([";"] if i else []) + c
        r = subprocess.run(full, capture_output=True, text=True, timeout=10)
        return r.stdout

    def claim(self, name, cwd, alive, argv):
        if not argv or argv[0] not in CLAIM_SUBS:
            return 2, "", "wto: only `wto claim take|free|check|wait|status|define` works in a sandbox\n"
        cwd = os.path.realpath(cwd or "/")
        if not any(cwd == r or cwd.startswith(r + "/") for r in self.roots(name)):
            return 2, "", f"wto: {cwd} is outside this sandbox's projects\n"
        r = subprocess.run(["git", "-C", cwd, "rev-parse", "--show-toplevel"],
                           capture_output=True, text=True)
        wt = r.stdout.strip() if r.returncode == 0 else ""
        sub = argv[0]
        if sub == "take":
            return self.take(name, cwd, wt, argv)
        if sub == "free":
            rc, out, err = self.run_wto(argv, cwd)
            if rc == 0:
                names = [a for a in argv[1:] if not a.startswith("--")]
                every = "--all" in argv
                with self.lock:
                    self.leases = [l for l in self.leases if not (
                        l["sandbox"] == name and l["wt"] == wt and (every or l["res"] in names))]
                    self.save()
            return rc, out, err
        rc, out, err = self.run_wto(argv, cwd)
        if sub == "status" and "--json" in argv and rc == 0:
            out = self.guest_view(name, out, alive)
        return rc, out, err

    def take(self, name, cwd, wt, argv):
        args, names, guest_pid, i = [], [], None, 1
        args.append("take")
        while i < len(argv):
            a = argv[i]
            if a == "--note" and i + 1 < len(argv):
                note = argv[i + 1]
                m = PID_RE.search(note)
                if m:
                    guest_pid = int(m.group(1))
                    note = PID_RE.sub(f"pid={os.getpid()}", note)
                args += ["--note", note]
                i += 2
                continue
            if not a.startswith("--"):
                names.append(a)
            args.append(a)
            i += 1
        rc, out, err = self.run_wto(args, cwd)
        if rc == 2 and self.free_dead_holders(cwd, wt, names):
            rc, out, err = self.run_wto(args, cwd)
        if rc == 0 and guest_pid:
            with self.lock:
                keep = [l for l in self.leases if not (
                    l["sandbox"] == name and l["wt"] == wt and l["res"] in names)]
                self.leases = keep + [{"sandbox": name, "wt": wt, "res": r, "pid": guest_pid}
                                      for r in names]
                self.save()
        return rc, out, err

    def free_dead_holders(self, cwd, wt, names):
        """Free what a dead host process holds, as hold_claim does on the host."""
        rc, out, _ = self.run_wto(["status", "--json"], cwd, timeout=30)
        if rc != 0:
            return False
        try:
            holders = json.loads(out).get("holders", {})
        except ValueError:
            return False
        freed = False
        for r in names:
            h = holders.get(r) or {}
            m = PID_RE.search(h.get("note") or "")
            if not m or h.get("wt") == wt:
                continue
            pid = int(m.group(1))
            if pid != os.getpid() and not pid_alive(pid):
                log(f"freeing {r}: holder pid {pid} is gone")
                self.run_wto(["free", r, "--force"], cwd, timeout=30)
                freed = True
        return freed

    def guest_view(self, name, out, alive):
        """Holder pids the sandbox can check: its own leases' pids, and for any
        other holder a live process of the caller's, so it waits instead of
        freeing a claim it cannot see."""
        try:
            st = json.loads(out)
        except ValueError:
            return out
        with self.lock:
            mine = {(l["wt"], l["res"]): l["pid"] for l in self.leases if l["sandbox"] == name}
        for res, h in (st.get("holders") or {}).items():
            note = h.get("note") or ""
            m = PID_RE.search(note)
            if not m:
                continue
            pid = int(m.group(1))
            shown = mine.get((h.get("wt"), res)) if pid == os.getpid() else None
            h["note"] = PID_RE.sub(f"pid={shown or alive}", note)
        return json.dumps(st)

    def running(self):
        try:
            r = subprocess.run(["sbx", "ls", "--json"], capture_output=True, text=True, timeout=30)
            items = json.loads(r.stdout or "[]")
        except (OSError, ValueError, subprocess.TimeoutExpired):
            return None
        names = set()
        for o in items if isinstance(items, list) else []:
            status = str(o.get("status") or o.get("Status") or "").lower()
            if "running" in status:
                names.add(o.get("name") or o.get("Name"))
        return names

    def watch_leases(self):
        """Free the claims of sandbox processes that have died."""
        while True:
            time.sleep(5)
            with self.lock:
                leases = list(self.leases)
            if not leases:
                continue
            running = self.running()
            if running is None:
                continue
            for name in {l["sandbox"] for l in leases}:
                pids = sorted({str(l["pid"]) for l in leases if l["sandbox"] == name})
                alive = set()
                if name in running:
                    try:
                        r = subprocess.run(
                            ["sbx", "exec", name, "sh", "-c",
                             'for p; do kill -0 "$p" 2>/dev/null && echo "$p"; done; exit 0', "_", *pids],
                            capture_output=True, text=True, timeout=30)
                    except (OSError, subprocess.TimeoutExpired):
                        continue
                    if r.returncode != 0:
                        continue
                    alive = set(r.stdout.split())
                for l in leases:
                    if l["sandbox"] != name or str(l["pid"]) in alive:
                        continue
                    log(f"{name}: pid {l['pid']} is gone; freeing {l['res']} for {l['wt']}")
                    if os.path.isdir(l["wt"]):
                        self.run_wto(["free", l["res"]], l["wt"], timeout=30)
                    with self.lock:
                        self.leases = [x for x in self.leases if x != l]
                        self.save()

    def refresh_registries(self):
        while True:
            time.sleep(1800)
            try:
                subprocess.run([self.wto, "sandbox", "refresh", "--all"], cwd=str(self.state),
                               capture_output=True, timeout=600)
            except (OSError, subprocess.TimeoutExpired) as e:
                log(f"registry refresh failed: {e}")


class Handler(BaseHTTPRequestHandler):
    bridge = None

    def reply(self, code, body=b"", ctype="text/plain"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self.reply(200, self.bridge.rev.encode())
        else:
            self.reply(404)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 1 << 20:
            self.reply(413)
            return
        body = self.rfile.read(n)
        if body.endswith(b"\0"):
            body = body[:-1]
        argv = [a.decode("utf-8", "replace") for a in body.split(b"\0")] if body else []
        name = self.bridge.sandbox_of(self.headers.get("X-Wto-Token"))
        if not name:
            self.reply(403)
            return
        if self.path == "/tmux":
            out = self.bridge.tmux(name, self.headers.get("X-Wto-Pane"), argv)
            if out is None:
                log(f"{name}: refused tmux {argv!r}")
                self.reply(403)
            else:
                self.reply(200, out.encode())
        elif self.path == "/claim":
            alive = self.headers.get("X-Wto-Alive") or ""
            if not alive.isdigit():
                self.reply(400)
                return
            rc, out, err = self.bridge.claim(name, self.headers.get("X-Wto-Cwd"), alive, argv)
            self.reply(200, json.dumps({"rc": rc, "stdout": out, "stderr": err}).encode(),
                       "application/json")
        else:
            self.reply(404)

    def log_message(self, fmt, *args):
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--state", required=True)
    ap.add_argument("--wto", required=True)
    ap.add_argument("--rev", default="")
    a = ap.parse_args()
    try:
        os.setsid()
    except OSError:
        pass
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    bridge = Bridge(a.state, a.wto, a.rev)
    Handler.bridge = bridge
    server = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    (Path(a.state) / "bridge.pid").write_text(str(os.getpid()))
    threading.Thread(target=bridge.watch_leases, daemon=True).start()
    threading.Thread(target=bridge.refresh_registries, daemon=True).start()
    log(f"listening on 127.0.0.1:{a.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
