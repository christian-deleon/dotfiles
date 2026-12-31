"""What a worktree window launches: the harness, model and effort saved for the worktree
in ``ai-launch`` in its git dir, and the command line built from them."""

from __future__ import annotations

import json
import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from dotcli.ai import harness, history
from dotcli.core import git, paths
from dotcli.core.errors import DotError

PROMPT_VAR = "DOT_PROMPT"
"""The variable the pane's launcher reads the prompt file into."""


@dataclass(frozen=True)
class Launch:
    harness: str | None
    model: str | None
    effort: str | None


def read(worktree: Path) -> Launch | None:
    """The saved settings; None when the worktree has none."""
    file = git.worktree_file(worktree, "ai-launch")
    if file is None or not file.is_file():
        return None
    values: dict[str, str] = {}
    for line in file.read_text().splitlines():
        key, _, value = line.partition("=")
        values[key] = value
    return Launch(
        values.get("harness") or None,
        values.get("model") or None,
        values.get("effort") or None,
    )


def save(
    worktree: Path, name: str | None, model: str | None = None, effort: str | None = None
) -> None:
    """Save settings for later launches. An unset value keeps the saved one; another
    harness drops the saved model and effort, which belonged to the old one."""
    file = git.worktree_file(worktree, "ai-launch")
    if file is None:
        raise DotError(f"could not save launch settings in {worktree}")
    old = read(worktree) or Launch(None, None, None)
    if name and old.harness and name != old.harness:
        old = Launch(old.harness, None, None)
    file.write_text(
        f"harness={name or old.harness or ''}\n"
        f"model={model or old.model or ''}\n"
        f"effort={effort or old.effort or ''}\n"
    )


def job(name: str, harness_name: str) -> tuple[str | None, str | None]:
    """The model and effort ``ai/models.yaml`` (with the profile's ``models:``) gives job
    ``name`` on ``harness_name``. Antigravity's ``model`` is an agent tier, not an
    ``agy --model`` id: its optional ``cli_model`` is, and without one sessions start on
    the default model."""
    file = paths.state_dir() / "ai-models.json"
    try:
        table = cast(dict[str, Any], json.loads(file.read_text()))
    except FileNotFoundError:
        raise DotError(f"new: no job table at {file}; run dot self update") from None
    except ValueError as err:
        raise DotError(f"new: {file} is not valid JSON ({err}); run dot self update") from None
    if name not in table:
        raise DotError(f"new: unknown job '{name}' (jobs: {', '.join(sorted(table))})")
    jobs = cast(dict[str, Any], table[name] or {})
    entry = cast(dict[str, str], jobs.get(harness_name) or {})
    model = entry.get("cli_model") if harness_name == "antigravity" else entry.get("model")
    return model or None, entry.get("effort") or None


def session_name(folder: Path) -> str | None:
    """``<project>/<branch or folder>``, the name Claude sessions get so peers can address
    them; None outside a repository."""
    try:
        common = git.common_dir(folder)
    except DotError:
        return None
    return f"{common.parent.name}/{git.branch(folder) or folder.name}"


def build(tool: str, folder: Path, *, prompt: bool) -> str:
    """The command line that runs ``tool`` in ``folder``, skipping permission prompts and
    starting on the saved model and effort. With ``prompt``, it ends in the prompt
    variable the pane's launcher sets."""
    command = harness.expand(harness.auto(tool))
    words = command.split()
    binary = words[0].rpartition("/")[2] if words else ""
    current = harness.of_command(binary) or ""
    if binary == "grok" and "--trust" not in words:
        # Each worktree is a new Grok workspace, and its trust question would block an
        # unattended agent.
        command += " --trust"
    if binary == "claude" and "--name" not in words and "-n" not in words:
        name = session_name(folder)
        if name:
            command += f" --name {shlex.quote(name)}"
    saved = read(folder) if binary in ("claude", "grok", "agy", "topsoil") else None
    if saved:
        model, effort = saved.model, saved.effort
        if (saved.harness and saved.harness != current) or (
            not saved.harness and model and not harness.model_fits(model, current)
        ):
            model = effort = None
        for word in harness.model_args(binary, model, effort, words):
            command += f" {shlex.quote(word)}"
    # Topsoil treats a positional argument as a one-shot prompt and exits, so an
    # interactive launch must not receive one. Callers warn and drop the prompt.
    if prompt and binary != "topsoil":
        command += f" {harness.prompt_arg(binary, PROMPT_VAR)}"
    return command


def chosen_tool(worktree: Path, ai_tool: str, ai_resume: str) -> tuple[str, str]:
    """AI_TOOL and AI_TOOL_RESUME, or the saved harness's own pair when it is another."""
    saved = read(worktree)
    if saved and saved.harness and saved.harness != harness.of_command(ai_tool):
        return harness.cli(saved.harness)
    return ai_tool, ai_resume


def window_tool(worktree: Path, ai_tool: str, ai_resume: str) -> str:
    """The tool a worktree window runs on the host: the saved harness when there is one,
    continuing the folder's conversation when there is one to continue."""
    tool, resume = chosen_tool(worktree, ai_tool, ai_resume)
    name = harness.of_command(tool)
    if name in ("grok", "opencode"):
        session = (
            history.grok_resume_id(worktree)
            if name == "grok"
            else history.opencode_resume_id(worktree)
        )
        args = harness.resume_args(name, session) if session else None
        command = f"{tool} {' '.join(args)}" if args else tool
    elif name and history.has_history(name, worktree):
        command = resume
    else:
        command = tool
    return harness.auto(command)
