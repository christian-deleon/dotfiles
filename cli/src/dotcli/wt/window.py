"""A worktree's tmux window: agent on the left with a shell below it, nvim with LazyGit on
the right. Windows are found by the ``@ai_wt`` tag on their panes and filed under the
project's session."""

from __future__ import annotations

import os
import shlex
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from dotcli.ai import harness
from dotcli.core import git, paths, tmux, ui
from dotcli.core.errors import DotError
from dotcli.sb import config
from dotcli.wt import launch, roster, trust

PLACEHOLDER = "sleep 600"
"""Holds a new window until its agent pane is respawned; an interactive shell there would
probe the terminal and leak the replies into the agent's input."""
_EDITOR = 'nvim . -c "lua vim.schedule(function() Snacks.lazygit() end)"'
_EDITOR_DELAY = 2.5
"""The editor's terminal probes, started alongside the agent, leak replies into the
agent's input; it starts once the agent is up."""
_DEFAULT_SIZE = (220, 50)
_DRAIN = """
deadline=$((SECONDS + 1))
quiet=0
while (( SECONDS < deadline )); do
  if IFS= read -r -t 0.05 -n 1 _; then
    quiet=0
  else
    quiet=$((quiet + 1))
    (( quiet >= 5 )) && break
  fi
done
"""
"""Reads pending terminal replies for up to a second before the agent starts."""


def require() -> None:
    if not tmux.installed():
        raise DotError(
            "tmux is required for windows; dot wt new --no-window makes only the worktree"
        )


def inside() -> str | None:
    """The calling pane when this runs inside tmux."""
    pane = os.environ.get("TMUX_PANE")
    return pane if pane and os.environ.get("TMUX") else None


def session_name(root: Path) -> str:
    """The session a project's windows go in: the root folder's name without a leading
    dot, with ``.`` and ``:`` as ``_`` as tmux would turn them."""
    return root.name.removeprefix(".").replace(".", "_").replace(":", "_")


def project_session(folder: Path) -> str:
    """The session for the project ``folder`` is in, or for the folder itself."""
    try:
        return session_name(Path(os.path.realpath(git.common_dir(folder))).parent)
    except DotError:
        return session_name(folder)


def session_for(worktree: Path) -> str:
    """The calling client's session when it already sits in the project (opened under
    another name), else the project's own."""
    try:
        root = Path(os.path.realpath(git.common_dir(worktree))).parent
    except DotError:
        root = worktree.parent
    pane = inside()
    if pane:
        current = tmux.output("display-message", "-t", pane, "-p", "#{session_name}")
        cwd = tmux.output("display-message", "-t", pane, "-p", "#{pane_current_path}") or ""
        if current and (cwd == str(root) or cwd.startswith(f"{root}/")):
            return current
    return session_name(root)


def find(worktree: Path, branch: str | None, session: str) -> str | None:
    """The worktree's window: one with a pane tagged for it, else one that older versions
    named after the branch (a fixed name, automatic rename off), which then gets the tag.
    A found window follows the live branch name again."""
    window = roster.windows().get(str(worktree))
    if window is None and branch:
        listed = tmux.output(
            "list-windows",
            "-t",
            f"={session}",
            "-F",
            "#{window_id}\t#{window_name}\t#{automatic-rename}",
        )
        for line in (listed or "").split("\n"):
            wid, _, rest = line.partition("\t")
            name, _, auto = rest.rpartition("\t")
            if name == branch.replace("/", "-") and auto == "0":
                window = wid
                tmux.set_option(wid, "@ai_wt", str(worktree))
                break
    if window is None:
        return None
    tmux.unset_option(window, "automatic-rename")
    tmux.unset_option(window, "allow-rename")
    return window


def goto(session: str, window: str | None) -> None:
    if os.environ.get("TMUX"):
        tmux.run("switch-client", "-t", f"={session}")
        if window:
            tmux.run("select-window", "-t", window)
        return
    if window:
        tmux.run("select-window", "-t", window)
    subprocess.run(["tmux", "attach", "-t", f"={session}"], check=False)


