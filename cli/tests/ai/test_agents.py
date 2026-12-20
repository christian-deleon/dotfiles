from __future__ import annotations

import stat
from pathlib import Path

import pytest

from dotcli.ai import agents
from tests.ai.conftest import HOOKED, PLANNER, SCOUT, MakeTarget, write

MARK = "# Rendered by the dotfiles installer from ai/agents/"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (PLANNER, "plan"),
        ('---\nname: x\njob: "small"\n---\n', "small"),
        ("---\njob:   'a'\n---\n", "a"),
        ("---\njob: a\njob: b\n---\n", "a\nb"),
        ("---\nname: x\n---\njob: late\n", ""),
        ("job: plan\n", ""),
        ("", ""),
    ],
)
def test_job(text: str, expected: str) -> None:
    assert agents.job(text) == expected


def test_has_key() -> None:
    assert agents.has_key(HOOKED, ("tools", "hooks", "mode"))
    assert not agents.has_key(PLANNER, ())
    assert not agents.has_key("name: x\nhooks: y\n", ("hooks",))


def test_render_for_claude() -> None:
    assert agents.render(PLANNER, "planner.md", "opus", "xhigh", ()) == (
        "---\n"
        f"{MARK}planner.md; edit that file and ai/models.yaml, then run dot self update.\n"
        "name: planner\n"
        "description: Plans a change.\n"
        "disallowedTools: Write, Edit\n"
        "mode: subagent\n"
        'model: "opus"\n'
        'effort: "xhigh"\n'
        "---\n"
        "\n"
        "Plan it.\n"
        "\n"
        "---\n"
        "Keep going.\n"
    )


def test_render_for_antigravity_drops_claude_keys() -> None:
    drop = agents.drop_keys("antigravity")
    assert drop == ("tools", "hooks", "mode")
    assert agents.render(HOOKED, "hooked.md", "", "", drop) == (
        "---\n"
        f"{MARK}hooked.md; edit that file and ai/models.yaml, then run dot self update.\n"
        "name: hooked\n"
        "description: Has Claude hooks.\n"
        "mainAgent: false\n"
        "---\n"
        "\n"
        "Body.\n"
    )
    rendered = agents.render(SCOUT, "scout.md", "flash", "", drop)
    assert "tools:" not in rendered
    assert 'model: "flash"\nmainAgent' not in rendered
    assert rendered.endswith('mainAgent: false\nmodel: "flash"\n---\n\nSearch.\n')


def test_render_without_frontmatter_copies_the_text() -> None:
    assert agents.render("no front\nmatter", "x.md", "m", "e", ()) == "no front\nmatter\n"


def test_install_links_plain_agents_and_renders_job_agents(
    root: Path, home: Path, make_target: MakeTarget
) -> None:
    target = make_target()
    dest = home / ".claude" / "agents"
    agents.install(target, "claude", dest)
    assert sorted(p.name for p in dest.iterdir()) == [
        "hooked.md",
        "plain.md",
        "planner.md",
        "scout.md",
    ]
    assert str((dest / "plain.md").readlink()) == str(root / "ai" / "agents" / "plain.md")
    assert str((dest / "hooked.md").readlink()) == str(root / "ai" / "agents" / "hooked.md")
    planner = dest / "planner.md"
    assert not planner.is_symlink()
    assert 'model: "opus"\neffort: "xhigh"\n---' in planner.read_text()
    assert stat.S_IMODE(planner.stat().st_mode) == 0o644
    assert 'model: "sonnet"\neffort: "medium"\n' in (dest / "scout.md").read_text()
    assert target.changes.entries == [
        "linked 2 in ~/.claude/agents",
        "rendered 2 agents in ~/.claude/agents",
    ]
    agents.install(target, "claude", dest)
    assert len(target.changes.entries) == 2


def test_install_for_antigravity_renders_agents_with_dropped_keys(
    home: Path, make_target: MakeTarget
) -> None:
    target = make_target()
    dest = home / ".gemini" / "config" / "agents"
    agents.install(target, "antigravity", dest)
    assert (dest / "plain.md").is_symlink()
    hooked = (dest / "hooked.md").read_text()
    assert not (dest / "hooked.md").is_symlink()
    assert "hooks:" not in hooked and "model:" not in hooked
    planner = (dest / "planner.md").read_text()
    assert 'model: "pro"\n---' in planner
    assert "effort" not in planner


def test_install_for_grok_desktop_renders_unquoted_model_and_readonly(
    home: Path, make_target: MakeTarget
) -> None:
    target = make_target()
    dest = home / ".cursor" / "agents"
    agents.install(target, "grok-desktop", dest)
    assert (dest / "plain.md").is_symlink()
    planner = (dest / "planner.md").read_text()
    assert "readonly: true\nmodel: grok-4.7\n---" in planner
    assert "disallowedTools:" not in planner
    assert "mode:" not in planner
    assert "effort:" not in planner
    scout = (dest / "scout.md").read_text()
    assert "readonly: true\nmodel: grok-fast\n---" in scout
    assert "tools:" not in scout
    hooked = (dest / "hooked.md").read_text()
    assert "hooks:" not in hooked
    assert "readonly:" not in hooked


def test_install_replaces_and_removes_only_rendered_files(
    root: Path, home: Path, make_target: MakeTarget, capsys: pytest.CaptureFixture[str]
) -> None:
    target = make_target()
    dest = home / ".grok" / "agents"
    write(dest / "scout.md", "my own scout\n")
    write(dest / "old.md", f"---\n{MARK}old.md; edit…\n---\n")
    write(dest / "mine.md", "---\nname: mine\n---\n")
    agents.install(target, "grok", dest)
    assert not (dest / "old.md").exists()
    assert (dest / "mine.md").read_text() == "---\nname: mine\n---\n"
    assert (dest / "scout.md").read_text() == "my own scout\n"
    assert f"Path already exists, skipping: {dest / 'scout.md'}" in capsys.readouterr().err
    assert target.changes.entries[0] == "removed ~/.grok/agents/old.md"


def test_job_without_a_model_entry_inherits(
    root: Path, home: Path, make_target: MakeTarget, capsys: pytest.CaptureFixture[str]
) -> None:
    write(root / "ai" / "agents" / "odd.md", "---\nname: odd\njob: nojob\n---\nx\n")
    target = make_target()
    dest = home / ".claude" / "agents"
    agents.install(target, "claude", dest)
    assert "model:" not in (dest / "odd.md").read_text()
    assert "Agent odd: job 'nojob' has no claude entry" in capsys.readouterr().err


def test_unresolvable_models_keep_the_last_render(
    root: Path, home: Path, make_target: MakeTarget, capsys: pytest.CaptureFixture[str]
) -> None:
    target = make_target()
    dest = home / ".claude" / "agents"
    agents.install(target, "claude", dest)
    before = (dest / "planner.md").read_text()
    write(root / "ai" / "models.yaml", "plan: [broken\n")
    agents.install(target, "claude", dest)
    assert (dest / "planner.md").read_text() == before
    assert "Skipping job agents for claude" in capsys.readouterr().err
