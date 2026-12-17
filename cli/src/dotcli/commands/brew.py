"""``dot brew``: Homebrew and the Brewfiles under brew/ (macOS)."""

from __future__ import annotations

import click

from dotcli.core import paths, proc, ui
from dotcli.core.errors import FAILURE, Exit
from dotcli.main import DotGroup


@click.group(cls=DotGroup)
def group() -> None:
    """Install Homebrew and its packages from brew/Brewfile-<profile>."""


def _brewfile(profile: str | None) -> str:
    """brew/Brewfile-PROFILE; without PROFILE, list the Brewfiles and exit 1."""
    folder = paths.dotfiles_dir() / "brew"
    if not profile:
        ui.info("Please specify a Brewfile profile.")
        for file in sorted(folder.glob("*Brewfile*")):
            ui.out(file.name)
        raise Exit(FAILURE)
    return f"--file={folder / f'Brewfile-{profile}'}"


@group.command()
def install() -> None:
    """Install Homebrew with its official script."""
    from dotcli.engine import pkg

    ui.info("Installing Homebrew...")
    if proc.run(
        ["/bin/bash", "-c", f'/bin/bash -c "$(curl -fsSL {pkg.HOMEBREW_INSTALLER})"'], check=False
    ):
        raise Exit(FAILURE)


@group.command()
@click.argument("profile", metavar="[P]", required=False)
def bundle(profile: str | None) -> None:
    """Install the packages in brew/Brewfile-P. Without P, list the Brewfiles."""
    file = _brewfile(profile)
    ui.info("Installing Homebrew packages using Brewfile profile...")
    if proc.run(["brew", "bundle", file], check=False):
        raise Exit(FAILURE)


@group.command()
@click.argument("profile", metavar="P", required=False)
def save(profile: str | None) -> None:
    """Dump the installed packages into brew/Brewfile-P."""
    file = _brewfile(profile)
    ui.info("Saving Homebrew packages to Brewfile profile...")
    if proc.run(["brew", "bundle", "dump", file, "--force"], check=False):
        raise Exit(FAILURE)
