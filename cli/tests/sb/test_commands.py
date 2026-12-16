"""dot sb against a fake sbx: the starter config, the sandbox's lifecycle, and the lines
that run agents, shells and commands in it."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import pytest

from dotcli.core import paths
from dotcli.main import cli, run
from dotcli.sb import bridge, export, sbx, service, state
from tests.git_fixtures import git
from tests.sb.conftest import FakeSbx


class Exec(Exception):
    def __init__(self, argv: list[str]) -> None:
        super().__init__(argv)
        self.argv = argv


@pytest.fixture
def exported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    out = tmp_path / "export"
    out.mkdir()
    monkeypatch.setattr(export, "refresh", lambda: out)
    return out


@pytest.fixture
def execs(monkeypatch: pytest.MonkeyPatch) -> None:
    def execvp(file: str, argv: list[str]) -> None:
        assert file == argv[0]
        raise Exec(argv)

    monkeypatch.setattr(os, "execvp", execvp)


@pytest.fixture
def bridge_up(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    asked: list[int] = []

    def ensure(port: int) -> bool:
        asked.append(port)
        return True

    monkeypatch.setattr(service, "ensure_running", ensure)
    return asked


def never(port: int) -> bool:
    return False


def run_exec(args: list[str]) -> list[str]:
    with pytest.raises(Exec) as done:
        run(cli, args)
    return done.value.argv


# ─── init / edit ────────────────────────────────────────────────────────────


def test_init_writes_the_template_and_commits_it(
    proj: Path, agent_files: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    monkeypatch.chdir(proj / "main")
    assert run(cli, ["sb", "init"]) == 0
    home = agent_files / "projects/My.Proj/sandbox"
    text = (home / "sbxenv.yaml").read_text()
    assert "The My.Proj sandbox" in text
    assert f"{paths.PRODUCTION}/bin/dot sb secret" in text
    assert f"{paths.PRODUCTION}/sbx/kits/open" in text
    assert "__" not in text
    assert "displayName: My.Proj" in (home / "kit/kit.yaml").read_text()
    assert git("log", "--format=%s", cwd=agent_files).splitlines()[0] == (
        "feat(My.Proj): add sandbox config"
    )
    assert git("status", "--porcelain", cwd=agent_files) == ""
    assert "dot sb up" in capsys.readouterr().err

    assert run(cli, ["sb", "init"]) == 1
    assert "already has a sandbox" in capsys.readouterr().err


def test_commands_need_a_configured_project(
    proj: Path, agent_files: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    monkeypatch.chdir(proj / "main")
    assert run(cli, ["sb", "plan"]) == 1
    assert "dot sb init" in capsys.readouterr().err


def test_edit_opens_the_project_file(
    proj: Path, configured: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    seen = tmp_path / "seen"
    monkeypatch.setenv("EDITOR", f"sh -c 'echo \"$0\" > {seen}'")
    monkeypatch.chdir(proj / "main")
    assert run(cli, ["sb", "edit"]) == 0
    assert seen.read_text().strip() == str(configured)


# ─── plan / up / lifecycle ──────────────────────────────────────────────────


def test_plan_refreshes_the_export_first(
    proj: Path, configured: Path, fake_sbx: FakeSbx, exported: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    monkeypatch.chdir(proj / "amber")
    assert run(cli, ["sb", "plan"]) == 0
    argv = fake_sbx.argv()[0]
    assert argv[:2] == ["env", "plan"]
    assert f"export={exported}" in argv


def test_up_creates_once_then_starts(
    proj: Path, configured: Path, fake_sbx: FakeSbx, exported: Path, bridge_up: list[int],
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    monkeypatch.chdir(proj / "main")
    fake_sbx.reply("policy-check", json.dumps({"allowed": False}))
    assert run(cli, ["sb", "up", "-y"]) == 0
    creates = [a for a in fake_sbx.argv() if a[:2] == ["env", "create"]]
    assert len(creates) == 1 and "--force" in creates[0]
    assert (proj / ".git/orchestrate/claims").is_dir()
    assert (proj / ".git/hooks").is_dir()
    assert state.root("my-proj") == proj
    token = state.sandbox_dir("my-proj") / "token"
    assert stat.S_IMODE(token.stat().st_mode) == 0o600
    assert bridge_up == [sbx.PORT]

    fake_sbx.sandboxes({"name": "my-proj", "status": "stopped"})
    assert run(cli, ["sb", "up"]) == 0
    assert fake_sbx.argv()[-1] == ["exec", "my-proj", "true"]
    fake_sbx.sandboxes({"name": "my-proj", "status": "running"})
    before = len(fake_sbx.argv())
    assert run(cli, ["sb", "up"]) == 0
    assert [a for a in fake_sbx.argv()[before:] if a[0] in ("env", "exec")] == []
    capsys.readouterr()


def test_up_warns_about_the_bridge_and_an_open_policy(
    proj: Path, configured: Path, fake_sbx: FakeSbx, exported: Path,
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    monkeypatch.chdir(proj / "main")
    monkeypatch.setattr(service, "ensure_running", never)
    fake_sbx.reply("policy-check", json.dumps({"allowed": True}))
    fake_sbx.sandboxes({"name": "my-proj", "status": "running"})
    assert run(cli, ["sb", "up"]) == 0
    err = capsys.readouterr().err
    assert "bridge" in err and "dot sb bridge serve" in err
    assert "global policy allows unknown hosts" in err


def test_up_without_a_terminal_needs_yes_to_create(
    proj: Path, configured: Path, fake_sbx: FakeSbx, exported: Path, bridge_up: list[int],
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    monkeypatch.chdir(proj / "main")
    fake_sbx.reply("policy-check", json.dumps({"allowed": False}))
    assert run(cli, ["sb", "up"]) == 64
    assert "-y" in capsys.readouterr().err
    assert not [a for a in fake_sbx.argv() if a[:2] == ["env", "create"]]


def test_stop_restart_rebuild_and_rm(
    proj: Path, configured: Path, fake_sbx: FakeSbx, exported: Path, bridge_up: list[int],
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    monkeypatch.chdir(proj / "main")
    fake_sbx.reply("policy-check", json.dumps({"allowed": False}))
    fake_sbx.sandboxes({"name": "my-proj", "status": "running"})
    state.ensure("my-proj", proj)
    state.register_pane("%1", "my-proj", tmux="", pid=os.getpid())

    assert run(cli, ["sb", "stop"]) == 0
    assert fake_sbx.argv()[-1] == ["stop", "my-proj"]
    assert run(cli, ["sb", "restart"]) == 0
    assert fake_sbx.argv()[-2:] == [["stop", "my-proj"], ["exec", "my-proj", "true"]]

    assert run(cli, ["sb", "rebuild"]) == 64
    assert run(cli, ["sb", "rebuild", "-y"]) == 0
    tail = [a[:2] for a in fake_sbx.argv()[-3:] if a[0] == "env"]
    assert tail == [["env", "rm"], ["env", "create"]]

    assert run(cli, ["sb", "rm"]) == 64
    assert run(cli, ["sb", "rm", "-y"]) == 0
    assert fake_sbx.argv()[-1][:2] == ["env", "rm"]
    assert state.names() == []
    assert state.pane("%1") is None


def test_status_ls_and_policy(
    proj: Path, configured: Path, fake_sbx: FakeSbx, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    monkeypatch.chdir(proj / "main")
    monkeypatch.setattr(bridge, "healthy", never)
    state.ensure("my-proj", proj)
    fake_sbx.sandboxes(
        {"name": "my-proj", "status": "running"}, {"name": "athenisdb", "status": "stopped"}
    )
    fake_sbx.reply(
        "policy-log",
        json.dumps({"blocked": [{"host": "example.com:443", "count": 3, "last_seen": "t"}]}),
    )
    assert run(cli, ["sb", "status"]) == 0
    out = capsys.readouterr().out
    assert "my-proj" in out and "running" in out and str(proj) in out
    assert "not answering" in out

    assert run(cli, ["sb", "ls"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0].split() == ["NAME", "STATUS", "PROJECT"]
    assert out[1].split() == ["athenisdb", "stopped", "-"]
    assert out[2].split() == ["my-proj", "running", str(proj)]

    assert run(cli, ["sb", "policy"]) == 0
    out = capsys.readouterr().out
    assert "example.com:443" in out and "3" in out

    fake_sbx.reply("policy-log", json.dumps({"blocked": []}))
    assert run(cli, ["sb", "policy"]) == 0
    assert "nothing refused" in capsys.readouterr().out


# ─── agent / sh / exec ──────────────────────────────────────────────────────


@pytest.fixture
def running(
    proj: Path, configured: Path, fake_sbx: FakeSbx, exported: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Path:  # fmt: skip
    fake_sbx.sandboxes({"name": "my-proj", "status": "running"})
    monkeypatch.chdir(proj / "amber")
    return exported


def test_agent_runs_the_harness_through_the_guest_launcher(
    running: Path, proj: Path, execs: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TMUX", "/tmp/tmux-1/default,7,0")
    monkeypatch.setenv("TMUX_PANE", "%9")
    argv = run_exec(["sb", "agent", "claude", "--", "--verbose"])
    env_file = state.sandbox_dir("my-proj") / "env"
    token = state.token("my-proj")
    assert env_file.read_text() == f"DOT_BRIDGE_TOKEN={token}\n"
    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600
    assert argv == [
        "sbx",
        "exec",
        "-w",
        str(proj / "amber"),
        "--env-file",
        str(env_file),
        "-e",
        f"DOT_BRIDGE=http://host.docker.internal:{sbx.PORT}",
        "-e",
        "DOT_RESUME=1",
        "-e",
        "TMUX_PANE=%9",
        "my-proj",
        str(export.guest_launch(running)),
        "claude",
        "claude",
        "--permission-mode",
        "bypassPermissions",
        "--name",
        "My.Proj/feat",
        "--verbose",
    ]
    assert state.pane("%9") == state.Pane("my-proj", "/tmp/tmux-1/default,7,0", os.getpid())


def test_agent_defaults_to_the_saved_harness_then_ai_tool(
    running: Path, proj: Path, execs: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AI_TOOL", "gra")
    monkeypatch.setenv("AI_TOOL_RESUME", "gra -c")
    argv = run_exec(["sb", "agent"])
    launcher = argv.index(str(export.guest_launch(running)))
    assert argv[launcher + 1 : launcher + 3] == ["grok", "grok"]
    assert "TMUX_PANE=%9" not in argv

    (proj / ".git/worktrees/amber/ai-launch").write_text("harness=opencode\nmodel=\neffort=\n")
    argv = run_exec(["sb", "agent"])
    assert argv[launcher + 1 : launcher + 3] == ["opencode", "opencode"]


def test_agent_refuses_an_unknown_harness_and_a_missing_sandbox(
    running: Path, fake_sbx: FakeSbx, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(cli, ["sb", "agent", "vim"]) == 64
    fake_sbx.sandboxes()
    assert run(cli, ["sb", "agent", "claude"]) == 1
    assert "dot sb up" in capsys.readouterr().err


def test_outside_the_project_the_session_starts_at_its_root(
    running: Path, proj: Path, execs: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(proj)
    argv = run_exec(["sb", "sh"])
    assert argv[argv.index("-w") + 1] == str(proj)
    assert argv[-3:] == ["shell", "bash", "-l"]


def test_exec_runs_a_command(running: Path, proj: Path, execs: None) -> None:
    argv = run_exec(["sb", "exec", "--", "git", "status", "--short"])
    assert argv[argv.index("my-proj") + 2 :] == ["shell", "git", "status", "--short"]
    assert "-it" not in argv
    assert run(cli, ["sb", "exec"]) == 64