def _geometry() -> tuple[int, int]:
    """The size of the client the window will be viewed at, less the status rows. Splits
    are fixed at creation, so a window built at tmux's 80x24 default and attached to a
    larger client would lose its proportions."""
    if os.environ.get("TMUX"):
        width = tmux.output("display-message", "-p", "#{client_width}") or ""
        height = tmux.output("display-message", "-p", "#{client_height}") or ""
        status = tmux.output("display-message", "-p", "#{status}") or ""
        lines = 0 if status == "off" else int(status) if status.isdigit() else 1
    else:
        try:
            fd = os.open("/dev/tty", os.O_RDONLY)
            try:
                size = os.get_terminal_size(fd)
                width, height = str(size.columns), str(size.lines)
            finally:
                os.close(fd)
        except OSError:
            width = height = ""
        lines = 1
    x = int(width) if width.isdigit() else _DEFAULT_SIZE[0]
    y = int(height) if height.isdigit() else _DEFAULT_SIZE[1]
    return x, y - lines


def _send_later(pane: str, delay: float, keys: str) -> None:
    """Type ``keys`` and Enter from the tmux server after ``delay``, outliving this run."""
    tmux.run("run-shell", "-b", f"sleep {delay}; tmux send-keys -t {pane} {shlex.quote(keys)} C-m")


def _scrub_replies(pane: str) -> None:
    """Grok takes terminal Device Attributes and cursor position replies as typed input
    and leaves them in its prompt (``0;2600;1c``, ``84;0;0c``, ``24;1R``). Clear the prompt
    only while that shows, for about ten seconds, since nvim and LazyGit keep probing."""
    script = f"""sleep 0.8
i=0
while [ "$i" -lt 16 ]; do
  if tmux capture-pane -t '{pane}' -p -J 2>/dev/null \\
      | tail -n 8 \\
      | grep -qE '0;2600;1c|84;0;0c|[0-9]+;[0-9]+([;0-9]*)[cRu]'; then
    tmux send-keys -t '{pane}' C-u
  fi
  i=$((i + 1))
  sleep 0.5
done
true"""
    tmux.run("run-shell", "-b", script)


def placed(tool: str, command: str, folder: Path, *, prompt: bool) -> str:
    """Where the agent runs: ``command`` (``tool`` built for the host) when the folder
    is not sandboxed or ``tool`` is no known harness; else ``dot sb agent``, which builds
    ``tool`` in the sandbox the same way."""
    binary = command.split(" ", 1)[0].rpartition("/")[2]
    name = harness.of_command(binary)
    if name is None or not config.sandboxed(folder):
        return command
    dot = shlex.quote(str(paths.dotfiles_dir() / "bin/dot"))
    line = f"{dot} sb agent --tool {shlex.quote(tool)} {name}"
    if prompt:
        line += f" -- {harness.prompt_arg(binary, launch.PROMPT_VAR)}"
    return line


