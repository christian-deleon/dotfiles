"""The host bridge: which dot commands and tmux forms a sandbox may run, and the HTTP
server that runs them for the sandbox a token names."""

from __future__ import annotations

import json
import os
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest

from dotcli.sb import bridge, state
from tests.conftest import TmuxServer
from tests.git_fixtures import make_bare_project


@pytest.mark.parametrize(
    "argv",
    [
        ["agent", "claim", "take", "db"],
        ["agent", "claim", "wait", "db", "--timeout", "5"],
        ["agent", "title", "fixing the parser"],
        ["agent", "title", "--clear"],
        ["agent", "header"],
        ["agent", "send", "amber", "hello"],
        ["agent", "send", "amber"],
        ["project", "profile"],
        ["project", "profile", "--path"],
        ["project", "default"],
        ["project", "default", "--refresh"],
        ["project", "dir"],
        ["wt", "ls", "--json"],
        ["wt", "ls", "--files", "--json"],
    ],
)
def test_allowed_commands(argv: list[str]) -> None:
    assert bridge.allowed(argv)


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["self", "update"],
        ["agent"],
        ["agent", "header", "x"],
        ["agent", "send", "-f", "/etc/passwd", "amber"],
        ["agent", "send", "--file=/etc/passwd", "amber"],
        ["project", "default", "--refresh", "x"],
        ["project", "edit"],
        ["project", "profile", "--help"],
        ["wt", "ls"],
        ["wt", "ls", "--json", "--all"],
        ["wt", "new"],
        ["sb", "rm", "-y"],
    ],
)
def test_refused_commands(argv: list[str]) -> None:
    assert not bridge.allowed(argv)


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        (["agent", "title", "fixing the parser"], True),
        (["wt", "ls", "--json"], True),
        (["agent", "send", "-f", "note.md", "amber"], True),
        (["agent", "send", "--file=note.md", "amber"], True),
        (["wt", "ls"], False),
        (["self", "update"], False),
        (["project", "edit"], False),
        (["agent"], False),
    ],
)
def test_the_guest_forwards_what_the_bridge_runs(argv: list[str], expected: bool) -> None:
    """Sends with a file count too: the guest's shim turns the file into stdin."""
    assert bridge.forwarded(argv) is expected


@pytest.mark.parametrize(
    ("argv", "forms"),
    [
        (
            [
                "set-option", "-p", "-t", "%3", "@ai_state", "working", ";",
                "set-option", "-p", "-t", "%3", "@ai_state_at", "1765000000",
            ],
            [
                ["set-option", "-p", "-t", "%3", "@ai_state", "working"],
                ["set-option", "-p", "-t", "%3", "@ai_state_at", "1765000000"],
            ],
        ),
        (
            ["set-option", "-wt", "%3", "@ai_waiting", "1"],
            [["set-option", "-w", "-t", "%3", "@ai_waiting", "1"]],
        ),
        (
            ["set-option", "-wut", "%3", "@ai_waiting"],
            [["set-option", "-w", "-u", "-t", "%3", "@ai_waiting"]],
        ),
        (
            ["set-option", "-p", "-t", "%3", "@ai_session", "ses_ABC-12"],
            [["set-option", "-p", "-t", "%3", "@ai_session", "ses_ABC-12"]],
        ),
        (
            ["set-option", "-p", "-u", "-t", "%3", "@ai_session"],
            [["set-option", "-p", "-u", "-t", "%3", "@ai_session"]],
        ),
        (
            ["display-message", "-p", "-t", "%3", "#S"],
            [["display-message", "-p", "-t", "%3", "#S"]],
        ),
    ],
)  # fmt: skip
def test_hook_tmux_forms_on_the_own_pane(argv: list[str], forms: list[list[str]]) -> None:
    assert bridge.tmux_forms(argv, "%3") == forms


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["set-option", "-p", "-t", "%4", "@ai_state", "working"],
        ["set-option", "-p", "@ai_state", "working"],
        ["set-option", "-p", "-t", "%3", "@ai_state", "hacked"],
        ["set-option", "-p", "-t", "%3", "@ai_state_at", "soon"],
        ["set-option", "-p", "-t", "%3", "@ai_tool", "claude"],
        ["set-option", "-g", "-t", "%3", "@ai_state", "idle"],
        ["set-option", "-p", "-t", "%3", "@ai_session", "x; rm -rf /"],
        ["set-option", "-p", "-t", "%3", "@ai_state"],
        ["set-option", "-pw", "-t", "%3", "@ai_waiting", "1"],
        ["set-option", "-w", "-t", "%3", "@ai_waiting", "2"],
        ["display-message", "-p", "-t", "%3", "#{pane_current_path}"],
        ["display-message", "-t", "%3", "#S"],
        ["send-keys", "-t", "%3", "rm -rf ~", "Enter"],
        ["set-option", "-p", "-t", "%3", "@ai_state", "idle", ";", "kill-server"],
        ["run-shell", "touch /tmp/x"],
    ],
)
def test_other_tmux_is_refused(argv: list[str]) -> None:
    assert bridge.tmux_forms(argv, "%3") is None


