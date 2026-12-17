"""The host bridge: what a sandbox's ``dot`` and ``tmux`` shims reach, on 127.0.0.1.

A request carries its sandbox's token (``X-Dot-Token``), the caller's tmux pane
(``X-Dot-Pane``) and folder (``X-Dot-Cwd``); the body is ``X-Dot-Argc`` NUL-terminated
arguments, then stdin. The token alone decides the sandbox. The pane counts only while
dot registered it to that sandbox, and the folder only inside the sandbox's project; else
the command runs at the project root, outside tmux. A folder whose git links lead
anywhere but the project's own git dir is refused (``git.check_links``), and every git
the command runs ignores config that would run a program (``git.safe_env``).

``POST /dot`` runs an allowed ``dot`` command and answers ``X-Dot-Exit`` and
``X-Dot-Stdout-Length``, with stdout then stderr as the body. Each runs as its own
``dot`` process: commands depend on their folder and environment, and ``claim wait``
blocks, so they cannot share this one. ``DOT_SB_SANDBOX`` tells ``dot agent send`` which
sandbox's sessions it may reach. ``POST /tmux`` runs the agent hooks' tmux forms on the
caller's own pane and answers tmux's stdout.
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import cast

from dotcli.core import git, paths
from dotcli.core.errors import DotError
from dotcli.sb import state

_PACKAGE = Path(__file__).resolve().parent.parent


def code_hash(package: Path = _PACKAGE) -> str:
    """A digest of dot's Python files: a running bridge reports the one it started
    with, so its service can tell it runs code its checkout no longer holds."""
    digest = hashlib.sha256()
    for file in sorted(package.rglob("*.py")):
        digest.update(f"{file.relative_to(package)}\0".encode())
        digest.update(file.read_bytes())
    return digest.hexdigest()[:16]


REFUSED = 77
"""EX_NOPERM: a command a sandbox may not run."""

ALLOWED = (
    "dot agent claim …",
    "dot agent title …",
    "dot agent header",
    "dot agent send …",
    "dot project profile [--path]",
    "dot project default [--refresh]",
    "dot project dir",
    "dot wt ls --json [--files]",
)

_MAX_BODY = 1 << 20
_STATES = {"starting", "working", "idle", "blocked", "exited"}
_PANE_OPTIONS = {
    "@ai_state": re.compile(r"|".join(sorted(_STATES))),
    "@ai_state_at": re.compile(r"[0-9]{1,12}"),
    "@ai_session": re.compile(r"[A-Za-z0-9_-]{1,128}"),
}
_WINDOW_OPTIONS = {"@ai_waiting": re.compile(r"1")}


def allowed(argv: list[str]) -> bool:
    """Whether a sandbox may run ``dot <argv>``. ``send`` reads no file here: the guest's
    shim turns ``-f FILE`` into stdin."""
    match argv:
        case ["agent", "claim", *_] | ["agent", "title", *_] | ["agent", "header"]:
            return True
        case ["agent", "send", *rest]:
            return not any(a == "-f" or a.startswith(("-f", "--file")) for a in rest)
        case ["project", "profile"] | ["project", "profile", "--path"]:
            return True
        case ["project", "default"] | ["project", "default", "--refresh"] | ["project", "dir"]:
            return True
        case ["wt", "ls", *rest]:
            return "--json" in rest and set(rest) <= {"--json", "--files"}
        case _:
            return False


def forwarded(argv: list[str]) -> bool:
    """Whether ``dot <argv>`` inside a sandbox goes to the bridge: what it runs, and
    ``send -f``, whose file the guest's shim turns into stdin."""
    return allowed(argv) or argv[:2] == ["agent", "send"]


def _form(words: list[str], pane: str) -> list[str] | None:
    """One tmux command, normalized, when it is a hook form for ``pane``."""
    if not words:
        return None
    command, flags, target, rest = words[0], "", None, words[1:]
    while rest and rest[0].startswith("-") and len(rest[0]) > 1:
        word = rest.pop(0)[1:]
        if "t" in word:
            before, _, after = word.partition("t")
            flags += before
            if after:
                target = after
            elif rest:
                target = rest.pop(0)
            else:
                return None
        else:
            flags += word
    if target != pane or len(set(flags)) != len(flags):
        return None
    if command in ("display-message", "display"):
        if flags == "p" and rest == ["#S"]:
            return ["display-message", "-p", "-t", pane, "#S"]
        return None
    if command not in ("set-option", "set"):
        return None
    scope = set(flags) - {"u", "q"}
    unset = "u" in flags
    options = {"p": _PANE_OPTIONS, "w": _WINDOW_OPTIONS}.get("".join(scope))
    if options is None or not rest or rest[0] not in options:
        return None
    name = rest[0]
    if unset:
        if rest != [name]:
            return None
        return ["set-option", f"-{''.join(scope)}", "-u", "-t", pane, name]
    if len(rest) != 2 or not options[name].fullmatch(rest[1]):
        return None
    return ["set-option", f"-{''.join(scope)}", "-t", pane, name, rest[1]]


def tmux_forms(argv: list[str], pane: str) -> list[list[str]] | None:
    """The hook forms in ``argv`` (commands separated by ``;``) for ``pane``, normalized;
    None when any of them is something else."""
    forms: list[list[str]] = []
    current: list[str] = []
    for word in [*argv, ";"]:
        if word != ";":
            current.append(word)
            continue
        form = _form(current, pane)
        if form is None:
            return None
        forms.append(form)
        current = []
    return forms or None


