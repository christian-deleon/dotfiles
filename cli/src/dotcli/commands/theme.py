"""``dot theme``: the Omarchy theme submodules under omarchy/.config/omarchy/themes."""

from __future__ import annotations

import click

from dotcli.core import paths, proc, ui
from dotcli.core.errors import FAILURE, DotError, Exit
from dotcli.main import DotGroup

THEMES = "omarchy/.config/omarchy/themes"


@click.group(cls=DotGroup, aliases={"up": "update", "ls": "list"})
def group() -> None:
    """Manage the Omarchy theme submodules."""


@group.command()
@click.argument("url")
def add(url: str) -> None:
    """Add the theme repository at URL as a submodule.

    The theme is named after the repository, without an omarchy- prefix or -theme
    suffix. Exits 1 when a theme of that name exists.
    """
    root = paths.dotfiles_dir()
    name = url.removesuffix(".git").rstrip("/").rsplit("/", 1)[-1]
    name = name.removeprefix("omarchy-").removesuffix("-theme")
    path = f"{THEMES}/{name}"
    if (root / path).is_dir():
        ui.warn(f"Theme '{name}' already exists at {path}")
        raise Exit(FAILURE)
    ui.info(f"Adding theme {name} from {url}")
    if proc.run(["git", "-C", root, "submodule", "add", url, path], check=False):
        raise DotError(f"Could not add {url}")
    ui.info(f"Theme {name} added to {path}")
    ui.info(f"Commit with: git add .gitmodules {path} && git commit -m 'Add {name} omarchy theme'")


@group.command()
def update() -> None:
    """Pull the latest commits for every initialized theme."""
    root = paths.dotfiles_dir()
    folder = root / THEMES
    if not folder.is_dir():
        raise DotError("No themes directory found")
    themes = [f"{THEMES}/{d.name}" for d in sorted(folder.iterdir()) if (d / ".git").exists()]
    if not themes:
        ui.warn("No themes installed yet")
        ui.info("Run dot self install to install themes interactively")
        return
    ui.info("Updating installed Omarchy themes...")
    cmd = ["git", "-C", root, "submodule", "update", "--remote", "--jobs", "4", "--", *themes]
    if proc.run(cmd, env={"GIT_TERMINAL_PROMPT": "0"}, check=False):
        raise DotError("Could not update theme submodules")
    ui.info(f"Updated {len(themes)} theme(s)")
    ui.info(
        f"Commit with: cd {root} && git add {THEMES} && "
        "git commit -m 'chore: update omarchy theme submodules'"
    )


@group.command("list")
def list_() -> None:
    """List the themes with their submodule URLs."""
    root = paths.dotfiles_dir()
    folder = root / THEMES
    if not folder.is_dir():
        raise DotError("No themes directory found")
    urls = proc.capture(
        [
            "git",
            "-C",
            root,
            "config",
            "--file",
            ".gitmodules",
            "--get-regexp",
            r"^submodule\..*\.url$",
        ],
        check=False,
    ).stdout
    by_key = dict(line.split(" ", 1) for line in urls.splitlines() if " " in line)
    ui.info("Installed Omarchy themes:")
    for theme in sorted(d for d in folder.iterdir() if d.is_dir()):
        url = by_key.get(f"submodule.{THEMES}/{theme.name}.url", "(unknown)")
        ui.out(f"  {theme.name:<16} {url}")
