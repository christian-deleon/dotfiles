"""Subagents from ``ai/agents/*.md``: linked as they are, or rendered per harness.

An agent with a ``job:`` gets that job's model and effort for the harness, since each
harness names its models differently. Antigravity also gets one without the keys it
rejects. Rendered files carry a marker line so they can be replaced or removed later.
"""

from __future__ import annotations

import re
from pathlib import Path

from dotcli.ai import links, models
from dotcli.ai.target import Target
from dotcli.core import fs, ui

MARK = "# Rendered by the dotfiles installer from ai/agents/"

# Antigravity skips an agent whose tools: is Claude's comma string or whose hooks: is
# Claude's shape, and uses mainAgent: false instead of OpenCode's mode: subagent.
# Cursor's agent host (Grok Build desktop) reads unquoted model: and readonly: true, and
# narrows tools: by Cursor tool IDs (where Bash drops Shell), so its foreign keys drop too.
_DROP = {
    "antigravity": ("tools", "hooks", "mode"),
    "grok-desktop": (
        "tools",
        "hooks",
        "mode",
        "disallowedTools",
        "autoCompactWindow",
        "permission",
    ),
}
_MODEL_HARNESS = {"grok-desktop": "grok"}
_NO_EFFORT = frozenset(("antigravity", "grok-desktop"))
_WRITE_EDIT = re.compile(r"\b(Write|Edit)\b")


def _lines(text: str) -> list[str]:
    """Lines as ``while read -r line`` yields them, the last one even without a newline."""
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def _frontmatter(text: str) -> list[str]:
    lines = _lines(text)
    if not lines or lines[0] != "---":
        return []
    found: list[str] = []
    for line in lines[1:]:
        if line == "---":
            break
        found.append(line)
    return found


def job(text: str) -> str:
    """The frontmatter's ``job:`` value, quotes removed; several join with newlines."""
    values = [
        line.removeprefix("job:").lstrip().replace('"', "").replace("'", "")
        for line in _frontmatter(text)
        if line.startswith("job:")
    ]
    return "\n".join(values).rstrip("\n")


def drop_keys(harness: str) -> tuple[str, ...]:
    return _DROP.get(harness, ())


def has_key(text: str, keys: tuple[str, ...]) -> bool:
    return any(line.startswith(f"{k}:") for line in _frontmatter(text) for k in keys)


def _is_readonly(text: str) -> bool:
    front = _frontmatter(text)
    if any(line.startswith("disallowedTools:") and _WRITE_EDIT.search(line) for line in front):
        return True
    tools = [line.removeprefix("tools:") for line in front if line.startswith("tools:")]
    return bool(tools) and not any(_WRITE_EDIT.search(t) for t in tools)


def render(
    text: str,
    name: str,
    model: str,
    effort: str,
    drop: tuple[str, ...],
    *,
    main_agent_flag: bool = True,
    quote_model: bool = True,
    readonly: bool = False,
) -> str:
    """The agent with ``model`` and ``effort`` set (empty: inherit the session's) and
    without the top-level keys in ``drop`` and their blocks. A dropped ``mode: subagent``
    becomes ``mainAgent: false`` for Antigravity, keeping helpers out of its agent picker."""
    out: list[str] = []
    in_front = skip = subagent_only = False
    for n, line in enumerate(_lines(text), 1):
        if n == 1 and line == "---":
            out += [
                line,
                f"{MARK}{name}; edit that file and ai/models.yaml, then run dot self update.",
            ]
            in_front = True
            continue
        if in_front:
            if line == "---":
                if subagent_only and main_agent_flag:
                    out.append("mainAgent: false")
                if readonly:
                    out.append("readonly: true")
                if model:
                    out.append(f'model: "{model}"' if quote_model else f"model: {model}")
                if effort:
                    out.append(f'effort: "{effort}"')
                in_front = False
            else:
                if skip:
                    if line.startswith((" ", "\t", "- ")) or not line:
                        continue
                    skip = False
                if line.startswith(("job:", "model:", "effort:")):
                    continue
                for key in drop:
                    if line.startswith(f"{key}:"):
                        if key == "mode" and "subagent" in line:
                            subagent_only = True
                        skip = True
                if skip:
                    continue
        out.append(line)
    return "".join(f"{line}\n" for line in out)


def _rendered(path: Path) -> bool:
    """A file this module wrote: its second line is the marker."""
    if not path.is_file():
        return False
    lines = _read(path).split("\n", 2)
    return len(lines) > 1 and lines[1].startswith(MARK)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="surrogateescape")


def install(target: Target, harness: str, dest: Path) -> None:
    """Link plain agents into ``dest`` and render the rest for ``harness``.

    A rendered file is rewritten only when it changes, and kept as it is when the models
    table cannot be resolved.
    """
    src = target.ai / "agents"
    if not src.is_dir():
        return
    dest.mkdir(parents=True, exist_ok=True)
    drop = drop_keys(harness)

    plain: list[Path] = []
    jobs: list[tuple[Path, str]] = []
    for file in sorted(src.glob("*.md")):
        if not file.is_file() or file.name.startswith("."):
            continue
        text = _read(file)
        agent_job = job(text)
        if not agent_job and not has_key(text, drop):
            plain.append(file)
        else:
            jobs.append((file, agent_job))

    names = {file.name for file, _ in jobs}
    for file in links.visible(dest):
        if file.suffix != ".md" or file.is_symlink() or not file.is_file():
            continue
        if file.name not in names and _rendered(file):
            file.unlink()
            target.changes.note(f"removed {target.tilde(file)}")

    links.sync_links(target, dest, plain, "Path already exists, skipping")
    if not jobs:
        return

    table = models.table(target)
    if table is None:
        ui.warn(f"Skipping job agents for {harness} — keeping their last rendered files")
        return

    model_harness = _MODEL_HARNESS.get(harness, harness)
    rendered = 0
    for file, agent_job in jobs:
        out = dest / file.name
        if out.exists() and not out.is_symlink() and not _rendered(out):
            ui.warn(f"Path already exists, skipping: {out}")
            continue
        entry = table.get(agent_job, {}).get(model_harness)
        if entry is None and agent_job:
            ui.warn(
                f"Agent {file.stem}: job '{agent_job}' has no {model_harness} entry in "
                "ai/models.yaml — it inherits the session's model"
            )
        model = entry["model"] if entry else ""
        effort = entry.get("effort", "") if entry and harness not in _NO_EFFORT else ""
        raw = _read(file)
        text = render(
            raw,
            file.name,
            model,
            effort,
            drop,
            main_agent_flag=harness == "antigravity",
            quote_model=harness != "grok-desktop",
            readonly=harness == "grok-desktop" and _is_readonly(raw),
        )
        if out.is_file() and not out.is_symlink() and _read(out) == text:
            continue
        try:
            fs.atomic_write(out, text.encode("utf-8", "surrogateescape"), mode=0o644)
        except OSError:
            ui.warn(f"Could not render {out}")
            continue
        rendered += 1
    if rendered:
        target.changes.note(f"rendered {rendered} agents in {target.tilde(dest)}")