def respawn_agent(
    pane: str, folder: Path, command: str, prompt: Path | None, *, binary: str | None = None
) -> None:
    """Replace the pane with the agent: under a bare bash, after a quiet period that drains
    pending terminal replies, dropping into an interactive shell when it exits. ``binary``
    is the harness when ``command`` runs it through something else (``dot sb agent``).
    Respawning the caller's own pane ends this process, so this is always the last step."""
    binary = binary or command.split(" ", 1)[0].rpartition("/")[2]
    mark_exited = ""
    if harness.process(binary):
        top = git.toplevel(folder) or folder
        tmux.set_option(pane, "@ai_tool", binary, scope="p")
        tmux.set_option(pane, "@ai_wt", str(top), scope="p")
        tmux.set_option(pane, "@ai_wt", str(top))
        tmux.set_option(pane, "@ai_state", "starting", scope="p")
        tmux.set_option(pane, "@ai_state_at", str(int(time.time())), scope="p")
        tmux.unset_option(pane, "@ai_session", scope="p")
        # So dot agent send never types a message into the shell left behind.
        mark_exited = (
            f"; tmux set-option -p -t {pane} @ai_state exited \\; "
            f"set-option -p -t {pane} @ai_state_at $(date +%s) 2>/dev/null"
        )
    filter_da = paths.dotfiles_dir() / "bin/tty-filter-da"
    if binary == "grok" and os.access(filter_da, os.X_OK):
        command = f"{filter_da} {command}"
    read_prompt = ""
    if prompt is not None:
        quoted = shlex.quote(str(prompt))
        read_prompt = f"{launch.PROMPT_VAR}=$(cat -- {quoted}); rm -f -- {quoted}; "
    inner = f'. "$HOME/.localrc" 2>/dev/null || true; {_DRAIN}{read_prompt}{command}'
    shell = os.environ.get("SHELL") or "bash"
    outer = (
        f"bash --noprofile --norc -c {shlex.quote(inner)}{mark_exited}; "
        f"exec {shlex.quote(shell)} -i"
    )
    if binary == "grok":
        # Its C-u would wipe text typed into any other prompt.
        _scrub_replies(pane)
    tmux.run("respawn-pane", "-k", "-t", pane, "-c", str(folder), outer, quiet=False)


def runs_agent(pane: str) -> bool:
    """A harness runs in the pane: laying it out would end it."""
    pid = tmux.output("display-message", "-p", "-t", pane, "#{pane_pid}")
    return bool(pid) and roster.runs_harness(pid or "")


def lay_out(pane: str, folder: Path, tool: str, prompt: Path | None, *, k9s: bool) -> None:
    """Split ``pane`` into the agent layout and start the agent in it, in the folder's
    sandbox when it has one; with ``k9s``, k9s below the editor."""
    built = launch.build(tool, folder, prompt=prompt is not None)
    command = placed(tool, built, folder, prompt=prompt is not None)
    trust.all_harnesses(folder)
    right = tmux.output(
        "split-window",
        "-d",
        "-h",
        "-l",
        "65%",
        "-t",
        pane,
        "-c",
        str(folder),
        "-P",
        "-F",
        "#{pane_id}",
    )
    tmux.run("split-window", "-d", "-v", "-l", "32%", "-t", pane, "-c", str(folder))
    if right and k9s:
        below = tmux.output(
            "split-window",
            "-d",
            "-v",
            "-l",
            "32%",
            "-t",
            right,
            "-c",
            str(folder),
            "-P",
            "-F",
            "#{pane_id}",
        )
        if below:
            _send_later(below, _EDITOR_DELAY, "k9s")
    tmux.run("select-pane", "-t", pane)
    if right:
        _send_later(right, _EDITOR_DELAY, _EDITOR)
    respawn_agent(pane, folder, command, prompt, binary=built.split(" ", 1)[0].rpartition("/")[2])


def caller_free(root: Path) -> bool:
    """The caller's window is a lone shell at the project root and the only window of its
    session: a new window beside it would leave an idle shell. Windows marked
    ``@wt_closing`` do not count: close --here leaves its spare shell in front while the
    old window lives on for a few seconds."""
    pane = inside()
    if pane is None:
        return False
    cwd = tmux.output("display-message", "-p", "-t", pane, "#{pane_current_path}")
    if not cwd or os.path.realpath(cwd) != str(root):
        return False
    if tmux.output("display-message", "-p", "-t", pane, "#{window_panes}") != "1":
        return False
    session = tmux.output("display-message", "-p", "-t", pane, "#{session_id}")
    if not session:
        return False
    live = tmux.output("list-windows", "-t", session, "-F", "#{?@wt_closing,,x}")
    return (live or "").replace("\n", "") == "x" and not runs_agent(pane)


