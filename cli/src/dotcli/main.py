"""The ``dot`` entry point: the root group, its menus, and how results become exit codes."""

from __future__ import annotations

import importlib
import os
import sys
from collections.abc import Mapping, Sequence
from typing import Any

import click

from dotcli.core.errors import USAGE, DotError, Exit

CONTEXT = {"help_option_names": ["-h", "--help"], "max_content_width": 100}

# Groups load on first use, so a hook calling `dot agent title` never imports the installer.
GROUPS: dict[str, str] = {
    "agent": "dotcli.commands.agent:group",
    "ai": "dotcli.commands.ai:group",
    "brew": "dotcli.commands.brew:group",
    "project": "dotcli.commands.project:group",
    "recall": "dotcli.commands.recall:group",
    "sb": "dotcli.commands.sb:group",
    "self": "dotcli.commands.self_:group",
    "theme": "dotcli.commands.theme:group",
    "wt": "dotcli.commands.wt:group",
}


class DotGroup(click.Group):
    """A group whose subcommands can load on demand.

    Run bare, it shows its menu (see ``run``). ``lazy`` maps subcommand names to
    ``module:attribute`` paths imported on demand; ``aliases`` maps short names, left
    out of the menu, to subcommands.
    """

    def __init__(
        self,
        *args: Any,
        lazy: Mapping[str, str] | None = None,
        aliases: Mapping[str, str] | None = None,
        **kwargs: Any,
    ) -> None:
        kwargs.setdefault("context_settings", CONTEXT)
        super().__init__(*args, **kwargs)
        self._lazy = dict(lazy or {})
        self._aliases = dict(aliases or {})

    def list_commands(self, ctx: click.Context) -> list[str]:
        return sorted({*super().list_commands(ctx), *self._lazy})

    def get_command(self, ctx: click.Context, cmd_name: str) -> click.Command | None:
        cmd_name = self._aliases.get(cmd_name, cmd_name)
        if cmd_name in self._lazy and cmd_name not in self.commands:
            module, _, attr = self._lazy[cmd_name].partition(":")
            command = getattr(importlib.import_module(module), attr)
            self.add_command(command, cmd_name)
        return super().get_command(ctx, cmd_name)


@click.group(cls=DotGroup, lazy=GROUPS)
def cli() -> None:
    """Set up this machine, work in project worktrees and sandboxes, and coordinate agents.

    Run `dot <group>` to see a group's commands, and `--help` on any command.
    """


def run(root: click.Group, argv: Sequence[str]) -> int:
    """Run ``root`` on ``argv`` and turn every outcome into an exit code."""
    try:
        root.main(list(argv), prog_name="dot", standalone_mode=False)
    except DotError as err:
        print(f"dot: {err.message}", file=sys.stderr, flush=True)
        return err.code
    except Exit as done:
        return done.code
    except click.exceptions.NoArgsIsHelpError as menu:
        click.echo(menu.format_message())
        return 0
    except click.exceptions.UsageError as err:
        err.show()
        return USAGE
    except click.exceptions.Exit as done:
        return done.exit_code
    except click.exceptions.Abort:
        print("Aborted.", file=sys.stderr)
        return 130
    except click.ClickException as err:
        err.show()
        return err.exit_code
    return 0


BANNER = r"""
      _       _    __ _ _
   __| | ___ | |_ / _(_) | ___  ___
  / _` |/ _ \| __| |_| | |/ _ \/ __|
 | (_| | (_) | |_|  _| | |  __/\__ \
(_)__,_|\___/ \__|_| |_|_|\___||___/

by: @christian-deleon
"""


def main() -> None:
    argv = sys.argv[1:]
    # In a sandbox these act on the host (claims, tmux panes, the project's profile).
    if os.environ.get("DOT_BRIDGE"):
        from dotcli.core import paths
        from dotcli.sb import bridge

        if bridge.forwarded(argv):
            shim = paths.dotfiles_dir() / "sbx/guest/dot"
            os.execv(shim, [str(shim), *argv])
    if not argv:
        click.echo(BANNER)
    sys.exit(run(cli, argv))
