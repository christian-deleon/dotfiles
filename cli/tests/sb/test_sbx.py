"""How dot calls sbx: the env file commands, the sandbox list, exec lines and policy."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from dotcli.core.errors import DotError
from dotcli.projects.project import Project
from dotcli.sb import config, sbx
from tests.sb.conftest import FakeSbx


@pytest.fixture
def cfg(proj: Path, configured: Path) -> config.Config:
    return config.require(Project.detect(proj / "main"))


def test_env_commands_name_the_sandbox_and_pass_root_export_and_port(
    cfg: config.Config, fake_sbx: FakeSbx, tmp_path: Path
) -> None:
    export = tmp_path / "export"
    sbx.plan(cfg, export)
    files = [str(f) for f in cfg.files]
    assert fake_sbx.argv() == [
        [
            "env",
            "plan",
            "--name",
            "my-proj",
            "--env-arg",
            f"root={cfg.root}",
            "--env-arg",
            f"export={export}",
            "--env-arg",
            "bridgePort=47787",
            *files,
        ]
    ]


def test_create_sets_the_disk_and_only_the_bot_agent(
    cfg: config.Config,
    fake_sbx: FakeSbx,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SSH_AUTH_SOCK", "/run/user/me/agent.sock")
    sbx.create(cfg, tmp_path / "export", yes=True, agent=None)
    sbx.create(cfg, tmp_path / "export", yes=False, agent=tmp_path / "bot.sock")
    first, second = fake_sbx.calls()
    assert first["argv"][:2] == ["env", "create"]
    assert "--force" in first["argv"]
    assert "--force" not in second["argv"]
    assert first["env"] == {"DOCKER_SANDBOXES_DOCKER_SIZE": "32g", "SSH_AUTH_SOCK": None}
    assert second["env"]["SSH_AUTH_SOCK"] == str(tmp_path / "bot.sock")


def test_remove_forces_and_keeps_shared_bindings(
    cfg: config.Config, fake_sbx: FakeSbx, tmp_path: Path
) -> None:
    sbx.remove(cfg, tmp_path / "export")
    argv = fake_sbx.argv()[0]
    assert argv[:3] == ["env", "rm", "--force"]
    assert "--prune-bindings" not in argv
    assert "--name" in argv


def test_a_failing_sbx_is_an_error(cfg: config.Config, fake_sbx: FakeSbx, tmp_path: Path) -> None:
    script = fake_sbx.folder / "sbx"
    script.write_text(script.read_text() + "sys.exit(3)\n")
    with pytest.raises(DotError, match="sbx env plan failed"):
        sbx.plan(cfg, tmp_path / "export")


def test_status_comes_from_the_list(fake_sbx: FakeSbx) -> None:
    fake_sbx.sandboxes(
        {"name": "my-proj", "status": "running"}, {"name": "other", "status": "stopped"}
    )
    assert sbx.status("my-proj") == "running"
    assert sbx.status("other") == "stopped"
    assert sbx.status("gone") is None
    assert [s["name"] for s in sbx.listing()] == ["my-proj", "other"]


def test_an_unreadable_list_is_an_error(fake_sbx: FakeSbx) -> None:
    fake_sbx.listing.write_text("not json")
    with pytest.raises(DotError, match="sbx ls"):
        sbx.listing()


def test_stop_and_start(fake_sbx: FakeSbx, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSH_AUTH_SOCK", "/run/user/me/ssh-agent.sock")
    sbx.stop("my-proj")
    sbx.start("my-proj", tmp_path / "bot.sock")
    sbx.start("my-proj", None)
    assert fake_sbx.argv() == [["stop", "my-proj"], *[["exec", "my-proj", "true"]] * 2]
    assert [c["env"]["SSH_AUTH_SOCK"] for c in fake_sbx.calls()[1:]] == [
        str(tmp_path / "bot.sock"),
        None,
    ]


def test_exec_line(tmp_path: Path) -> None:
    argv = sbx.exec_argv(
        "my-proj",
        ["/x/launch", "claude", "claude"],
        cwd=Path("/p/main"),
        env={"TMUX_PANE": "%3", "DOT_RESUME": "1"},
        env_file=tmp_path / "env",
        tty=True,
    )
    assert argv == [
        "sbx",
        "exec",
        "-it",
        "-w",
        "/p/main",
        "--env-file",
        str(tmp_path / "env"),
        "-e",
        "TMUX_PANE=%3",
        "-e",
        "DOT_RESUME=1",
        "my-proj",
        "/x/launch",
        "claude",
        "claude",
    ]
    plain = sbx.exec_argv("n", ["true"], cwd=Path("/p"), env={}, env_file=None, tty=False)
    assert plain == ["sbx", "exec", "-w", "/p", "n", "true"]


def test_policy_check(fake_sbx: FakeSbx) -> None:
    fake_sbx.reply("policy-check", json.dumps({"allowed": False, "reason": "default deny"}))
    assert sbx.policy_check() == (True, "the global policy denies unknown hosts (default deny)")
    fake_sbx.reply("policy-check", json.dumps({"allowed": True}))
    assert sbx.policy_check() == (False, "the global policy allows unknown hosts")
    fake_sbx.reply("policy-check", "")
    assert sbx.policy_check() == (False, "could not check the policy: Error: cannot reach sandboxd")
    assert fake_sbx.argv()[0] == ["policy", "check", "network", "--json", "dot-doctor.invalid"]


def test_refused_hosts_newest_first(fake_sbx: FakeSbx) -> None:
    fake_sbx.reply(
        "policy-log",
        json.dumps(
            {
                "allowed": [{"host": "ok.example"}],
                "blocked": [
                    {"host": "a.example:443", "count": 2, "last_seen": "2026-12-01T00:00:00Z"},
                    {"host": "b.example:443", "count": 1, "last_seen": "2026-12-02T00:00:00Z"},
                ],
            }
        ),
    )
    found = sbx.refused("my-proj")
    assert [r.host for r in found] == ["b.example:443", "a.example:443"]
    assert found[1].count == 2
    assert fake_sbx.argv()[0] == ["policy", "log", "my-proj", "--json"]
