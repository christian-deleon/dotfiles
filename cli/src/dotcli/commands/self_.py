"""``dot self``: install, update and inspect dot itself and this machine's setup."""

from __future__ import annotations

from importlib.metadata import version as package_version

import click

from dotcli.core import paths
from dotcli.main import DotGroup


@click.group(cls=DotGroup)
def group() -> None:
    """Install, update and inspect dot and this machine's setup."""


@group.command()
def version() -> None:
    """Print dot's version and the checkout it runs from."""
    click.echo(f"dot {package_version('dotcli')} ({paths.dotfiles_dir()})")
