"""dot agent header, send and title against a private tmux server."""

from __future__ import annotations

import io
import json
import re
import time
from pathlib import Path

import pytest

from dotcli.main import cli, run
from tests.conftest import TmuxServer, system_path
from tests.wt.conftest import wait_for_command

HEADER = "[session message · from proj/{} (session) · agent notice]"


class Terminal(io.StringIO):
    def isatty(self) -> bool:
        return True


def test_header_names_the_project_and_this_worktree(
    proj: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for folder, label in (("amber", "feat"), ("cobalt", "cobalt"), (".", "proj")):
        monkeypatch.chdir(proj / folder)
        assert run(cli, ["agent", "header"]) == 0
        assert capsys.readouterr().out == HEADER.format(label) + "\n"


@pytest.fixture
def receiver(tmp_path: Path) -> Path:
    """A harness stand-in named claude that writes what it reads to the file it is given."""
    folder = tmp_path / "receiver"
    folder.mkdir()
    (folder / "claude").write_text(
        '#!/bin/sh\nexec 3>"$1"\nwhile IFS= read -r l; do echo "$l" >&3; done\n'
    )
    (folder / "claude").chmod(0o755)
    return folder


def live_pane(
    server: TmuxServer, receiver: Path, proj: Path, folder: str, out: Path, **options: str
) -> str:
    pane = server.pane(
        f"{receiver}/claude {out}",
        proj / folder,
        ai_tool="claude",
        ai_wt=str(proj / folder),
        **options,
    )
    wait_for_command(server, pane, "claude")
    return pane


def wait_for_text(file: Path, text: str) -> None:
    deadline = time.monotonic() + 10
    while not file.exists() or text not in file.read_text():
        assert time.monotonic() < deadline, f"{file} never got {text!r}"
        time.sleep(0.05)


def test_send_pastes_the_message_with_its_header(
    proj: Path,
    tmux_server: TmuxServer,
    receiver: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    out = tmp_path / "got"
    live_pane(tmux_server, receiver, proj, "cobalt", out, ai_state="idle")
    monkeypatch.chdir(proj / "amber")
    assert run(cli, ["agent", "send", "cobalt", "please", "rebase"]) == 0
    assert capsys.readouterr().out == "cobalt: sent (claude, idle)\n"
    wait_for_text(out, "please rebase\n")
    assert out.read_text() == HEADER.format("feat") + "\nplease rebase\n"
    assert tmux_server("list-buffers") == ""


def test_send_reads_a_file_or_stdin(
    proj: Path,
    tmux_server: TmuxServer,
    receiver: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    out = tmp_path / "got"
    live_pane(tmux_server, receiver, proj, "cobalt", out, ai_state="working")
    monkeypatch.chdir(proj / "amber")
    message = tmp_path / "msg"
    message.write_text("line one\nline two\n\n\n")
    assert run(cli, ["agent", "send", "-f", str(message), "cobalt", "ignored"]) == 0
    wait_for_text(out, "line two\n")
    assert out.read_text() == HEADER.format("feat") + "\nline one\nline two\n"
    monkeypatch.setattr("sys.stdin", io.StringIO("from stdin\n"))
    assert run(cli, ["agent", "send", str(proj / "cobalt")]) == 0
    wait_for_text(out, "from stdin\n")
    assert capsys.readouterr().out.count("cobalt: sent (claude, working)") == 2


@pytest.mark.parametrize(
    ("options", "harness", "code", "line"),
    [
        ({"ai_state": "blocked"}, True, 6, re.escape("cobalt: waiting on a question; not sent")),
        (
            {},
            True,
            6,
            re.escape(
                "cobalt: state unknown (session predates pane tags); not sent; close its window"
                " and run wta to reopen it tagged, or pass --force"
            ),
        ),
        ({"ai_state": "exited"}, True, 5, re.escape("cobalt: session has exited")),
        ({"ai_state": "idle"}, False, 5, re.escape("cobalt: session has exited")),
        (
            {"ai_state": "starting", "ai_state_at": "NOW"},
            True,
            7,
            r"cobalt: launched [01]s ago; retry shortly",
        ),
    ],
)
def test_send_refuses_rather_than_risk_it(
    proj: Path,
    tmux_server: TmuxServer,
    receiver: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    options: dict[str, str],
    harness: bool,
    code: int,
    line: str,
) -> None:
    options = {k: str(int(time.time())) if v == "NOW" else v for k, v in options.items()}
    out = tmp_path / "got"
    if harness:
        live_pane(tmux_server, receiver, proj, "cobalt", out, **options)
    else:
        tmux_server.pane(
            "sleep 600", proj / "cobalt", ai_tool="claude", ai_wt=str(proj / "cobalt"), **options
        )
    monkeypatch.chdir(proj / "amber")
    assert run(cli, ["agent", "send", "cobalt", "hi"]) == code
    assert re.fullmatch(line + "\n", capsys.readouterr().out)
    assert not out.exists() or out.read_text() == ""


def test_send_force_delivers_to_an_unknown_state(
    proj: Path,
    tmux_server: TmuxServer,
    receiver: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    out = tmp_path / "got"
    live_pane(tmux_server, receiver, proj, "cobalt", out)
    monkeypatch.chdir(proj / "amber")
    assert run(cli, ["agent", "send", "--force", "cobalt", "hi"]) == 0
    assert capsys.readouterr().out == "cobalt: sent (claude, unknown)\n"
    wait_for_text(out, "hi\n")


def test_send_without_a_session_or_to_itself(
    proj: Path,
    tmux_server: TmuxServer,
    receiver: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(proj / "amber")
    assert run(cli, ["agent", "send", "main", "hi"]) == 4
    assert capsys.readouterr().out == "main: no session\n"
    pane = live_pane(tmux_server, receiver, proj, "amber", tmp_path / "got", ai_state="idle")
    monkeypatch.setenv("TMUX_PANE", pane)
    assert run(cli, ["agent", "send", "feat", "hi"]) == 4
    assert capsys.readouterr().out == "feat: is this session, skipped\n"


def test_send_to_opencode_goes_through_its_server(
    proj: Path,
    tmux_server: TmuxServer,
    stubs: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    api = tmp_path / "api"
    api.mkdir()
    log = tmp_path / "api.log"
    (api / "opencode").write_text(f'#!/bin/sh\n{{ pwd; printf "%s\\n" "$@"; }} > {log}\n')
    (api / "opencode").chmod(0o755)
    monkeypatch.setenv("PATH", system_path(api, tmux_server.bin_dir))
    pane = tmux_server.pane(
        f"{stubs}/opencode",
        proj / "cobalt",
        ai_tool="opencode",
        ai_wt=str(proj / "cobalt"),
        ai_state="working",
        ai_session="ses_9",
    )
    wait_for_command(tmux_server, pane, "opencode")
    monkeypatch.chdir(proj / "amber")
    assert run(cli, ["agent", "send", "cobalt", "héllo", '"q"']) == 0
    assert capsys.readouterr().out == "cobalt: sent (opencode, working)\n"
    body = HEADER.format("feat") + '\nhéllo "q"'
    data = json.dumps(
        {"text": body, "delivery": "queue"}, ensure_ascii=False, separators=(",", ":")
    )
    assert log.read_text().split("\n") == [
        str(proj / "cobalt"),
        "api",
        "session.prompt",
        "--param",
        "sessionID=ses_9",
        "--data",
        data,
        "",
    ]


def test_send_to_a_sandboxed_opencode_pastes_into_its_pane(
    proj: Path,
    tmux_server: TmuxServer,
    receiver: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The host's opencode cannot reach a server inside the sandbox."""
    from dotcli.sb import state

    api = tmp_path / "api"
    api.mkdir()
    log = tmp_path / "api.log"
    (api / "opencode").write_text(f"#!/bin/sh\necho ran > {log}\n")
    (api / "opencode").chmod(0o755)
    (receiver / "opencode").write_bytes((receiver / "claude").read_bytes())
    (receiver / "opencode").chmod(0o755)
    monkeypatch.setenv("PATH", system_path(api, tmux_server.bin_dir))
    got = tmp_path / "got"
    pane = tmux_server.pane(
        f"{receiver}/opencode {got}",
        proj / "cobalt",
        ai_tool="opencode",
        ai_wt=str(proj / "cobalt"),
        ai_state="working",
        ai_session="ses_9",
    )
    wait_for_command(tmux_server, pane, "opencode")
    tmux = tmux_server("display-message", "-p", "#{socket_path},1,0")
    pid = int(tmux_server("display-message", "-p", "-t", pane, "#{pane_pid}"))
    state.register_pane(pane, "proj", tmux=tmux, pid=pid)
    monkeypatch.setenv("TMUX", tmux)
    monkeypatch.chdir(proj / "amber")
    assert run(cli, ["agent", "send", "cobalt", "hi"]) == 0
    assert capsys.readouterr().out == "cobalt: sent (opencode, working)\n"
    wait_for_text(got, "hi\n")
    assert not log.exists()


def test_send_needs_a_message_and_a_known_name(
    proj: Path,
    tmux_absent: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(proj / "amber")
    assert run(cli, ["agent", "send", "nope", "hi"]) == 1
    assert capsys.readouterr().err == "dot: send: no worktree for 'nope'\n"
    monkeypatch.setattr("sys.stdin", Terminal())
    assert run(cli, ["agent", "send", "main"]) == 64
    assert "send: no message (pass words, -f file, or stdin)" in capsys.readouterr().err


# ─── title ────────────────────────────────────────────────────────────────────


def test_title_labels_the_window_and_saves_it(
    proj: Path, tmux_server: TmuxServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    pane = tmux_server.pane("sleep 600", proj / "amber")
    tmux_server("set-option", "-w", "-t", pane, "@ai_wt", str(proj / "amber"))
    monkeypatch.setenv("TMUX_PANE", pane)
    monkeypatch.chdir(proj / "main")
    saved = proj / ".git/worktrees/amber/ai-title"
    assert run(cli, ["agent", "title", "#12", "fix", "--clear"]) == 0
    assert tmux_server("show-options", "-wqv", "-t", pane, "@ai_title") == "#12 fix --clear"
    assert saved.read_text() == "#12 fix --clear\n"
    assert run(cli, ["agent", "title", "--clear"]) == 0
    assert tmux_server("show-options", "-wqv", "-t", pane, "@ai_title") == ""
    assert not saved.exists()


def test_title_outside_a_worktree_window_sets_only_the_option(
    tmp_path: Path, tmux_server: TmuxServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    pane = tmux_server.pane("sleep 600", tmp_path)
    monkeypatch.setenv("TMUX_PANE", pane)
    monkeypatch.chdir(tmp_path)
    assert run(cli, ["agent", "title", "-x", "y"]) == 0
    assert tmux_server("show-options", "-wqv", "-t", pane, "@ai_title") == "-x y"


def test_title_needs_tmux_and_its_arguments(
    tmux_absent: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert run(cli, ["agent", "title", "x"]) == 1
    assert capsys.readouterr().err == "dot: title: not inside tmux\n"
    assert run(cli, ["agent", "title"]) == 64
    assert "title: give the text, or --clear" in capsys.readouterr().err
    assert run(cli, ["agent", "title", "--clear", "x"]) == 64
    assert "title: --clear takes no text" in capsys.readouterr().err


def test_from_a_sandbox_send_reaches_only_that_sandboxs_sessions(
    proj: Path,
    tmux_server: TmuxServer,
    receiver: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from dotcli.sb import state

    now = str(int(time.time()) - 60)
    host = tmp_path / "host-got"
    live_pane(tmux_server, receiver, proj, "cobalt", host, ai_state="idle", ai_state_at=now)
    boxed = tmp_path / "boxed-got"
    pane = live_pane(tmux_server, receiver, proj, "amber", boxed, ai_state="idle",
                     ai_state_at=now)  # fmt: skip
    tmux = tmux_server("display-message", "-p", "#{socket_path},1,0")
    pid = int(tmux_server("display-message", "-p", "-t", pane, "#{pane_pid}"))
    state.register_pane(pane, "proj", tmux=tmux, pid=pid)
    monkeypatch.setenv("TMUX", tmux)
    monkeypatch.setenv("DOT_SB_SANDBOX", "proj")
    monkeypatch.chdir(proj / "main")
    assert run(cli, ["agent", "send", "cobalt", "hi"]) == 6
    assert capsys.readouterr().out == "cobalt: not in this sandbox; not sent\n"
    assert run(cli, ["agent", "send", "feat", "hi"]) == 0
    wait_for_text(boxed, "hi\n")
    monkeypatch.setenv("DOT_SB_SANDBOX", "other")
    assert run(cli, ["agent", "send", "feat", "again"]) == 6
