from __future__ import annotations

import json
import stat
from pathlib import Path

import pytest

from dotcli.ai import opencode
from tests.ai.conftest import MakeTarget, write
from tests.conftest import system_path

TEMPLATE = {
    "$schema": "https://opencode.ai/config.json",
    "provider": {"amazon-bedrock": {"region": "us-east-1"}, "other": {"x": 1}},
    "plugins": ["p"],
    "instructions": ["old"],
}

FAKE_OPENCODE = """#!/bin/sh
printf '%s\\n' "$*" >> "$OC_LOG"
[ "$1 $2" = "service status" ] && exit "${OC_STATUS:-0}"
exit 0
"""


@pytest.fixture
def oc_dir(home: Path) -> Path:
    path = home / ".config/opencode"
    write(path / "opencode.json.tpl", json.dumps(TEMPLATE))
    return path


@pytest.fixture
def oc_log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    script = bin_dir / "opencode"
    script.write_text(FAKE_OPENCODE)
    script.chmod(0o755)
    log = tmp_path / "oc.log"
    log.touch()
    monkeypatch.setenv("PATH", system_path(bin_dir))
    monkeypatch.setenv("OC_LOG", str(log))
    monkeypatch.setattr(opencode, "_reload_pending", False)
    return log


def agent(description: str, prompt: str, **extra: object) -> dict[str, object]:
    base: dict[str, object] = {
        "description": description,
        "prompt": prompt,
        "mode": "subagent",
        "tools": {},
    }
    return base | extra


def test_config_without_bedrock_drops_the_provider_and_its_models(
    root: Path, oc_dir: Path, make_target: MakeTarget
) -> None:
    write(
        oc_dir / "opencode.json",
        json.dumps({"mcp": {"servers": {}}, "agent": {"stale": {}}, "theme": "t", "provider": {}}),
    )
    target = make_target("opencode")
    config = opencode.build_config(
        target,
        oc_dir,
        {
            "plan": {"opencode": {"model": "amazon-bedrock/o", "effort": "xhigh"}},
            "small": {"opencode": {"model": "other/s", "effort": "medium"}},
        },
    )
    rules = [str(root / "ai/rules/common/one.md"), str(root / "ai/rules/common/two.md")]
    assert config == {
        "$schema": "https://opencode.ai/config.json",
        "provider": {"other": {"x": 1}},
        "plugins": ["p"],
        "instructions": rules,
        "agent": {
            "hooked": agent("Has Claude hooks.", "\nBody."),
            "plain": agent("A helper with no job.", "\nHelp."),
            "planner": agent(
                "Plans a change.",
                "\nPlan it.\n\n---\nKeep going.",
                permission={"edit": "deny"},
            ),
            "scout": agent(
                "Searches.",
                "\nSearch.",
                tools={"read": True, "grep": True},
                model="other/s",
                variant="medium",
            ),
        },
        "mcp": {"servers": {}},
        "theme": "t",
    }
    assert list(config) == [
        "$schema",
        "provider",
        "plugins",
        "instructions",
        "agent",
        "mcp",
        "theme",
    ]
    assert list(config["agent"]) == ["hooked", "plain", "planner", "scout"]


def test_config_with_bedrock_keeps_job_models(
    home: Path, oc_dir: Path, make_target: MakeTarget
) -> None:
    write(home / ".localrc", "export BEDROCK_AWS_ACCOUNT_ID=123\n")
    target = make_target("opencode")
    config = opencode.build_config(
        target, oc_dir, {"plan": {"opencode": {"model": "amazon-bedrock/o", "effort": "xhigh"}}}
    )
    assert config["provider"] == TEMPLATE["provider"]
    planner = config["agent"]["planner"]
    assert planner["model"] == "amazon-bedrock/o" and planner["variant"] == "xhigh"


def test_config_without_a_models_table_leaves_job_agents_unpinned(
    oc_dir: Path, make_target: MakeTarget
) -> None:
    config = opencode.build_config(make_target("opencode"), oc_dir, None)
    assert "model" not in config["agent"]["scout"]


@pytest.mark.parametrize(
    ("frontmatter", "expected"),
    [
        ("model: openai/gpt-5", {"model": "openai/gpt-5"}),
        ("model: grok-4", {}),
        ("model: opus", {}),
        ("tools: [\"Read\", 'Bash']", {"tools": {"read": True, "bash": True}}),
        ("disallowedTools: NotebookEdit", {}),
        ("disallowedTools: Write", {"permission": {"edit": "deny"}}),
    ],
)
def test_agent_fields(
    root: Path, oc_dir: Path, make_target: MakeTarget, frontmatter: str, expected: dict[str, object]
) -> None:
    for f in (root / "ai/agents").iterdir():
        f.unlink()
    write(root / "ai/agents/x.md", f"---\nname: 'x'\n{frontmatter}\n---\nBody\n")
    config = opencode.build_config(make_target("opencode"), oc_dir, None)
    extra: dict[str, object] = {"tools": {}}
    assert config["agent"] == {"x": agent("", "Body", **(extra | expected))}


def test_agents_without_a_name_are_skipped(
    root: Path, oc_dir: Path, make_target: MakeTarget
) -> None:
    write(root / "ai/agents/anon.md", "---\ndescription: no name\n---\nx\n")
    config = opencode.build_config(make_target("opencode"), oc_dir, None)
    assert "anon" not in json.dumps(config["agent"])


def test_install_writes_the_config_and_reloads_once(
    root: Path, home: Path, oc_dir: Path, oc_log: Path, make_target: MakeTarget
) -> None:
    (oc_dir / "skills").symlink_to(home / ".grok/skills")
    write(oc_dir / "commands/keep.md", "")
    (oc_dir / "commands/old.md").symlink_to(root / "ai/commands/old.md")
    target = make_target("opencode")
    opencode.install(target)
    assert not (oc_dir / "skills").is_symlink()
    assert (oc_dir / "skills/alpha").is_symlink()
    assert sorted(p.name for p in (oc_dir / "commands").iterdir()) == ["keep.md"]
    config = oc_dir / "opencode.json"
    assert json.loads(config.read_text())["agent"]["planner"]["permission"] == {"edit": "deny"}
    assert config.read_text().endswith("}\n")
    assert stat.S_IMODE(config.stat().st_mode) == 0o600
    assert "updated ~/.config/opencode/opencode.json" in target.changes.entries
    assert oc_log.read_text().splitlines() == ["service status", "reload"]

    before = list(target.changes.entries)
    opencode.install(target)
    assert target.changes.entries == before
    assert oc_log.read_text().splitlines() == ["service status", "reload"]


def test_no_reload_without_a_running_service(
    oc_dir: Path, oc_log: Path, make_target: MakeTarget, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OC_STATUS", "1")
    opencode.install(make_target("opencode"))
    assert oc_log.read_text().splitlines() == ["service status"]


def test_install_skips_an_unstowed_config_dir(home: Path, make_target: MakeTarget) -> None:
    opencode.install(make_target("opencode"))
    assert not (home / ".config/opencode").exists()
