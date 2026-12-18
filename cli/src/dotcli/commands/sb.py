"""``dot sb``: this project's sandbox on Docker Sandboxes (sbx)."""

from __future__ import annotations

import os
import shlex
from typing import TYPE_CHECKING

import click

from dotcli.core.errors import USAGE, DotError, Exit
from dotcli.main import DotGroup

if TYPE_CHECKING:
    from dotcli.projects.project import Project
    from dotcli.sb.config import Config

_ARGS = {"ignore_unknown_options": True, "allow_interspersed_args": False}


@click.group(cls=DotGroup)
def group() -> None:
    """Run this project's agents in a sandbox: a microVM with the project mounted at the
    same path, its own Docker, and only the hosts its config allows.

    The sandbox is made from three sbx environment files merged in order: the dotfiles'
    sbx/defaults.sbxenv.yaml, agent-files/sandbox/defaults.sbxenv.yaml (yours, optional)
    and agent-files/projects/<name>/sandbox/sbxenv.yaml (dot sb init writes it). Agents
    reach dot and tmux on the host only through the bridge (dot sb bridge), which runs
    the few commands a sandbox may. See docs/sandbox.md.
    """


def _config() -> Config:
    from dotcli.projects.project import Project
    from dotcli.sb import config

    return config.require(Project.detect())


def _confirm(question: str, yes: bool, flag: str) -> None:
    from dotcli.core import ui

    if yes:
        return
    if not ui.interactive():
        raise DotError(f"{question} Pass {flag} to do it without a terminal.", USAGE)
    if not ui.confirm(question):
        raise Exit(1)


@group.command()
def init() -> None:
    """Write a starter sandbox config into the project's private home.

    It goes to agent-files/projects/<name>/sandbox/ (sbxenv.yaml and kit/) and is
    committed in agent-files, never pushed. Exits 1 when the project already has one.
    """
    from dotcli.core import ui
    from dotcli.projects.project import Project

    _write_config(Project.detect(), push=False)
    ui.info("Edit it (dot sb edit), then dot sb up")


def _write_config(project: Project, *, push: bool) -> None:
    """The starter config, committed in agent-files in place of a decline."""
    from dotcli.core import agentfiles, paths, ui
    from dotcli.sb import config, state

    root = agentfiles.ensure()
    target = config.project_file(project).parent
    declined = config.declined_file(project)
    if target.exists() and any(p != declined for p in target.iterdir()):
        raise DotError(f"{project.name} already has a sandbox config in {target}")
    declined.unlink(missing_ok=True)
    template = paths.dotfiles_dir() / "sbx/template"
    words = {
        "__NAME__": project.name,
        "__DOT__": str(paths.PRODUCTION / "bin/dot"),
        "__DOTFILES__": str(paths.PRODUCTION),
    }
    for source in sorted(template.rglob("*")):
        if not source.is_file():
            continue
        text = source.read_text()
        for word, value in words.items():
            text = text.replace(word, value)
        dest = target / source.relative_to(template)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text)
    ui.info(f"Created {target}")
    state.ensure(config.name_for(project.name), project.root)
    agentfiles.commit(
        root,
        f"projects/{project.name}/sandbox",
        f"feat({project.name}): add sandbox config",
        push=push,
    )


def _decline(project: Project) -> None:
    """Record in agent-files, pushed, that this project gets no sandbox and no offer."""
    from dotcli.core import agentfiles
    from dotcli.sb import config

    declined = config.declined_file(project)
    root = agentfiles.ensure()
    declined.parent.mkdir(parents=True, exist_ok=True)
    declined.write_text("no sandbox for this project; dot sb init overrides\n")
    agentfiles.commit(
        root,
        f"projects/{project.name}/sandbox",
        f"chore({project.name}): decline a sandbox",
        push=True,
    )


@group.command()
@click.option("--all", "everywhere", is_flag=True, help="Every project, not just this one.")
@click.option("-y", "--yes", is_flag=True, help="Do not ask first.")
def disable(everywhere: bool, yes: bool) -> None:
    """Keep this project's agents on the host, for good.

    Removes the project's sandbox and its config from agent-files and records a no, so
    nothing offers one again; dot sb init sets it up anew. With --all, no project's agents
    run in a sandbox and none is offered one, while configs and running sandboxes stay;
    dot sb enable undoes it. Both are committed and pushed in agent-files.
    """
    import shutil

    from dotcli.core import agentfiles
    from dotcli.projects.project import Project
    from dotcli.sb import config, export, sbx, state

    if everywhere:
        flag = config.off_everywhere_file()
        root = agentfiles.ensure()
        flag.parent.mkdir(parents=True, exist_ok=True)
        flag.write_text("sandboxes are off for every project; dot sb enable undoes it\n")
        agentfiles.commit(
            root, "sandbox/disabled", "chore: disable sandboxes everywhere", push=True
        )
        return
    project = Project.detect()
    cfg = config.load(project)
    if cfg is not None:
        _confirm(f"Remove {cfg.name} and its config? Its disk and installs are lost.", yes, "-y")
        if shutil.which("sbx") is not None and sbx.status(cfg.name) is not None:
            sbx.remove(cfg, export.root())
        state.forget(cfg.name)
        shutil.rmtree(config.project_file(project).parent)
    _decline(project)