def dot_command() -> list[str]:
    """This dot, as its own process."""
    return [str(Path(sys.executable).parent / "dot")]


def _within(cwd: str, root: Path) -> Path:
    if cwd and Path(cwd).is_absolute():
        real = Path(os.path.realpath(cwd))
        top = Path(os.path.realpath(root))
        if real == top or top in real.parents:
            return real
    return root


class _Handler(BaseHTTPRequestHandler):
    server_version = "dot-sb-bridge"
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: object) -> None:
        return

    def _reply(self, status: int, body: bytes, headers: dict[str, str] | None = None) -> None:
        self.send_response(status)
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path == "/health":
            code = cast(Server, self.server).code
            self._reply(200, f"dot sb bridge\ncode {code}\n".encode())
        else:
            self._reply(404, b"not found\n")

    def do_POST(self) -> None:
        sandbox = state.by_token(self.headers.get("X-Dot-Token", ""))
        if sandbox is None:
            self._reply(403, b"dot: unknown sandbox token\n")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            argc = int(self.headers.get("X-Dot-Argc", ""))
        except ValueError:
            self._reply(400, b"dot: bad request\n")
            return
        if not 0 <= length <= _MAX_BODY:
            self._reply(413, b"dot: request too large\n")
            return
        body = self.rfile.read(length)
        parts = body.split(b"\0", argc)
        if argc < 0 or len(parts) != argc + 1:
            self._reply(400, b"dot: bad request\n")
            return
        try:
            argv = [p.decode() for p in parts[:argc]]
        except UnicodeDecodeError:
            self._reply(400, b"dot: bad request\n")
            return
        stdin = parts[argc]
        pane_id = self.headers.get("X-Dot-Pane", "")
        pane = state.pane(pane_id)
        if pane is not None and pane.sandbox != sandbox:
            pane = None
        if self.path == "/dot":
            self._dot(sandbox, pane_id if pane else None, pane, argv, stdin)
        elif self.path == "/tmux":
            self._tmux(pane_id if pane else None, pane, argv)
        else:
            self._reply(404, b"not found\n")

    def _dot(
        self,
        sandbox: str,
        pane_id: str | None,
        pane: state.Pane | None,
        argv: list[str],
        stdin: bytes,
    ) -> None:
        if not allowed(argv):
            words = " ".join(argv[:2]) or "(nothing)"
            text = f"dot: dot {words} is not available in a sandbox; it may run:\n" + "".join(
                f"  {a}\n" for a in ALLOWED
            )
            self._result(REFUSED, b"", text.encode())
            return
        root = state.root(sandbox)
        if root is None:
            self._result(1, b"", f"dot: no project recorded for {sandbox}\n".encode())
            return
        cwd = _within(self.headers.get("X-Dot-Cwd", ""), root)
        try:
            git.check_links(cwd, root)
        except DotError as err:
            self._result(REFUSED, b"", f"dot: {err.message}\n".encode())
            return
        env = {k: v for k, v in os.environ.items() if k not in ("TMUX", "TMUX_PANE")}
        env.update(git.safe_env())
        env["DOT_SB_SANDBOX"] = sandbox
        env["DOTFILES_DIR"] = str(paths.dotfiles_dir())
        if pane is not None and pane_id is not None and pane.tmux:
            env["TMUX"], env["TMUX_PANE"] = pane.tmux, pane_id
        try:
            done = subprocess.run(
                [*dot_command(), *argv],
                cwd=cwd,
                env=env,
                input=stdin,
                capture_output=True,
                check=False,
            )
        except OSError as err:
            self._result(1, b"", f"dot: the bridge could not run dot: {err}\n".encode())
            return
        self._result(done.returncode, done.stdout, done.stderr)

    def _result(self, code: int, out: bytes, err: bytes) -> None:
        self._reply(200, out + err, {"X-Dot-Exit": str(code), "X-Dot-Stdout-Length": str(len(out))})

    def _tmux(self, pane_id: str | None, pane: state.Pane | None, argv: list[str]) -> None:
        forms = tmux_forms(argv, pane_id) if pane_id and pane and pane.tmux else None
        if forms is None or pane is None:
            self._reply(403, b"dot: not a hook tmux form for this session's pane\n")
            return
        joined: list[str] = []
        for form in forms:
            joined += [*([";"] if joined else []), *form]
        env = dict(os.environ)
        env["TMUX"] = pane.tmux
        try:
            done = subprocess.run(
                ["tmux", *joined], env=env, capture_output=True, check=False, timeout=10
            )
        except OSError, subprocess.TimeoutExpired:
            self._reply(502, b"dot: tmux did not answer\n")
            return
        self._reply(200 if done.returncode == 0 else 502, done.stdout)


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address: tuple[str, int]) -> None:
        super().__init__(address, _Handler)
        self.code = code_hash()


def make_server(port: int, host: str = "127.0.0.1") -> Server:
    return Server((host, port))


def serve(port: int) -> None:
    server = make_server(port)
    try:
        server.serve_forever()
    finally:
        server.server_close()


def running_code(port: int) -> str | None:
    """The code hash the bridge on ``port`` reports; empty for a bridge from before it
    reported one, None when no bridge answers."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as reply:
            lines = reply.read().decode(errors="replace").splitlines()
    except OSError:
        return None
    if not lines or lines[0] != "dot sb bridge":
        return None
    return next((line.removeprefix("code ") for line in lines[1:] if line.startswith("code ")), "")


def healthy(port: int) -> bool:
    return running_code(port) is not None
