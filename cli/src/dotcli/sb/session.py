"""Sessions in a sandbox: an agent, a shell or a command, run through the guest's
``launch`` in the caller's folder (its workspace is mounted at the same path)."""

from __future__ import annotations

import os
import shlex
import sys
from collections.abc import Sequence
from pathlib import Path

from dotcli.ai import harness
from dotcli.core import fs, ui
from dotcli.core.errors import USAGE, DotError
from dotcli.sb import config, export, lifecycle, sbx, secret, state

SHELL = "shell"
"""What ``launch`` is told runs when it is not a harness; commits made there are signed
off as the bot's shell."""


def folder(cfg: config.Config, cwd: Path | None = None) -> Path:
    """The caller's folder when it is in the project, else the project root."""
    here = Path(os.path.realpath(cwd or Path.cwd()))
    root = Path(os.path.realpath(cfg.root))
    return here if here == root or root in here.parents else cfg.root


def default_harness(where: Path) -> str:
    """The worktree's saved harness, else the project's, else AI_TOOL's."""
    from dotcli.ai import tool
    from dotcli.wt import launch

    saved = launch.read(where)
    if saved and saved.harness:
        return saved.harness
    found = harness.of_command(tool.current_for(where)[0])
    if found is None:
        raise DotError("cannot tell which harness AI_TOOL runs; name one", USAGE)
    return found


def harness_command(name: str, where: Path, tool: str | None = None) -> list[str]:
    """The harness's command line, as a worktree window would start it on the host:
    from ``tool`` (AI_TOOL or a window's -t, with its own arguments) when given, its
    first word swapped for the harness's alias, since the sandbox has none of the
    host's paths or wrappers."""
    from dotcli.wt import launch

    alias = harness.cli(name)[0]
    _, sep, rest = (tool or "").partition(" ")
    return shlex.split(launch.build(alias + sep + rest, where, prompt=False))


def _secret_lines(cfg: config.Config) -> str:
    """``NAME=value`` for the project's service account and each session secret, read
    fresh; one that cannot be read is left out with a warning, so the session starts."""
    values: dict[str, str] = {}
    if cfg.op_account is not None:
        try:
            values["OP_SERVICE_ACCOUNT_TOKEN"] = secret.token(cfg.op_account)
        except DotError as err:
            ui.warn(f"OP_SERVICE_ACCOUNT_TOKEN is not set in this session: {err}")
    for name, ref in cfg.session_secrets.items():
        try:
            values[name] = secret.read(ref, cfg.require_op_account())
        except DotError as err:
            ui.warn(f"{name} is not set in this session: {err}")
    for name, value in values.items():
        if "\n" in value or "\r" in value:
            raise DotError(f"{name} spans lines, which an env file cannot hold")
    return "".join(f"{name}={value}\n" for name, value in values.items())


def _env_file(cfg: config.Config, token: str) -> Path:
    """Written for each session, mode 600: it holds the session secrets' real values."""
    file = state.sandbox_dir(cfg.name) / "env"
    fs.atomic_write(file, f"DOT_BRIDGE_TOKEN={token}\n{_secret_lines(cfg)}", mode=0o600)
    return file


def run(cfg: config.Config, tool: str, command: Sequence[str], *, resume: bool = False) -> None:
    """Replace this process with ``sbx exec`` of ``command`` in the sandbox, creating the
    sandbox first when it does not exist (a window's prompt is in ``command``). The
    process stays the one tmux started in the pane, so registering the pane to it lasts
    exactly as long as the session."""
    if sbx.status(cfg.name) is None:
        ui.info(f"{cfg.name} has no sandbox yet; creating it (the first time takes minutes)")
        lifecycle.up(cfg, yes=True)
    out = export.refresh()
    token = state.ensure(cfg.name, cfg.root)
    for key, value in sbx.agent_env(lifecycle.agent(cfg)).items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value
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
        env_file=_env_file(cfg, token),
        tty=sys.stdin.isatty() and sys.stdout.isatty(),
    )
    sys.stdout.flush()
    sys.stderr.flush()
    os.execvp(argv[0], argv)