@group.command()
def enable() -> None:
    """Undo dot sb disable --all: projects with a sandbox config use it again.

    A project turned off by dot sb disable has no config left; dot sb init sets it up.
    """
    from dotcli.core import agentfiles
    from dotcli.sb import config

    config.off_everywhere_file().unlink(missing_ok=True)
    agentfiles.commit(agentfiles.ensure(), "sandbox/disabled", "chore: enable sandboxes", push=True)


@group.command()
def offer() -> None:
    """Ask once whether to give this project a sandbox: yes writes the starter config,
    pushes agent-files and builds the sandbox; no is recorded in agent-files (pushed),
    and dot sb init still sets one up later.

    Asks only in a terminal, with sbx installed, in a project without a sandbox config
    or a recorded no. Exits 0 when the sandbox is built and running, 1 otherwise. A new
    project tmux session (prefix+C, tp) runs it.
    """
    import shutil

    from dotcli.core import ui
    from dotcli.projects.project import Project
    from dotcli.sb import config, lifecycle

    try:
        project = Project.detect()
    except DotError:
        raise Exit(1) from None
    if (
        config.project_file(project).is_file()
        or config.declined_file(project).is_file()
        or config.off_everywhere_file().is_file()
        or shutil.which("sbx") is None
        or not ui.interactive()
    ):
        raise Exit(1)
    if not ui.confirm(f"Set up a sandbox for {project.name}? No is remembered."):
        _decline(project)
        raise Exit(1)
    try:
        _write_config(project, push=True)
        lifecycle.up(config.require(project), yes=True)
    except DotError as err:
        ui.warn(err.message)
        ui.ask("Press Enter to go on without the sandbox (dot sb up retries) ")
        raise Exit(1) from None


@group.command()
def edit() -> None:
    """Open the project's sbxenv.yaml in $EDITOR (vim when unset)."""
    from dotcli.core import proc

    cfg = _config()
    editor = os.environ.get("EDITOR") or "vim"
    raise Exit(proc.run([*shlex.split(editor), cfg.files[-1]], check=False))


@group.command()
def plan() -> None:
    """Show what sbx would create from the merged config, without creating it."""
    from dotcli.sb import export, sbx

    cfg = _config()
    sbx.plan(cfg, export.refresh())


@group.command()
@click.option("-y", "--yes", is_flag=True, help="Create without showing the plan first.")
def up(yes: bool) -> None:
    """Create the sandbox, or start it; refresh the export, check the bridge, and start
    the bot's ssh-agent again when it is gone.

    Creating shows sbx's plan and asks first, unless -y.
    """
    from dotcli.core import ui
    from dotcli.sb import lifecycle

    cfg = _config()
    lifecycle.up(cfg, yes=yes)
    ui.info(f"{cfg.name} is up")


@group.command(context_settings=_ARGS)
@click.option("--tool", hidden=True, help="The command line a worktree window would run.")
@click.argument("name", required=False)
@click.argument("args", nargs=-1, type=click.UNPROCESSED)
def agent(tool: str | None, name: str | None, args: tuple[str, ...]) -> None:
    """Run an agent harness in the sandbox, in this folder.

    NAME is claude, grok, opencode or antigravity (or a shortcut such as cca); without
    it, the worktree's saved harness, else AI_TOOL's. ARGS after -- go to the harness.
    The folder's last conversation in the sandbox continues when there is one.
    """
    from dotcli.ai import harness
    from dotcli.sb import session

    cfg = _config()
    where = session.folder(cfg)
    if name == "--":
        name = None
    found = harness.normalize(name) if name else session.default_harness(where)
    if found is None:
        raise DotError(f"agent: unknown harness '{name}'", USAGE)
    extra = list(args[1:] if args[:1] == ("--",) else args)
    command = session.harness_command(found, where, tool)
    session.run(cfg, found, [*command, *extra], resume=True)


@group.command()
def sh() -> None:
    """Open a shell in the sandbox, in this folder."""
    from dotcli.sb import session

    session.run(_config(), session.SHELL, ["bash", "-l"])


@group.command("exec", context_settings=_ARGS)
@click.argument("command", nargs=-1, type=click.UNPROCESSED)
def exec_(command: tuple[str, ...]) -> None:
    """Run COMMAND in the sandbox, in this folder: dot sb exec -- <cmd> [args...]."""
    from dotcli.sb import session

    words = list(command[1:] if command[:1] == ("--",) else command)
    if not words:
        raise DotError("exec: name a command (dot sb exec -- <cmd> [args...])", USAGE)
    session.run(_config(), session.SHELL, words)


@group.command()
def stop() -> None:
    """Stop the sandbox; its disk and installs stay."""
    from dotcli.sb import sbx

    sbx.stop(_config().name)


