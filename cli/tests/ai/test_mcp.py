from __future__ import annotations

import hashlib
import json
import stat
from pathlib import Path

import pytest

from dotcli.ai import mcp, opencode
from dotcli.core import op
from dotcli.engine import handlers
from tests.ai.conftest import ROSTER, MakeTarget, write
from tests.conftest import system_path
from tests.core.test_op import FAKE_OP

PROFILE = """\
name: custom
items: [claude, grok, opencode, antigravity]
mcp:
  enable: [context7, flux, github, docker]
  override:
    docker: {command: podman-mcp}
"""
PROFILE_MCP = {
    "enable": ["context7", "flux", "github", "docker"],
    "override": {"docker": {"command": "podman-mcp"}},
}
HARNESSES = ["claude", "grok", "opencode", "antigravity"]


def expected_hash(
    root: Path, profile_mcp: object, harnesses: list[str], env: Path | None = None
) -> str:
    roster = hashlib.sha256((root / "ai/mcp-servers.json.tpl").read_bytes()).hexdigest()
    env_line = f"{hashlib.sha256(env.read_bytes()).hexdigest()}  -\n" if env else "no-env-mcp\n"
    text = (
        f"{roster}  -\n{env_line}"
        + json.dumps(profile_mcp, sort_keys=True, separators=(",", ":"))
        + "\n"
        + "".join(f"{h}\n" for h in harnesses)
    )
    return hashlib.sha256(text.encode()).hexdigest()