def _restore_title(target: str, worktree: Path) -> None:
    """Put back the ``dot agent title`` label saved for the worktree; tmux forgets window
    options on a restart."""
    file = git.worktree_file(worktree, "ai-title")
    if file and file.is_file() and file.stat().st_size:
        tmux.set_option(target, "@ai_title", file.read_text().removesuffix("\n"))


def write_prompt(text: str | None) -> Path | None:
    """A prompt file the agent pane's launcher reads once and deletes."""
    if not text:
        return None
    fd, name = tempfile.mkstemp(prefix="dot-prompt.")
    with os.fdopen(fd, "w") as handle:
        handle.write(text)
    return Path(name)


@dataclass(frozen=True)
class Opened:
    session: str
    window: str | None


def ensure(
    worktree: Path,
    prompt: str | None,
    *,
    ai_tool: tuple[str, str],
    here: bool = False,
) -> Opened:
    """Create the worktree's window and start its layout, unless it has one. With
    ``here``, the layout takes over the caller's window, which ends this process."""
    if not worktree.is_dir():
        raise DotError(f"{worktree.name} is gone ({worktree}); git worktree prune drops it")
    branch = git.branch(worktree)
    label = branch or worktree.name
    session = session_for(worktree)
    window = find(worktree, branch, session)
    if window:
        if prompt:
            ui.warn(f"{label} already has a window; the prompt was not sent")
        ui.out(f"  skip    {session}:{label} (already has a window)")
        return Opened(session, window)
    if config.sandboxed(worktree):
        # The sandbox keeps its own conversations; dot sb agent continues them there.
        tool = harness.auto(launch.chosen_tool(worktree, *ai_tool)[0])
    else:
        tool = launch.window_tool(worktree, *ai_tool)
    if launch.read(worktree) is None:
        found = harness.of_command(tool)
        if found:
            launch.save(worktree, found)
    if prompt and harness.of_command(tool) == "topsoil":
        ui.warn("Topsoil does not take an initial prompt in the TUI yet; the prompt was not sent")
        prompt = None
    pane_file = write_prompt(prompt)
    caller = inside()
    if here and caller:
        tmux.set_option(caller, "@ai_wt", str(worktree))
        tmux.unset_option(caller, "automatic-rename")
        _restore_title(caller, worktree)
        ui.out(f"  here    {session}:{label}  ({tool})")
        lay_out(caller, worktree, tool, pane_file, k9s=False)
        return Opened(session, None)
    x, y = _geometry()
    if not tmux.run("has-session", "-t", f"={session}"):
        pane = tmux.output(
            "new-session",
            "-d",
            "-s",
            session,
            "-c",
            str(worktree),
            "-x",
            str(x),
            "-y",
            str(y),
            "-P",
            "-F",
            "#{pane_id}",
            PLACEHOLDER,
        )
    else:
        # The trailing colon makes this a session target even when a window shares the
        # session's name; -d keeps the client where it is.
        pane = tmux.output(
            "new-window",
            "-d",
            "-t",
            f"={session}:",
            "-c",
            str(worktree),
            "-P",
            "-F",
            "#{pane_id}",
            PLACEHOLDER,
        )
        if pane:
            # resize-window sets the window's window-size to manual, which would pin it.
            tmux.run("resize-window", "-t", pane, "-x", str(x), "-y", str(y))
            tmux.unset_option(pane, "window-size")
    if not pane:
        if pane_file:
            pane_file.unlink(missing_ok=True)
        raise DotError(f"could not open a tmux window for {label}")
    tmux.set_option(pane, "@ai_wt", str(worktree))
    _restore_title(pane, worktree)
    window = tmux.output("display-message", "-p", "-t", pane, "#{window_id}")
    lay_out(pane, worktree, tool, pane_file, k9s=False)
    ui.out(f"  create  {session}:{label}  ({tool})")
    return Opened(session, window)


def report(worktree: Path, opened: Opened, *, switch: bool) -> None:
    if switch:
        goto(opened.session, opened.window)
    else:
        label = git.branch(worktree) or worktree.name
        ui.out(f"  ready   {opened.session}:{label}  (staying put)")
