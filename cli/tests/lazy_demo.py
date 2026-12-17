from __future__ import annotations

import click

from dotcli.main import DotGroup


@click.group(cls=DotGroup)
def group() -> None:
    """Demo group."""


@group.command()
def hello() -> None:
    """Say hello."""
    click.echo("hello")
