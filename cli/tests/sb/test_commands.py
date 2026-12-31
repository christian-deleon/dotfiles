"""dot sb against a fake sbx: the starter config, the sandbox's lifecycle, and the lines
that run agents, shells and commands in it."""

from __future__ import annotations

import io
import json
import os
import shutil
import stat
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from dotcli.core import paths, ui
from dotcli.core.errors import DotError
from dotcli.main import cli, run
from dotcli.sb import (
    botagent,
    bridge,
    config,
    export,
    lifecycle,
    netbird,
    sbx,
    secret,
    service,
    state,
)
from tests.git_fixtures import git
from tests.sb.conftest import FakeSbx


class Exec(Exception):
    def __init__(self, argv: list[str]) -> None:
        super().__init__(argv)
        self.argv = argv
        self.ssh_auth_sock = os.environ.get("SSH_AUTH_SOCK")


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
    return exec_of(args).argv


def exec_of(args: list[str]) -> Exec:
    with pytest.raises(Exec) as done:
        run(cli, args)
    return done.value


@pytest.fixture
def bot_agent(configured: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """A signing key in the project file and a fake bot ssh-agent: the keys it was asked
    to hold."""
    configured.write_text(
        configured.read_text().replace(
            "args:\n",
            "args:\n  opAccount:\n    default: personal\n  signingKey:\n    default: op://Agents/bot/key\n",
        )
    )
    asked: list[str] = []

    def ensure(key: str, account: str) -> Path:
        asked.append(f"{account}:{key}")
        return tmp_path / "bot.sock"

    monkeypatch.setattr(botagent, "ensure", ensure)
    monkeypatch.setenv("SSH_AUTH_SOCK", "/run/user/me/ssh-agent.sock")
    return asked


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
    assert config.sandboxed(proj / "amber")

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


# ─── offer ──────────────────────────────────────────────────────────────────


@pytest.fixture
def pushed_to(agent_files: Path, tmp_path: Path) -> Path:
    """agent-files with an origin it tracks; returns the origin."""
    remote = tmp_path / "agent-files-origin.git"
    git("init", "-q", "--bare", remote)
    git("remote", "add", "origin", remote, cwd=agent_files)
    git("push", "-q", "-u", "origin", "HEAD", cwd=agent_files)
    return remote


@pytest.fixture
def terminal(monkeypatch: pytest.MonkeyPatch) -> Callable[[str], None]:
    """A terminal on stdin; call it with what the user types."""
    monkeypatch.setattr(ui, "interactive", lambda: True)

    def answer(text: str) -> None:
        monkeypatch.setattr("sys.stdin", io.StringIO(text))

    return answer


def last_subject(repo: Path) -> str:
    return git("log", "-1", "--format=%s", cwd=repo).strip()


def test_offer_remembers_no_in_agent_files_and_pushes_it(
    proj: Path, pushed_to: Path, agent_files: Path, fake_sbx: FakeSbx,
    terminal: Callable[[str], None], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    monkeypatch.chdir(proj)
    terminal("n\n")
    assert run(cli, ["sb", "offer"]) == 1
    assert "Set up a sandbox for My.Proj?" in capsys.readouterr().err
    assert (agent_files / "projects/My.Proj/sandbox/declined").is_file()
    assert not (agent_files / "projects/My.Proj/sandbox/sbxenv.yaml").exists()
    assert last_subject(pushed_to) == "chore(My.Proj): decline a sandbox"
    assert git("status", "--porcelain", cwd=agent_files) == ""

    terminal("y\n")
    assert run(cli, ["sb", "offer"]) == 1
    assert "Set up a sandbox" not in capsys.readouterr().err
    assert fake_sbx.argv() == []


def test_offer_yes_writes_pushes_and_builds_the_sandbox(
    proj: Path, pushed_to: Path, agent_files: Path, fake_sbx: FakeSbx, exported: Path,
    bridge_up: list[int], terminal: Callable[[str], None], monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    monkeypatch.chdir(proj)
    fake_sbx.reply("policy-check", json.dumps({"allowed": False}))
    terminal("y\n")
    assert run(cli, ["sb", "offer"]) == 0
    assert (agent_files / "projects/My.Proj/sandbox/sbxenv.yaml").is_file()
    assert last_subject(pushed_to) == "feat(My.Proj): add sandbox config"
    creates = [a for a in fake_sbx.argv() if a[:2] == ["env", "create"]]
    assert len(creates) == 1


def test_offer_asks_nothing_when_it_cannot_or_need_not(
    proj: Path, agent_files: Path, configured: Path, fake_sbx: FakeSbx,
    terminal: Callable[[str], None], monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    terminal("y\n")
    monkeypatch.chdir(proj)
    assert run(cli, ["sb", "offer"]) == 1  # has a config

    configured.unlink()
    monkeypatch.setattr(ui, "interactive", lambda: False)
    assert run(cli, ["sb", "offer"]) == 1  # no terminal

    monkeypatch.setattr(ui, "interactive", lambda: True)
    real_which = shutil.which

    def which(cmd: str) -> str | None:
        return None if cmd == "sbx" else real_which(cmd)

    monkeypatch.setattr(shutil, "which", which)
    assert run(cli, ["sb", "offer"]) == 1  # no sbx

    monkeypatch.chdir(tmp_path)
    assert run(cli, ["sb", "offer"]) == 1  # no project
    assert "Set up a sandbox" not in capsys.readouterr().err
    assert not (agent_files / "projects/My.Proj/sandbox/declined").exists()


def test_offer_holds_a_failed_build_on_screen(
    proj: Path, agent_files: Path, fake_sbx: FakeSbx, exported: Path,
    terminal: Callable[[str], None], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    def broken(cfg: config.Config, *, yes: bool) -> None:
        raise DotError("sbx: create failed")

    monkeypatch.setattr(lifecycle, "up", broken)
    monkeypatch.chdir(proj)
    terminal("y\n\n")
    assert run(cli, ["sb", "offer"]) == 1
    err = capsys.readouterr().err
    assert "sbx: create failed" in err
    assert "Press Enter" in err
    assert sys.stdin.read() == ""


def test_init_after_declining_drops_the_decline(
    proj: Path, agent_files: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    declined = agent_files / "projects/My.Proj/sandbox/declined"
    declined.parent.mkdir(parents=True)
    declined.write_text("no\n")
    git("add", "-A", cwd=agent_files)
    git("commit", "-q", "-m", "decline", cwd=agent_files)
    monkeypatch.chdir(proj / "main")
    assert run(cli, ["sb", "init"]) == 0
    assert not declined.exists()
    assert (declined.parent / "sbxenv.yaml").is_file()
    assert git("status", "--porcelain", cwd=agent_files) == ""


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


def test_up_and_restart_hand_sbx_the_bots_agent_every_time(
    proj: Path, bot_agent: list[str], fake_sbx: FakeSbx, exported: Path, bridge_up: list[int],
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    monkeypatch.chdir(proj / "main")
    fake_sbx.reply("policy-check", json.dumps({"allowed": False}))
    fake_sbx.sandboxes({"name": "my-proj", "status": "running"})
    assert run(cli, ["sb", "up"]) == 0
    assert bot_agent == ["personal:op://Agents/bot/key"]
    fake_sbx.sandboxes({"name": "my-proj", "status": "stopped"})
    assert run(cli, ["sb", "up"]) == 0
    assert run(cli, ["sb", "restart"]) == 0
    starts = [c for c in fake_sbx.calls() if c["argv"][:1] == ["exec"]]
    assert [c["env"]["SSH_AUTH_SOCK"] for c in starts] == [str(tmp_path / "bot.sock")] * 2


def test_without_a_signing_key_sbx_gets_no_agent(
    proj: Path, configured: Path, fake_sbx: FakeSbx, exported: Path, bridge_up: list[int],
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    monkeypatch.chdir(proj / "main")
    monkeypatch.setenv("SSH_AUTH_SOCK", "/run/user/me/ssh-agent.sock")
    fake_sbx.reply("policy-check", json.dumps({"allowed": False}))
    fake_sbx.sandboxes({"name": "my-proj", "status": "stopped"})
    assert run(cli, ["sb", "up"]) == 0
    assert fake_sbx.calls()[-1]["env"]["SSH_AUTH_SOCK"] is None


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


@pytest.fixture
def secrets(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """1Password as a dict of "account:reference" to value; a missing one fails like op."""
    vault: dict[str, str] = {}

    def read(ref: str, account: str) -> str:
        if f"{account}:{ref}" not in vault:
            raise DotError(f"could not read {ref}: item not found")
        return vault[f"{account}:{ref}"]

    monkeypatch.setattr(secret, "read", read)
    return vault


def add_args(file: Path, **args: str) -> None:
    lines = "".join(f"  {k}:\n    default: {v}\n" for k, v in args.items())
    file.write_text(file.read_text().replace("args:\n", "args:\n" + lines))


def guest_calls(fake: FakeSbx) -> list[dict[str, Any]]:
    return [c for c in fake.calls() if c["argv"][:1] == ["exec"] and c["argv"][-1] != "true"]


def test_up_hands_a_new_sandbox_the_netbird_key_and_joins(
    proj: Path, configured: Path, fake_sbx: FakeSbx, exported: Path, bridge_up: list[int],
    secrets: dict[str, str], monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    add_args(configured, opAccount="personal", netbirdSetupKey="op://Agents/nb/credential")
    secrets["personal:op://Agents/nb/credential"] = "SETUP-KEY"
    monkeypatch.chdir(proj / "main")
    fake_sbx.reply("policy-check", json.dumps({"allowed": False}))
    fake_sbx.sandboxes({"name": "my-proj", "status": "running"})
    assert run(cli, ["sb", "up"]) == 0
    probe, store, join = guest_calls(fake_sbx)
    assert probe["argv"] == ["exec", "my-proj", "test", "-s", netbird.KEY]
    assert store["argv"][:3] == ["exec", "-i", "my-proj"]
    assert store["stdin"] == "SETUP-KEY"
    assert join["argv"] == ["exec", "my-proj", "sudo", netbird.JOIN]


def test_up_leaves_a_sandbox_that_has_the_key_alone(
    proj: Path, configured: Path, fake_sbx: FakeSbx, exported: Path, bridge_up: list[int],
    secrets: dict[str, str], monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    add_args(configured, opAccount="personal", netbirdSetupKey="op://Agents/nb/credential")
    monkeypatch.chdir(proj / "main")
    fake_sbx.reply("policy-check", json.dumps({"allowed": False}))
    fake_sbx.reply("has-setup-key", "")
    fake_sbx.sandboxes({"name": "my-proj", "status": "running"})
    assert run(cli, ["sb", "up"]) == 0
    assert [c["argv"][-3:] for c in guest_calls(fake_sbx)] == [["test", "-s", netbird.KEY]]


def test_up_warns_when_the_netbird_key_cannot_be_read(
    proj: Path, configured: Path, fake_sbx: FakeSbx, exported: Path, bridge_up: list[int],
    secrets: dict[str, str], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    add_args(configured, opAccount="personal", netbirdSetupKey="op://Agents/nb/credential")
    monkeypatch.chdir(proj / "main")
    fake_sbx.reply("policy-check", json.dumps({"allowed": False}))
    fake_sbx.sandboxes({"name": "my-proj", "status": "running"})
    assert run(cli, ["sb", "up"]) == 0
    assert "NetBird" in capsys.readouterr().err
    assert len(guest_calls(fake_sbx)) == 1


def test_up_without_a_netbird_key_runs_nothing_in_the_guest(
    proj: Path, configured: Path, fake_sbx: FakeSbx, exported: Path, bridge_up: list[int],
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    monkeypatch.chdir(proj / "main")
    fake_sbx.reply("policy-check", json.dumps({"allowed": False}))
    fake_sbx.sandboxes({"name": "my-proj", "status": "running"})
    assert run(cli, ["sb", "up"]) == 0
    assert guest_calls(fake_sbx) == []


def test_a_signing_key_needs_a_service_account(
    proj: Path, configured: Path, fake_sbx: FakeSbx, exported: Path, bridge_up: list[int],
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    add_args(configured, signingKey="op://Agents/bot/key")
    monkeypatch.chdir(proj / "main")
    fake_sbx.reply("policy-check", json.dumps({"allowed": False}))
    fake_sbx.sandboxes({"name": "my-proj", "status": "running"})
    assert run(cli, ["sb", "up"]) != 0
    assert "opAccount" in capsys.readouterr().err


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
    assert state.token("my-proj") is None
    assert state.pane("%1") is None


def test_disable_removes_the_sandbox_and_config_and_remembers_no(
    proj: Path, pushed_to: Path, configured: Path, agent_files: Path, fake_sbx: FakeSbx,
    exported: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    (configured.parent / "kit").mkdir()
    (configured.parent / "kit/kit.yaml").write_text("displayName: My.Proj\n")
    fake_sbx.sandboxes({"name": "my-proj", "status": "running"})
    state.ensure("my-proj", proj)
    monkeypatch.chdir(proj / "main")
    assert config.sandboxed(proj / "amber")

    assert run(cli, ["sb", "disable"]) == 64
    assert configured.is_file()

    assert run(cli, ["sb", "disable", "-y"]) == 0
    assert [a[:2] for a in fake_sbx.argv() if a[0] == "env"] == [["env", "rm"]]
    assert state.token("my-proj") is None
    home = agent_files / "projects/My.Proj/sandbox"
    assert sorted(p.name for p in home.iterdir()) == ["declined"]
    assert not config.sandboxed(proj / "amber")
    assert last_subject(pushed_to) == "chore(My.Proj): decline a sandbox"
    assert git("status", "--porcelain", cwd=agent_files) == ""


def test_disable_without_a_sandbox_only_remembers_no(
    proj: Path, pushed_to: Path, configured: Path, agent_files: Path, fake_sbx: FakeSbx,
    exported: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    monkeypatch.chdir(proj / "main")
    assert run(cli, ["sb", "disable", "-y"]) == 0
    assert not [a for a in fake_sbx.argv() if a[0] == "env"]
    assert not configured.exists()
    assert (configured.parent / "declined").is_file()


def test_disable_needs_no_config(
    proj: Path, pushed_to: Path, agent_files: Path, fake_sbx: FakeSbx,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    monkeypatch.chdir(proj / "main")
    assert run(cli, ["sb", "disable"]) == 0
    assert fake_sbx.argv() == []
    assert (agent_files / "projects/My.Proj/sandbox/declined").is_file()
    assert last_subject(pushed_to) == "chore(My.Proj): decline a sandbox"


def test_disable_all_keeps_every_project_on_the_host_until_enable(
    proj: Path, pushed_to: Path, configured: Path, agent_files: Path, fake_sbx: FakeSbx,
    terminal: Callable[[str], None], monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    flag = agent_files / "sandbox/disabled"
    (agent_files / "sandbox").mkdir()
    (agent_files / "sandbox/defaults.sbxenv.yaml").write_text("schemaVersion: '1'\n")
    monkeypatch.chdir(proj / "main")
    assert config.sandboxed(proj / "amber")

    assert run(cli, ["sb", "disable", "--all"]) == 0
    assert flag.is_file()
    assert configured.is_file()
    assert not config.sandboxed(proj / "amber")
    assert fake_sbx.argv() == []
    assert last_subject(pushed_to) == "chore: disable sandboxes everywhere"
    status = git("status", "--porcelain", cwd=agent_files)
    assert "?? sandbox/defaults.sbxenv.yaml" in status  # the commit took only the flag
    assert "sandbox/disabled" not in status

    configured.unlink()
    terminal("y\n")
    assert run(cli, ["sb", "offer"]) == 1
    assert not (configured.parent / "declined").exists()

    configured.write_text("args: {}\n")
    assert run(cli, ["sb", "enable"]) == 0
    assert not flag.exists()
    assert config.sandboxed(proj / "amber")
    assert last_subject(pushed_to) == "chore: enable sandboxes"
    assert run(cli, ["sb", "enable"]) == 0  # nothing to clear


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


def test_sessions_get_the_configured_secrets_in_their_env_file(
    running: Path, configured: Path, secrets: dict[str, str], execs: None,
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    add_args(
        configured,
        **{
            "opAccount": "personal",
            "secretEnv-GITEA_TOKEN": "op://Agents/gitea/credential",
            "secretEnv-NPM_TOKEN": "op://Agents/missing/credential",
        },
    )
    secrets["personal:op://Agents/gitea/credential"] = "gt_123"
    run_exec(["sb", "sh"])
    env_file = state.sandbox_dir("my-proj") / "env"
    token = state.token("my-proj")
    assert env_file.read_text() == f"DOT_BRIDGE_TOKEN={token}\nGITEA_TOKEN=gt_123\n"
    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600
    err = capsys.readouterr().err
    assert "NPM_TOKEN" in err and "OP_SERVICE_ACCOUNT_TOKEN" in err


def test_sessions_get_the_projects_service_account(
    running: Path, configured: Path, secrets: dict[str, str], execs: None
) -> None:
    add_args(configured, opAccount="work")
    tokens = Path.home() / ".config/op/agent-service-accounts"
    tokens.mkdir(parents=True)
    (tokens / "work").write_text("ops_work\n")
    run_exec(["sb", "sh"])
    env = (state.sandbox_dir("my-proj") / "env").read_text().splitlines()
    assert "OP_SERVICE_ACCOUNT_TOKEN=ops_work" in env


def test_a_secret_spanning_lines_is_refused(
    running: Path, configured: Path, secrets: dict[str, str], execs: None,
) -> None:  # fmt: skip
    add_args(configured, opAccount="personal", **{"secretEnv-KEY": "op://Agents/key/credential"})
    secrets["personal:op://Agents/key/credential"] = "line one\nline two"
    assert run(cli, ["sb", "sh"]) != 0
    assert not (state.sandbox_dir("my-proj") / "env").exists()


def test_agent_runs_a_windows_whole_tool(running: Path, execs: None) -> None:
    argv = run_exec(["sb", "agent", "--tool", "/opt/bin/claude --add-dir /x", "claude", "--", "go"])
    launcher = argv.index(str(export.guest_launch(running)))
    assert argv[launcher + 1 :] == [
        "claude",
        "claude",
        "--permission-mode",
        "bypassPermissions",
        "--add-dir",
        "/x",
        "--name",
        "My.Proj/feat",
        "go",
    ]


def test_agent_sessions_get_the_bots_agent_and_never_the_users(
    running: Path, bot_agent: list[str], execs: None, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    done = exec_of(["sb", "agent", "claude"])
    assert (bot_agent, done.ssh_auth_sock) == (
        ["personal:op://Agents/bot/key"],
        str(tmp_path / "bot.sock"),
    )
    assert exec_of(["sb", "sh"]).ssh_auth_sock == str(tmp_path / "bot.sock")


def test_a_shell_without_a_signing_key_gets_no_agent(
    running: Path, execs: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SSH_AUTH_SOCK", "/run/user/me/ssh-agent.sock")
    assert exec_of(["sb", "sh"]).ssh_auth_sock is None


def test_agent_brings_a_missing_sandbox_up_and_keeps_the_prompt(
    proj: Path, configured: Path, fake_sbx: FakeSbx, exported: Path, bridge_up: list[int],
    execs: None, monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    monkeypatch.chdir(proj / "amber")
    fake_sbx.reply("policy-check", json.dumps({"allowed": False}))
    argv = run_exec(["sb", "agent", "claude", "--", "fix the parser"])
    creates = [a for a in fake_sbx.argv() if a[:2] == ["env", "create"]]
    assert len(creates) == 1 and "--force" in creates[0]
    assert argv[-1] == "fix the parser"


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


def test_agent_uses_the_project_harness_when_the_worktree_has_none(
    running: Path,
    proj: Path,
    agent_files: Path,
    execs: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AI_TOOL", "gra")
    monkeypatch.setenv("AI_TOOL_RESUME", "gra -c")
    home = agent_files / "projects/My.Proj"
    home.mkdir(parents=True, exist_ok=True)
    (home / "harness").write_text("opencode\n")
    argv = run_exec(["sb", "agent"])
    launcher = argv.index(str(export.guest_launch(running)))
    assert argv[launcher + 1 : launcher + 3] == ["opencode", "opencode"]


def test_agent_refuses_an_unknown_harness(running: Path) -> None:
    assert run(cli, ["sb", "agent", "vim"]) == 64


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