# ─── the server ──────────────────────────────────────────────────────────────


class Bridge:
    def __init__(self, port: int) -> None:
        self.url = f"http://127.0.0.1:{port}"

    def post(
        self,
        path: str,
        argv: list[str],
        token: str,
        *,
        pane: str = "",
        cwd: str = "",
        stdin: bytes = b"",
    ) -> tuple[int, dict[str, str], bytes]:
        body = b"".join(a.encode() + b"\0" for a in argv) + stdin
        request = urllib.request.Request(
            self.url + path,
            data=body,
            headers={
                "X-Dot-Token": token,
                "X-Dot-Pane": pane,
                "X-Dot-Cwd": cwd,
                "X-Dot-Argc": str(len(argv)),
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as reply:
                return reply.status, dict(reply.headers), reply.read()
        except urllib.error.HTTPError as err:
            return err.code, dict(err.headers), err.read()

    def dot(self, argv: list[str], token: str, **kw: object) -> tuple[int, str, str]:
        status, headers, body = self.post("/dot", argv, token, **kw)  # type: ignore[arg-type]
        assert status == 200, body
        length = int(headers["X-Dot-Stdout-Length"])
        return int(headers["X-Dot-Exit"]), body[:length].decode(), body[length:].decode()


@pytest.fixture
def fake_dot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A dot that reports its argv, cwd, stdin and the variables the bridge sets."""
    script = tmp_path / "fake-dot"
    script.write_text(
        "#!/usr/bin/env python3\n"
        "import json, os, sys\n"
        "keys = ('TMUX', 'TMUX_PANE', 'DOT_SB_SANDBOX', 'DOT_BRIDGE_TOKEN', 'GIT_CONFIG_COUNT')\n"
        "print(json.dumps({'argv': sys.argv[1:], 'cwd': os.getcwd(),\n"
        "  'stdin': sys.stdin.read(), 'env': {k: os.environ.get(k) for k in keys}}))\n"
        "print('a warning', file=sys.stderr)\n"
        "sys.exit(3)\n"
    )
    script.chmod(0o755)
    monkeypatch.setattr(bridge, "dot_command", lambda: [str(script)])
    return script


@pytest.fixture
def served() -> Iterator[Bridge]:
    server = bridge.make_server(0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield Bridge(server.server_address[1])
    finally:
        server.shutdown()
        server.server_close()


@pytest.fixture
def sandbox(tmp_path: Path) -> tuple[str, Path]:
    root = make_bare_project(tmp_path)
    (root / "main/src").mkdir()
    return state.ensure("proj", root), root


def test_health_reports_the_code_the_bridge_runs(served: Bridge) -> None:
    with urllib.request.urlopen(served.url + "/health", timeout=5) as reply:
        assert reply.read() == f"dot sb bridge\ncode {bridge.code_hash()}\n".encode()
    port = int(served.url.rpartition(":")[2])
    assert bridge.healthy(port)
    assert bridge.running_code(port) == bridge.code_hash()
    assert not bridge.healthy(1)
    assert bridge.running_code(1) is None


def test_the_code_hash_follows_the_files(tmp_path: Path) -> None:
    package = tmp_path / "pkg"
    (package / "sub").mkdir(parents=True)
    (package / "a.py").write_text("x = 1\n")
    (package / "sub/b.py").write_text("y = 2\n")
    first = bridge.code_hash(package)
    assert bridge.code_hash(package) == first
    (package / "sub/b.py").write_text("y = 3\n")
    assert bridge.code_hash(package) != first


def test_a_bad_token_is_refused(served: Bridge, sandbox: tuple[str, Path]) -> None:
    status, _, body = served.post("/dot", ["agent", "header"], "nope")
    assert status == 403
    assert b"token" in body


def test_an_allowed_command_runs_in_the_callers_folder(
    served: Bridge, sandbox: tuple[str, Path], fake_dot: Path
) -> None:
    token, root = sandbox
    state.register_pane("%5", "proj", tmux="/tmp/tmux-1/x,1,0", pid=os.getpid())
    code, out, err = served.dot(
        ["agent", "title", "hi"], token, pane="%5", cwd=str(root / "main/src")
    )
    assert code == 3
    assert err == "a warning\n"
    seen = json.loads(out)
    assert seen["argv"] == ["agent", "title", "hi"]
    assert seen["cwd"] == str(root / "main/src")
    assert seen["env"] == {
        "TMUX": "/tmp/tmux-1/x,1,0",
        "TMUX_PANE": "%5",
        "DOT_SB_SANDBOX": "proj",
        "DOT_BRIDGE_TOKEN": None,
        "GIT_CONFIG_COUNT": "4",
    }


def test_outside_the_project_or_an_unregistered_pane(
    served: Bridge, sandbox: tuple[str, Path], fake_dot: Path, tmp_path: Path
) -> None:
    token, root = sandbox
    state.ensure("other", tmp_path / "other")
    state.register_pane("%6", "other", tmux="/tmp/tmux-1/x,1,0", pid=os.getpid())
    (root / "escape").symlink_to(tmp_path)
    for cwd in ("/etc", str(root / "escape"), "relative", ""):
        _, out, _ = served.dot(["project", "dir"], token, pane="%6", cwd=cwd)
        seen = json.loads(out)
        assert seen["cwd"] == str(root)
        assert seen["env"]["TMUX_PANE"] is None
        assert seen["env"]["TMUX"] is None


def test_send_takes_its_message_on_stdin(
    served: Bridge, sandbox: tuple[str, Path], fake_dot: Path
) -> None:
    token, root = sandbox
    _, out, _ = served.dot(["agent", "send", "amber"], token, cwd=str(root), stdin=b"hello\n")
    assert json.loads(out)["stdin"] == "hello\n"


def test_other_commands_are_refused_with_a_message(
    served: Bridge, sandbox: tuple[str, Path], fake_dot: Path
) -> None:
    token, root = sandbox
    code, out, err = served.dot(["self", "update"], token, cwd=str(root))
    assert code == bridge.REFUSED
    assert out == ""
    assert "dot self update is not available in a sandbox" in err
    assert "dot agent claim" in err


def test_a_malformed_request(served: Bridge, sandbox: tuple[str, Path]) -> None:
    token, _ = sandbox
    request = urllib.request.Request(
        served.url + "/dot", data=b"x", headers={"X-Dot-Token": token, "X-Dot-Argc": "4"}
    )
    with pytest.raises(urllib.error.HTTPError) as err:
        urllib.request.urlopen(request, timeout=5)
    assert err.value.code == 400


def test_the_real_dot_answers_for_the_sandboxs_project(served: Bridge, proj: Path) -> None:
    token = state.ensure("my-proj", proj)
    code, out, _ = served.dot(["project", "dir"], token, cwd=str(proj / "amber"))
    assert code == 0
    assert out == f"{proj}/.git/orchestrate\n"


def test_tmux_forms_reach_the_callers_pane_only(
    served: Bridge, sandbox: tuple[str, Path], tmux_server: TmuxServer, tmp_path: Path
) -> None:
    token, _ = sandbox
    pane = tmux_server.pane("sleep 600", tmp_path)
    other = tmux_server.pane("sleep 600", tmp_path)
    tmux = tmux_server("display-message", "-p", "#{socket_path},1,0")
    state.register_pane(pane, "proj", tmux=tmux, pid=os.getpid())
    argv = ["set-option", "-p", "-t", pane, "@ai_state", "working"]
    status, _, _ = served.post("/tmux", argv, token, pane=pane)
    assert status == 200
    assert tmux_server("show-options", "-pqv", "-t", pane, "@ai_state") == "working"
    status, _, body = served.post("/tmux", ["display-message", "-p", "-t", pane, "#S"], token,
                                  pane=pane)  # fmt: skip
    assert (status, body) == (200, b"test\n")

    status, _, _ = served.post(
        "/tmux", ["set-option", "-p", "-t", other, "@ai_state", "idle"], token, pane=pane
    )
    assert status == 403
    status, _, _ = served.post(
        "/tmux", ["set-option", "-p", "-t", other, "@ai_state", "idle"], token, pane=other
    )
    assert status == 403
    assert tmux_server("show-options", "-pqv", "-t", other, "@ai_state") == ""


def test_a_folder_whose_git_leads_elsewhere_is_refused(
    served: Bridge, proj: Path, fake_dot: Path, tmp_path: Path
) -> None:
    token = state.ensure("my-proj", proj)
    other = make_bare_project(tmp_path / "o", "other")
    nested = proj / "amber/x"
    nested.mkdir()
    (nested / ".git").write_text(f"gitdir: {other}/.git\n")
    code, out, err = served.dot(["project", "dir"], token, cwd=str(nested))
    assert (code, out) == (bridge.REFUSED, "")
    assert "amber/x: its git links" in err
    (proj / "amber/.git").write_text(f"gitdir: {other}/.git/worktrees/amber\n")
    code, _, err = served.dot(["wt", "ls", "--json"], token, cwd=str(proj / "amber"))
    assert code == bridge.REFUSED
    assert "amber: its git links" in err
    code, out, _ = served.dot(["project", "dir"], token, cwd=str(proj / "main"))
    assert code == 3
