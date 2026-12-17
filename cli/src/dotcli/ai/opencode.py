"""OpenCode: ~/.config/opencode skills and the agents and instructions in opencode.json.

~/.config/opencode is the stowed opencode package, so links land in its gitignored
skills/. OpenCode wants agents and rules as opencode.json keys, so those are generated.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, cast

from dotcli.ai import links, models
from dotcli.ai.target import Target
from dotcli.core import fs, jsonfile, localrc, proc, ui

type Json = dict[str, Any]

# Keys the template and generated agents own; a stale copy in the live file is dropped.
_MANAGED = (
    "agent",
    "command",
    "compaction",
    "instructions",
    "permissions",
    "plugins",
    "provider",
    "providers",
)
_QUOTED = re.compile(r'"(.*)"|\'(.*)\'')

_reload_pending = False
"""A writer changed opencode.json since the service last reloaded."""


def config_dir(target: Target) -> Path:
    return target.home / ".config" / "opencode"


def deep_merge(left: Json, right: Json) -> Json:
    """jq's ``*``: objects merge key by key, anything else takes the right value."""
    out = dict(left)
    for key, value in right.items():
        if isinstance(out.get(key), dict) and isinstance(value, dict):
            out[key] = deep_merge(cast(Json, out[key]), cast(Json, value))
        else:
            out[key] = value
    return out


def _unquote(value: str) -> str:
    return value[1:-1] if _QUOTED.fullmatch(value) else value


def _field(frontmatter: list[str], key: str) -> str:
    values = [line[len(key) + 1 :].lstrip() for line in frontmatter if line.startswith(f"{key}:")]
    return "\n".join(values).rstrip("\n")


def _split(lines: list[str]) -> tuple[list[str], list[str]]:
    """Frontmatter and prompt lines. The prompt is everything after the second ``---``;
    the frontmatter is every line between an odd and the next ``---``, so a ``---`` rule
    in the prompt behaves as it always has."""
    fences = seen = 0
    front: list[str] = []
    body: list[str] = []
    for line in lines:
        if seen == 2:
            body.append(line)
        elif line == "---":
            seen += 1
        if line == "---":
            fences += 1
        elif fences % 2 == 1:
            front.append(line)
    return front, body


def _tools(line: str) -> dict[str, bool]:
    if not line:
        return {}
    tools: dict[str, bool] = {}
    for part in re.split(r"[,\n]", re.sub(r"[\[\]]", "", line)):
        name = re.sub(r"[\"']", "", part.strip()).strip()
        if name:
            tools[name.translate(_ASCII_LOWER)] = True
    return tools


_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


def _agent(text: str, table: models.Table | None) -> tuple[str, Json] | None:
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    front, body = _split(lines)
    name = _unquote(_field(front, "name"))
    if not name:
        return None
    model = _unquote(_field(front, "model"))
    job = _unquote(_field(front, "job"))
    model_id = model if model and not model.startswith("grok-") and "/" in model else ""
    if not job:
        chosen, variant = model_id, ""
    elif table is None:
        chosen, variant = "", ""
    else:
        entry = table.get(job, {}).get("opencode", {})
        chosen, variant = entry.get("model", ""), entry.get("effort", "")
    agent: Json = {
        "description": _unquote(_field(front, "description")),
        "prompt": "\n".join(body).rstrip("\n"),
        "mode": "subagent",
        "tools": _tools(_field(front, "tools")),
    }
    if chosen:
        agent["model"] = chosen
        if variant:
            agent["variant"] = variant
    if re.search(r"\b(Write|Edit)\b", _field(front, "disallowedTools")):
        agent["permission"] = {"edit": "deny"}
    return name, agent


def _bedrock_account(target: Target) -> str:
    """Account IDs for Bedrock ARNs live in ~/.localrc (untracked)."""
    found = localrc.assigned("BEDROCK_AWS_ACCOUNT_ID", target.home / ".localrc")
    if found is None and target.live:
        found = os.environ.get("BEDROCK_AWS_ACCOUNT_ID")
    return found or ""


