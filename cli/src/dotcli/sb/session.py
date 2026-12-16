"""Sessions in a sandbox: an agent, a shell or a command, run through the guest's
``launch`` in the caller's folder (its workspace is mounted at the same path)."""

from __future__ import annotations

import os
import shlex
import sys
from collections.abc import Sequence
from pathlib import Path

from dotcli.ai import harness
from dotcli.core import fs
from dotcli.core.errors import USAGE, DotError
from dotcli.sb import config, export, sbx, state

SHELL = "shell"
"""What ``launch`` is told runs when it is not a harness; commits made there are signed
off as the bot's shell."""


def folder(cfg: config.Config, cwd: Path | None = None) -> Path:
    """The caller's folder when it is in the project, else the project root."""
    here = Path(os.path.realpath(cwd or Path.cwd()))
    root = Path(os.path.realpath(cfg.root))
    return here if here == root or root in here.parents else cfg.root


def default_harness(where: Path) -> str:
    """The worktree's saved harness, else AI_TOOL's."""
    from dotcli.ai import tool
    from dotcli.wt import launch

    saved = launch.read(where)
    if saved and saved.harness:
        return saved.harness
    found = harness.of_command(tool.current()[0])
    if found is None:
        raise DotError("cannot tell which harness AI_TOOL runs; name one", USAGE)
    return found


def harness_command(name: str, where: Path) -> list[str]:
    """The harness's command line, as a worktree window would start it on the host."""
    from dotcli.wt import launch

    return shlex.split(launch.build(harness.cli(name)[0], where, prompt=False))


def _env_file(name: str, token: str) -> Path:
    file = state.sandbox_dir(name) / "env"
    fs.atomic_write(file, f"DOT_BRIDGE_TOKEN={token}\n", mode=0o600)
    return file


def run(cfg: config.Config, tool: str, command: Sequence[str], *, resume: bool = False) -> None:
    """Replace this process with ``sbx exec`` of ``command`` in the sandbox. The process
    stays the one tmux started in the pane, so registering the pane to it lasts exactly
    as long as the session."""
    if sbx.status(cfg.name) is None:
        raise DotError(f"{cfg.name} has no sandbox yet; run dot sb up")
    out = export.refresh()
    token = state.ensure(cfg.name, cfg.root)
    env = {"DOT_BRIDGE": f"http://host.docker.internal:{sbx.bridge_port()}"}
    if resume:
        env["DOT_RESUME"] = "1"
    pane, tmux = os.environ.get("TMUX_PANE"), os.environ.get("TMUX")
    if pane and tmux:
        env["TMUX_PANE"] = pane
        state.register_pane(pane, cfg.name, tmux=tmux, pid=os.getpid())
    argv = sbx.exec_argv(
        cfg.name,
        [str(export.guest_launch(out)), tool, *command],
        cwd=folder(cfg),
        env=env,
        env_file=_env_file(cfg.name, token),
        tty=sys.stdin.isatty() and sys.stdout.isatty(),
    )
    sys.stdout.flush()
    sys.stderr.flush()
    os.execvp(argv[0], argv)
