"""Entry points: configure a harness, render whole homes, and the manifest's handlers."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path

from dotcli.ai import antigravity, claude, grok, opencode, topsoil
from dotcli.ai.mcp import generate as generate_mcp
from dotcli.ai.target import Target
from dotcli.core import paths, ui
from dotcli.core.changes import Changes
from dotcli.engine.model import Profile

INSTALLERS: dict[str, Callable[[Target], None]] = {
    "claude": claude.install,
    "grok": grok.install,
    "opencode": opencode.install,
    "antigravity": antigravity.install,
    "topsoil": topsoil.install,
}


def install(target: Target, harness: str) -> None:
    """Configure ``harness`` from ai/, unless the target leaves it out (so its config dir
    is never created where a profile must not have it)."""
    if not target.ai.is_dir():
        ui.warn("ai/ directory not found")
        return
    if harness in target.harnesses:
        INSTALLERS[harness](target)


def render_home(
    home: Path,
    harnesses: Iterable[str],
    *,
    root: Path | None = None,
    profile: Profile | None = None,
    mcp: bool = False,
    changes: Changes | None = None,
) -> Target:
    """Configure ``harnesses`` into ``home`` (any directory, such as a sandbox guest's
    home) from ``root``'s ai/, with MCP servers when ``mcp``. Returns the target, whose
    ``changes`` list what was written."""
    target = Target(
        root=root or paths.dotfiles_dir(),
        home=home,
        profile=profile,
        harnesses=tuple(harnesses),
        changes=changes or Changes(),
    )
    for h in target.harnesses:
        install(target, h)
    if mcp:
        generate_mcp(target)
    return target


def install_claude() -> None:
    install(Target.host(), "claude")


def install_grok() -> None:
    install(Target.host(), "grok")


def install_opencode() -> None:
    install(Target.host(), "opencode")


def install_antigravity() -> None:
    install(Target.host(), "antigravity")


def install_topsoil() -> None:
    install(Target.host(), "topsoil")


def generate_mcp_configs() -> None:
    generate_mcp(Target.host())