def build_config(target: Target, oc_dir: Path, table: models.Table | None) -> Json:
    """opencode.json: the template's providers and plugins, agents and instructions from
    ai/, then the live file's own keys (mcp, …).

    A job agent gets that job's opencode model and effort (as the variant). Commercial
    Bedrock is left out without an account ID, so empty ARNs never land in the live file;
    a job model on that provider then inherits instead of failing to load.
    """
    template = jsonfile.load_object(oc_dir / "opencode.json.tpl") or {}
    if not _bedrock_account(target):
        provider = template.get("provider")
        if isinstance(provider, dict) and "amazon-bedrock" in provider:
            template["provider"] = {
                k: v for k, v in cast(Json, provider).items() if k != "amazon-bedrock"
            }
    live = jsonfile.load_object(oc_dir / "opencode.json") or {}

    agents: Json = {}
    for file in sorted((target.ai / "agents").glob("*.md")):
        if file.is_file() and not file.name.startswith("."):
            found = _agent(file.read_text(errors="surrogateescape"), table)
            if found:
                agents[found[0]] = found[1]
    providers = cast(Json, template.get("provider") or {})
    for agent in agents.values():
        prefix = str(agent.get("model", "")).split("/")[0]
        if "model" in agent and prefix == "amazon-bedrock" and prefix not in providers:
            agent.pop("model")
            agent.pop("variant", None)

    instructions = [str(p) for p in links.markdown_files(target.ai / "rules")]
    overlay: Json = {"agent": agents, "instructions": instructions}
    personal = {k: v for k, v in live.items() if k not in _MANAGED}
    return deep_merge(deep_merge(template, overlay), personal)


def write_config(target: Target, table: models.Table | None) -> bool:
    """Write opencode.json (mode 0600: it holds MCP secrets) when it changed."""
    oc_dir = config_dir(target)
    dest = oc_dir / "opencode.json"
    text = jsonfile.pretty(build_config(target, oc_dir, table))
    if dest.is_file() and dest.read_text() == text:
        dest.chmod(0o600)
        return False
    fs.atomic_write(dest, text, mode=0o600)
    return True


def mark_changed(target: Target) -> None:
    """opencode.json changed: the background service must reload to see it."""
    global _reload_pending
    if target.live:
        _reload_pending = True


def reload_pending() -> bool:
    return _reload_pending


def reload_service() -> None:
    """The background ``opencode serve --service`` outlives config rewrites; without a
    reload every TUI keeps the old provider and model catalog. Reloads only when a
    writer changed the config since the last reload."""
    global _reload_pending
    if not _reload_pending:
        return
    _reload_pending = False
    if not proc.which("opencode") or not proc.ok(["opencode", "service", "status"]):
        return
    if not proc.ok(["opencode", "reload"]):
        ui.warn("Could not reload OpenCode service; run: opencode service restart")


def install(target: Target) -> None:
    oc_dir = config_dir(target)
    # Never create it: a real dir there makes the next stow back it up and delete it,
    # taking opencode.json with it.
    if not oc_dir.is_dir():
        ui.info("OpenCode config dir (~/.config/opencode) not stowed yet — skipping")
        return
    ui.info("Installing OpenCode config from ai/...")
    # The old layout linked skills/ as a whole into ~/.grok/skills: remove the link itself
    # first, since cleaning through it would delete Grok's skill links.
    skills = oc_dir / "skills"
    if skills.is_symlink():
        skills.unlink()
    links.link_entries(target, target.ai / "skills", skills)
    commands = oc_dir / "commands"
    if commands.is_dir() and not commands.is_symlink():
        links.clean_ai_symlinks(target, commands)
    try:
        changed = write_config(target, models.table(target))
    except OSError, ValueError, json.JSONDecodeError:
        ui.warn("Could not generate opencode.json")
    else:
        if changed:
            target.changes.note("updated ~/.config/opencode/opencode.json")
            mark_changed(target)
    reload_service()
    ui.info("Installed OpenCode config")