@pytest.fixture
def no_op(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    empty = tmp_path / "nobin"
    empty.mkdir()
    monkeypatch.setenv("PATH", f"{empty}")
    op.reset()


@pytest.fixture
def fake_op(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    bin_dir = tmp_path / "opbin"
    bin_dir.mkdir()
    (bin_dir / "op").write_text(FAKE_OP)
    (bin_dir / "op").chmod(0o755)
    # No OpenCode service is running, so nothing reloads.
    (bin_dir / "opencode").write_text("#!/bin/sh\nexit 1\n")
    (bin_dir / "opencode").chmod(0o755)
    log = tmp_path / "op.log"
    log.touch()
    monkeypatch.setenv("PATH", system_path(bin_dir))
    monkeypatch.setenv("OP_LOG", str(log))
    monkeypatch.setenv("OP_SERVICE_ACCOUNT_TOKEN", "good")
    op.reset()
    return log


@pytest.fixture(autouse=True)
def isolate(home: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[str]:
    monkeypatch.setenv("DOT_AGENT_FILES", str(tmp_path / "agent-files"))
    monkeypatch.setattr(opencode, "_reload_pending", False)
    ran: list[str] = []
    monkeypatch.setattr(handlers, "run_once", ran.append)
    (home / ".config/opencode").mkdir(parents=True)
    return ran


def test_generate_writes_every_harness(
    root: Path, home: Path, fake_op: Path, make_target: MakeTarget, isolate: list[str]
) -> None:
    write(
        home / ".claude.json",
        json.dumps(
            {
                "numStartups": 3,
                "mcpServers": {"mine": {"command": "x"}, "docker": {"command": "old"}},
            }
        ),
    )
    write(home / ".config/opencode/opencode.json", json.dumps({"theme": "t", "mcp": {"old": 1}}))
    target = make_target(profile_text=PROFILE)
    mcp.generate(target)

    c7_args = ["-y", "@upstash/context7-mcp", "--api-key", "secret:vp/ctx/credential"]
    kube = f"{home}/.kube/config"
    github_headers = {"Authorization": "Bearer secret:vw/gh/credential"}

    claude = json.loads((home / ".claude.json").read_text())
    assert claude == {
        "numStartups": 3,
        "mcpServers": {
            "mine": {"command": "x"},
            "context7": {"type": "stdio", "command": "npx", "args": c7_args},
            "flux": {
                "type": "stdio",
                "command": "flux-operator-mcp",
                "args": ["serve"],
                "env": {"KUBECONFIG": kube},
            },
            "github": {
                "type": "http",
                "url": "https://api.example.com/mcp/",
                "headers": github_headers,
            },
            "docker": {"type": "stdio", "command": "podman-mcp"},
        },
    }
    assert list(claude["mcpServers"]) == ["mine", "context7", "flux", "github", "docker"]
    assert stat.S_IMODE((home / ".claude.json").stat().st_mode) == 0o600

    grok = (home / ".grok/config.toml").read_text()
    assert '[mcp_servers.docker]\ncommand = "podman-mcp"\nenabled = true\n' in grok
    assert 'env = { KUBECONFIG = "' + kube + '" }' in grok

    oc = json.loads((home / ".config/opencode/opencode.json").read_text())
    assert oc == {
        "theme": "t",
        "mcp": {
            "servers": {
                "context7": {"type": "local", "command": ["npx", *c7_args]},
                "flux": {
                    "type": "local",
                    "command": ["flux-operator-mcp", "serve"],
                    "environment": {"KUBECONFIG": kube},
                },
                "github": {
                    "type": "remote",
                    "url": "https://api.example.com/mcp/",
                    "headers": github_headers,
                    "oauth": False,
                },
                "docker": {"type": "local", "command": ["podman-mcp"]},
            }
        },
    }
    assert isolate == ["install_ai_opencode"]

    agy = json.loads((home / ".gemini/config/mcp_config.json").read_text())
    assert agy == {
        "mcpServers": {
            "context7": {"command": "npx", "args": c7_args},
            "flux": {
                "command": "flux-operator-mcp",
                "args": ["serve"],
                "env": {"KUBECONFIG": kube},
            },
            "github": {"url": "https://api.example.com/mcp/", "headers": github_headers},
            "docker": {"command": "podman-mcp"},
        }
    }

    cache = home / ".cache/dotfiles"
    for h in HARNESSES:
        assert (cache / f"{h}-mcp-servers").read_text() == "context7\ndocker\nflux\ngithub\n"
    assert (cache / "mcp-servers.hash").read_text() == expected_hash(root, PROFILE_MCP, HARNESSES)
    assert target.changes.entries == [
        "updated Claude MCP servers",
        "updated Grok Build CLI MCP servers",
        "updated OpenCode MCP servers",
        "updated Antigravity MCP servers",
    ]


def test_grok_build_desktop_app_gets_the_servers_when_it_has_a_cursor_home(
    home: Path, fake_op: Path, make_target: MakeTarget
) -> None:
    write(
        home / ".cursor/mcp.json",
        json.dumps({"mcpServers": {"mine": {"command": "x"}, "docker": {"command": "old"}}}),
    )
    target = make_target("grok", profile_text=PROFILE)
    mcp.generate(target)

    c7_args = ["-y", "@upstash/context7-mcp", "--api-key", "secret:vp/ctx/credential"]
    desktop = json.loads((home / ".cursor/mcp.json").read_text())
    assert desktop == {
        "mcpServers": {
            "mine": {"command": "x"},
            "context7": {"command": "npx", "args": c7_args},
            "flux": {
                "command": "flux-operator-mcp",
                "args": ["serve"],
                "env": {"KUBECONFIG": f"{home}/.kube/config"},
            },
            "github": {
                "url": "https://api.example.com/mcp/",
                "headers": {"Authorization": "Bearer secret:vw/gh/credential"},
            },
            "docker": {"command": "podman-mcp"},
        }
    }
    assert stat.S_IMODE((home / ".cursor/mcp.json").stat().st_mode) == 0o600
    cache = home / ".cache/dotfiles"
    assert (cache / "grok-desktop-mcp-servers").read_text() == "context7\ndocker\nflux\ngithub\n"
    assert target.changes.entries == [
        "updated Grok Build CLI MCP servers",
        "updated Grok Build desktop app MCP servers",
    ]


def test_grok_build_desktop_app_is_left_alone_without_a_cursor_home(
    home: Path, fake_op: Path, make_target: MakeTarget
) -> None:
    mcp.generate(make_target("grok", profile_text=PROFILE))
    assert not (home / ".cursor").exists()
    assert not (home / ".cache/dotfiles/grok-desktop-mcp-servers").exists()


def test_a_clobbered_grok_desktop_file_is_rewritten(
    home: Path, fake_op: Path, make_target: MakeTarget
) -> None:
    write(home / ".cursor/mcp.json", "{}")
    target = make_target("grok", profile_text=PROFILE)
    mcp.generate(target)
    write(home / ".cursor/mcp.json", json.dumps({"mcpServers": {}}))
    mcp.generate(target)
    assert "flux" in json.loads((home / ".cursor/mcp.json").read_text())["mcpServers"]


def test_a_grok_desktop_file_that_is_not_json_is_left_and_retried(
    home: Path, no_op: None, make_target: MakeTarget, capsys: pytest.CaptureFixture[str]
) -> None:
    write(home / ".cursor/mcp.json", "[not an object]")
    mcp.generate(make_target("grok", profile_text=PROFILE))
    assert "leaving Grok Build desktop app MCP unchanged" in capsys.readouterr().err
    assert (home / ".cursor/mcp.json").read_text() == "[not an object]"
    assert not (home / ".cache/dotfiles/mcp-servers.hash").exists()


def test_unchanged_inputs_skip_injection(
    home: Path, fake_op: Path, make_target: MakeTarget, capsys: pytest.CaptureFixture[str]
) -> None:
    write(home / ".config/opencode/opencode.json", "{}")
    target = make_target(profile_text=PROFILE)
    mcp.generate(target)
    calls = fake_op.read_text()
    entries = list(target.changes.entries)
    mcp.generate(target)
    assert "MCP config unchanged" in capsys.readouterr().err
    assert fake_op.read_text() == calls
    assert target.changes.entries == entries

    mcp.generate(target, force=True)
    assert fake_op.read_text() != calls
    assert target.changes.entries == entries


def test_a_server_removed_by_hand_is_restored(
    home: Path, fake_op: Path, make_target: MakeTarget
) -> None:
    target = make_target(profile_text=PROFILE)
    mcp.generate(target)
    data = json.loads((home / ".claude.json").read_text())
    del data["mcpServers"]["flux"]
    write(home / ".claude.json", json.dumps(data))
    mcp.generate(target)
    assert "flux" in json.loads((home / ".claude.json").read_text())["mcpServers"]


def test_without_op_secret_servers_are_skipped(
    root: Path, home: Path, no_op: None, make_target: MakeTarget, capsys: pytest.CaptureFixture[str]
) -> None:
    target = make_target("claude")
    mcp.generate(target)
    servers = json.loads((home / ".claude.json").read_text())["mcpServers"]
    assert servers == {"docker": {"type": "stdio", "command": "uvx", "args": ["mcp-server-docker"]}}
    err = capsys.readouterr().err
    assert "1Password CLI not installed" in err
    assert "Skipping MCP servers that need 1Password: context7" in err
    assert (home / ".cache/dotfiles/mcp-servers.hash").read_text() == expected_hash(
        root, {}, ["claude"]
    )


def test_a_failed_secret_drops_every_secret_server(
    home: Path, fake_op: Path, make_target: MakeTarget, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OP_INJECT_FAILS", "1")
    roster = dict(ROSTER)
    roster["broken"] = {"command": "b", "env": {"T": "op://vp/i/missing"}}
    write(make_target().ai / "mcp-servers.json.tpl", json.dumps(roster))
    target = make_target(
        "antigravity", profile_text="name: custom\nmcp:\n  enable: [context7, broken, docker]\n"
    )
    mcp.generate(target)
    servers = json.loads((home / ".gemini/config/mcp_config.json").read_text())["mcpServers"]
    assert list(servers) == ["docker"]


def test_unknown_profile_names_warn(
    home: Path, no_op: None, make_target: MakeTarget, capsys: pytest.CaptureFixture[str]
) -> None:
    target = make_target(
        "claude",
        profile_text=(
            "name: custom\nmcp:\n  enable: [docker, nope]\n  override:\n    zzz: {url: u}\n"
        ),
    )
    mcp.generate(target)
    assert "Profile MCP names not in the roster (ignored): nope, zzz" in capsys.readouterr().err


def test_env_overlay_merges_onto_the_roster(
    root: Path,
    home: Path,
    tmp_path: Path,
    no_op: None,
    make_target: MakeTarget,
    capsys: pytest.CaptureFixture[str],
) -> None:
    envs = tmp_path / "agent-files/env/work"
    write(envs / "AGENTS.md", "")
    overlay = write(
        envs / "mcp.json",
        json.dumps(
            {
                "flux": {"env": {"EXTRA": "1"}, "args": ["serve", "--ro"], "description": "x"},
                "ghost": {"command": "g"},
            }
        ),
    )
    (home / ".claude").mkdir()
    (home / ".claude/CLAUDE.md").symlink_to(envs / "AGENTS.md")
    target = make_target("antigravity", profile_text="name: custom\nmcp:\n  enable: [flux]\n")
    mcp.generate(target)
    servers = json.loads((home / ".gemini/config/mcp_config.json").read_text())["mcpServers"]
    assert servers == {
        "flux": {
            "command": "flux-operator-mcp",
            "args": ["serve", "--ro"],
            "env": {"KUBECONFIG": f"{home}/.kube/config", "EXTRA": "1"},
        }
    }
    assert "Env MCP overlay names not in the roster (ignored): ghost" in capsys.readouterr().err
    assert (home / ".cache/dotfiles/mcp-servers.hash").read_text() == expected_hash(
        root, {"enable": ["flux"]}, ["antigravity"], overlay
    )


@pytest.mark.parametrize("overlay", [["flux"], {"flux": "off"}])
def test_an_env_overlay_that_is_not_objects_leaves_configs_unchanged(
    home: Path,
    tmp_path: Path,
    no_op: None,
    make_target: MakeTarget,
    capsys: pytest.CaptureFixture[str],
    overlay: object,
) -> None:
    envs = tmp_path / "agent-files/env/work"
    write(envs / "AGENTS.md", "")
    env_mcp = write(envs / "mcp.json", json.dumps(overlay))
    (home / ".claude").mkdir()
    (home / ".claude/CLAUDE.md").symlink_to(envs / "AGENTS.md")
    mcp.generate(make_target("antigravity", profile_text="name: custom\nmcp:\n  enable: [flux]\n"))
    assert f"Could not merge {env_mcp} — leaving MCP configs unchanged" in capsys.readouterr().err
    assert not (home / ".gemini/config/mcp_config.json").exists()
    assert not (home / ".cache/dotfiles/mcp-servers.hash").exists()


def test_a_harness_that_fails_is_retried_next_run(
    home: Path, no_op: None, make_target: MakeTarget, capsys: pytest.CaptureFixture[str]
) -> None:
    write(home / ".claude.json", "[not an object]")
    target = make_target("claude", "antigravity")
    mcp.generate(target)
    assert "leaving Claude MCP unchanged" in capsys.readouterr().err
    assert not (home / ".cache/dotfiles/mcp-servers.hash").exists()
    assert (home / ".gemini/config/mcp_config.json").is_file()


def test_unstowed_opencode_and_no_harness(
    home: Path, no_op: None, make_target: MakeTarget, capsys: pytest.CaptureFixture[str]
) -> None:
    (home / ".config/opencode").rmdir()
    mcp.generate(make_target("opencode"))
    err = capsys.readouterr().err
    assert "not stowed yet — skipping OpenCode MCP" in err
    assert "No AI harness enabled — skipping MCP config" in err
    assert not (home / ".cache").exists()


def test_opencode_config_is_seeded_from_its_template(
    home: Path, no_op: None, make_target: MakeTarget
) -> None:
    write(home / ".config/opencode/opencode.json.tpl", json.dumps({"$schema": "s"}))
    mcp.generate(make_target("opencode"))
    oc = json.loads((home / ".config/opencode/opencode.json").read_text())
    assert oc["$schema"] == "s" and list(oc["mcp"]["servers"]) == ["docker"]


def test_topsoil_mcp_json_keeps_builtins_and_drops_removed_roster_entries(
    home: Path, no_op: None, make_target: MakeTarget, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg = home / ".topsoil/mcp.json"
    write(cfg, json.dumps({"mcpServers": {"onedrive": {"command": "builtin"}}}))
    mcp.generate(
        make_target("topsoil", profile_text="name: custom\nmcp:\n  enable: [docker, flux]\n")
    )
    data = json.loads(cfg.read_text())
    assert data["mcpServers"]["onedrive"] == {"command": "builtin"}
    assert data["mcpServers"]["docker"] == {
        "type": "stdio",
        "command": "uvx",
        "args": ["mcp-server-docker"],
    }
    assert data["mcpServers"]["flux"]["command"] == "flux-operator-mcp"
    assert data["mcpServers"]["flux"]["type"] == "stdio"
    assert stat.S_IMODE(cfg.stat().st_mode) == 0o600

    mcp.generate(make_target("topsoil", profile_text="name: custom\nmcp:\n  enable: [docker]\n"))
    servers = json.loads(cfg.read_text())["mcpServers"]
    assert "flux" not in servers
    assert servers["docker"]["command"] == "uvx"
    assert servers["onedrive"] == {"command": "builtin"}

    before = cfg.read_text()
    mcp.generate(make_target("topsoil", profile_text="name: custom\nmcp:\n  enable: [docker]\n"))
    assert "MCP config unchanged" in capsys.readouterr().err
    assert cfg.read_text() == before
