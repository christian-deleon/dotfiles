"""``dot ai``: the AI harnesses' launch tool, MCP servers and per-env agent files."""

from __future__ import annotations

import click

from dotcli.core import ui
from dotcli.main import DotGroup


@click.group(cls=DotGroup)
def group() -> None:
    """Configure the AI harnesses: launch tool, MCP servers, env agent files."""


@group.command()
@click.argument("name", metavar="[TOOL]", required=False)
def tool(name: str | None) -> None:
    """Set the AI CLI that tav, wtc and wta launch (AI_TOOL in ~/.localrc).

    TOOL is cca, gra, oca, aga or toa (or claude, grok, opencode, antigravity, topsoil). Without it,
    pick from the harnesses the profile enables. Exits 64 for an unknown TOOL and 1 for
    one the active profile leaves out.
    """
    from dotcli.ai import tool as ai_tool
    from dotcli.ai.target import Target

    ai_tool.choose(Target.host(), name)


@group.command()
def mcp() -> None:
    """Regenerate every enabled harness's MCP servers, even when nothing changed."""
    from dotcli.ai import mcp as ai_mcp
    from dotcli.ai.target import Target

    ai_mcp.generate(Target.host(), force=True)


@group.group(cls=DotGroup)
def env() -> None:
    """Link a per-env AGENTS.md and skills from agent-files/env/ into every harness."""


@env.command("link")
@click.argument("name", required=False)
def env_link(name: str | None) -> None:
    """Link env NAME's AGENTS.md and skills into every enabled harness.

    A missing env is created, importing the first existing harness instructions file or
    scaffolding a stub, and committed in agent-files. Without NAME, re-link the current
    env. Exits 1 when nothing is linked yet or a target is a file dot does not manage.
    """
    from dotcli.ai import env as ai_env
    from dotcli.ai.target import Target

    ai_env.link(Target.host(), name)


@env.command("unlink")
def env_unlink() -> None:
    """Remove the managed instruction links and env skills."""
    from dotcli.ai import env as ai_env
    from dotcli.ai.target import Target

    ai_env.unlink(Target.host())


@env.command("list")
def env_list() -> None:
    """List the envs in agent-files, marking the one linked here."""
    from pathlib import Path

    from dotcli.ai import env as ai_env
    from dotcli.core import agentfiles

    agentfiles.ensure()
    ui.info("Available envs in agent-files:")
    current = ai_env.current_name(Path.home())
    names = ai_env.list_envs()
    for name in names:
        ui.out(f"  ✓ {name} (linked on this machine)" if name == current else f"    {name}")
    if not names:
        ui.out("  (none — run dot ai env link <name> to create one)")


@env.command("status")
def env_status() -> None:
    """Show what is linked into each harness's instructions file and skills."""
    from dotcli.ai import env as ai_env
    from dotcli.ai.target import Target

    for line in ai_env.status(Target.host()):
        ui.out(line)