@group.command()
def restart() -> None:
    """Stop and start the sandbox."""
    from dotcli.sb import lifecycle, sbx

    cfg = _config()
    sbx.stop(cfg.name)
    sbx.start(cfg.name, lifecycle.agent(cfg))


@group.command()
@click.option("-y", "--yes", is_flag=True, help="Do not ask first.")
def rebuild(yes: bool) -> None:
    """Remove the sandbox and create it again from the config (what config changes to
    kits, mounts, secrets and options need). Its own disk and installs are lost."""
    from dotcli.sb import lifecycle, sbx

    cfg = _config()
    _confirm(f"Rebuild {cfg.name}? Its disk and installs are lost.", yes, "-y")
    out = lifecycle.prepare(cfg)
    lifecycle.check_bridge_and_policy()
    if sbx.status(cfg.name) is not None:
        sbx.remove(cfg, out)
    lifecycle.create(cfg, out, yes=True)


@group.command()
@click.option("-y", "--yes", is_flag=True, help="Do not ask first.")
def rm(yes: bool) -> None:
    """Remove the sandbox, its disk and its secrets. The config stays."""
    from dotcli.sb import export, sbx, state

    cfg = _config()
    _confirm(f"Remove {cfg.name}? Its disk and installs are lost.", yes, "-y")
    sbx.remove(cfg, export.root())
    state.forget(cfg.name)


@group.command()
def status() -> None:
    """Show the sandbox, its project, its config files and whether the bridge answers."""
    from dotcli.core import ui
    from dotcli.sb import bridge, export, sbx

    cfg = _config()
    port = sbx.bridge_port()
    current = export.root() / "current/complete"
    rows = [
        ["sandbox", cfg.name],
        ["status", sbx.status(cfg.name) or "not created (dot sb up)"],
        ["project", str(cfg.root)],
        *(["config", str(f)] for f in cfg.files),
        ["export", current.read_text().strip()[:12] if current.is_file() else "none yet"],
        ["bridge", f"port {port}, " + ("answering" if bridge.healthy(port) else "not answering")],
    ]
    if cfg.disk:
        rows.append(["disk", cfg.disk])
    ui.out(ui.table(rows))


@group.command("ls")
def ls() -> None:
    """List every sbx sandbox, with the project of those dot made."""
    from dotcli.core import ui
    from dotcli.sb import sbx, state

    rows = [["NAME", "STATUS", "PROJECT"]]
    for row in sorted(sbx.listing(), key=lambda r: str(r.get("name"))):
        name = str(row.get("name"))
        project = state.root(name)
        rows.append([name, str(row.get("status") or "?"), str(project) if project else "-"])
    ui.out(ui.table(rows))


@group.command()
def policy() -> None:
    """List the hosts the sandbox was refused, most recent first: what to add to a kit's
    allow list."""
    from dotcli.core import ui
    from dotcli.sb import sbx

    found = sbx.refused(_config().name)
    if not found:
        ui.out("nothing refused")
        return
    rows = [["HOST", "COUNT", "LAST SEEN", "REASON"]]
    rows += [[r.host, str(r.count), r.last_seen, r.reason] for r in found]
    ui.out(ui.table(rows))


@group.group(cls=DotGroup)
def bridge() -> None:
    """The host side of sandboxed agents' dot and tmux calls (127.0.0.1 only).

    Each sandbox has its own token; a request runs only what that sandbox may: the hook
    tmux forms on its own pane, dot agent claim|title|header, dot agent send to sessions
    in the same sandbox, and dot project profile|default|dir and dot wt ls --json for
    its project.
    """


@bridge.command()
@click.option("--port", type=int, help="Port to listen on (default 47787, DOT_SB_BRIDGE_PORT).")
def serve(port: int | None) -> None:
    """Serve the bridge in the foreground (its service runs this)."""
    from dotcli.core import ui
    from dotcli.sb import bridge as server
    from dotcli.sb import sbx

    chosen = port or sbx.bridge_port()
    ui.info(f"dot sb bridge on 127.0.0.1:{chosen}")
    try:
        server.serve(chosen)
    except OSError as err:
        raise DotError(f"bridge: cannot listen on 127.0.0.1:{chosen}: {err}") from None
    except KeyboardInterrupt:
        pass


@bridge.command("status")
def bridge_status() -> None:
    """Exit 0 when the bridge answers, 1 when not."""
    from dotcli.core import ui
    from dotcli.sb import bridge as server
    from dotcli.sb import sbx

    port = sbx.bridge_port()
    if server.healthy(port):
        ui.out(f"answering on 127.0.0.1:{port}")
        return
    ui.out(f"not answering on 127.0.0.1:{port}")
    raise Exit(1)


@group.command(hidden=True)
@click.option("--account", required=True, help="Service account whose token reads it")
@click.argument("ref")
def secret(account: str, ref: str) -> None:
    """Print the 1Password value REF names, read with ACCOUNT's service-account token
    (~/.config/op/agent-service-accounts/ACCOUNT);
    what a sandbox's command: secrets run."""
    from dotcli.sb import secret as reader

    click.echo(reader.read(ref, account), nl=False)
