"""Per-env global agent files: ``agent-files/env/<name>/``.

An env's AGENTS.md is linked into the user instructions file of every enabled harness
(~/.claude/CLAUDE.md, ~/.grok/AGENTS.md, ~/.config/opencode/AGENTS.md,
~/.gemini/config/AGENTS.md, ~/.topsoil/AGENTS.md), and its skills/ into their skill dirs.
Topsoil gets real skill directories of file links. It carries environment-scoped
context, e.g. "this machine is a locked-down VM behind a proxy". An optional
mcp.json adds hosts and credential commands to the MCP roster (see ai.mcp).
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from dotcli.ai import harness, links
from dotcli.ai.target import Target
from dotcli.core import agentfiles, fs, paths, ui
from dotcli.core.errors import DotError
from dotcli.engine.model import HARNESSES

CURSOR_ENV_MARK = "# Rendered by dot ai env from agent-files/env/"
CURSOR_ENV_RULE = ".cursor/rules/dot-ai-env.mdc"

STUB = """\
# Global agent instructions — env: {name}

## About this file

This file is a **per-environment agent overlay** managed by the \\`dot ai env\\` system in
\\`~/.dotfiles\\`. It lives in the private \\`agent-files\\` submodule at
\\`agent-files/env/{name}/AGENTS.md\\` and is symlinked into the user instructions file
of every AI harness enabled on this machine (\\`~/.grok/AGENTS.md\\`,
\\`~/.config/opencode/AGENTS.md\\`, \\`~/.claude/CLAUDE.md\\`, \\`~/.gemini/config/AGENTS.md\\`,
\\`~/.topsoil/AGENTS.md\\`).

Its purpose is to give every AI agent session on this machine persistent, automatic context
about the environment — constraints, quirks, and capabilities — without having to re-explain
them each session. When the user says "update the env AGENTS.md", this is the file they mean.

To update: edit the canonical source at \\`~/.dotfiles/agent-files/env/{name}/AGENTS.md\\`
(or follow the symlink). Changes are immediately active in the next session. Commit and
push your edits from \\`~/.dotfiles/agent-files\\` when ready.

## Environment

<!-- Describe this machine: OS, host, any quirks -->

## Constraints

<!-- Network restrictions, missing tools, auth limitations, etc. -->
""".replace("\\`", "`")


def envs_dir() -> Path:
    return paths.agent_files_dir() / "env"


def list_envs() -> list[str]:
    envs = envs_dir()
    if not envs.is_dir():
        return []
    return sorted(d.name for d in envs.iterdir() if d.is_dir() and not d.name.startswith("."))


def _opencode_unstowed(name: str, home: Path) -> bool:
    """OpenCode is skipped until its stowed dir exists: never create it."""
    return name == "opencode" and not harness.config_dir(name, home).is_dir()


def _cursor_active(target: Target) -> bool:
    """Grok Build desktop app shares the grok harness and creates ~/.cursor when installed."""
    return "grok" in target.harnesses and (target.home / ".cursor").is_dir()


def _cursor_rule_path(home: Path) -> Path:
    return home / CURSOR_ENV_RULE


def _is_managed_cursor_rule(path: Path) -> bool:
    if not path.is_file() or path.is_symlink():
        return False
    lines = path.read_text(encoding="utf-8", errors="replace").split("\n", 2)
    return len(lines) > 1 and lines[1].startswith(CURSOR_ENV_MARK)


def _write_cursor_rule(target: Target, name: str, src: Path) -> None:
    if not _cursor_active(target):
        _remove_cursor_rule(target.home, target=target)
        return
    dest = _cursor_rule_path(target.home)
    if (dest.exists() or dest.is_symlink()) and not _is_managed_cursor_rule(dest):
        ui.warn(f"Leaving {dest} in place (not managed by dot ai env)")
        return
    body = src.read_text(encoding="utf-8", errors="replace").strip()
    want = (
        f"---\n"
        f"{CURSOR_ENV_MARK}{name}/AGENTS.md; edit that file directly.\n"
        f"alwaysApply: true\n"
        f"---\n\n"
        f"{body}\n"
    )
    if _is_managed_cursor_rule(dest) and dest.read_text(encoding="utf-8", errors="replace") == want:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    fs.atomic_write(dest, want, mode=0o644)
    target.changes.note(f"rendered {target.tilde(dest)}")


def _remove_cursor_rule(home: Path, *, target: Target | None = None) -> bool:
    dest = _cursor_rule_path(home)
    if not _is_managed_cursor_rule(dest):
        return False
    dest.unlink()
    if target is not None:
        target.changes.note(f"removed {target.tilde(dest)}")
    else:
        ui.info(f"Removed {dest}")
    return True


def targets(target: Target) -> list[Path]:
    """The instructions files the env links into: one per enabled harness."""
    return [
        harness.instructions(h, target.home)
        for h in target.harnesses
        if not _opencode_unstowed(h, target.home)
    ]


def all_targets(home: Path) -> list[Path]:
    """Every harness's instructions file, so one dropped from the profile is still found."""
    return [harness.instructions(h, home) for h in HARNESSES]


def is_legacy_hop(path: Path, home: Path) -> bool:
    """A target linking to another target: the old layout where OpenCode and Claude
    hopped through ~/.grok/AGENTS.md. Replaceable even when it dangles."""
    if not path.is_symlink():
        return False
    raw = str(path.readlink())
    return any(raw == str(t) for t in all_targets(home) if t != path)


def is_managed_link(path: Path) -> bool:
    """A link into agent-files/env/."""
    return path.is_symlink() and agentfiles.under(os.path.realpath(path), envs_dir())


def current_name(home: Path) -> str | None:
    """The env linked into the first harness that has one."""
    envs = envs_dir()
    if not envs.is_dir():
        return None
    for path in all_targets(home):
        if is_managed_link(path):
            resolved = Path(os.path.realpath(path))
            for base in (envs, envs.resolve()):
                if resolved.is_relative_to(base):
                    return resolved.relative_to(base).parts[0]
    return None


def _check_safe(path: Path, home: Path, *, migrate: bool = False) -> None:
    """Refuse to replace anything but a managed link, a legacy hop, or (``migrate``) the
    file about to move into agent-files."""
    if not (path.exists() or path.is_symlink()):
        return
    if is_managed_link(path) or is_legacy_hop(path, home):
        return
    if path.is_symlink():
        raise DotError(f"{path} is a symlink dot does not manage — remove it, then re-run")
    if not migrate:
        raise DotError(
            f"{path} exists and is not managed by dot ai env — move or delete it, then re-run"
        )


def _unique(dirs: list[Path]) -> list[Path]:
    """Each dir once by resolved path (an unmigrated OpenCode skills link into
    ~/.grok/skills is the same dir)."""
    seen: set[str] = set()
    out: list[Path] = []
    for d in dirs:
        real = os.path.realpath(d)
        if real not in seen:
            seen.add(real)
            out.append(d)
    return out


def _skill_dirs(target: Target) -> list[Path]:
    dirs = [
        harness.skills_dir(h, target.home)
        for h in target.harnesses
        if not _opencode_unstowed(h, target.home)
    ]
    if _cursor_active(target):
        dirs.append(target.home / ".cursor" / "skills")
    return _unique(dirs)


def _all_skill_dirs(home: Path) -> list[Path]:
    dirs = [d for h in HARNESSES if (d := harness.skills_dir(h, home)).is_dir()]
    if (cursor_skills := home / ".cursor" / "skills").is_dir():
        dirs.append(cursor_skills)
    return _unique(dirs)


def _is_skill_link(path: Path) -> bool:
    """Raw link text, not resolved: a skill dropped from agent-files leaves a dangling
    link that must still count as ours so it gets cleaned."""
    return path.is_symlink() and agentfiles.under(str(path.readlink()), envs_dir())


def _is_env_file_link(path: Path) -> bool:
    return path.is_symlink() and agentfiles.under(str(path.readlink()), envs_dir())


def _is_topsoil_env_skill(path: Path) -> bool:
    """A real skill directory whose SKILL.md links into agent-files/env/."""
    return path.is_dir() and not path.is_symlink() and _is_env_file_link(path / "SKILL.md")


def _only_env_tree(directory: Path) -> bool:
    entries = list(directory.iterdir())
    if not entries:
        return True
    for item in entries:
        if _is_env_file_link(item):
            continue
        if item.is_dir() and not item.is_symlink() and _only_env_tree(item):
            continue
        return False
    return True


def _remove_env_tree(directory: Path) -> None:
    for item in list(directory.iterdir()):
        if item.is_dir() and not item.is_symlink():
            _remove_env_tree(item)
        else:
            item.unlink()
    directory.rmdir()


def _topsoil_skill_matches(dest: Path, src: Path) -> bool:
    if not dest.is_dir() or dest.is_symlink():
        return False
    wanted = {p.name: p for p in links.visible(src)}
    found = {p.name: p for p in links.visible(dest)}
    if set(wanted) != set(found):
        return False
    for name, item in wanted.items():
        out = found[name]
        if item.is_dir() and not item.is_symlink():
            if not _topsoil_skill_matches(out, item):
                return False
        elif item.is_file() and not (out.is_symlink() and str(out.readlink()) == str(item)):
            return False
    return True


def _mirror_env_skill(target: Target, src: Path, dest: Path, *, skill: bool = True) -> int:
    """Mirror an env skill as a real directory of file links. Returns links made."""
    if dest.is_symlink():
        if _is_skill_link(dest) or not dest.exists():
            dest.unlink()
        else:
            ui.warn(f"Skill already exists, skipping: {dest}")
            return 0
    elif dest.exists() and (
        not dest.is_dir() or (skill and not _is_topsoil_env_skill(dest) and any(dest.iterdir()))
    ):
        ui.warn(f"Skill already exists, skipping: {dest}")
        return 0
    dest.mkdir(parents=True, exist_ok=True)
    made = 0
    wanted: set[str] = set()
    for item in links.visible(src):
        wanted.add(item.name)
        out = dest / item.name
        if item.is_dir() and not item.is_symlink():
            made += _mirror_env_skill(target, item, out, skill=False)
            continue
        if not item.is_file():
            continue
        if out.is_symlink() and str(out.readlink()) == str(item):
            continue
        if out.exists() and not out.is_symlink():
            ui.warn(f"Path already exists, skipping: {out}")
            continue
        fs.symlink(item, out)
        made += 1
    for item in links.visible(dest):
        if item.name in wanted:
            continue
        if _is_env_file_link(item):
            item.unlink()
            target.changes.note(f"removed stale link {target.tilde(item)}")
        elif item.is_dir() and not item.is_symlink() and _only_env_tree(item):
            _remove_env_tree(item)
            target.changes.note(f"removed stale link {target.tilde(item)}")
    return made


def _env_skill_links(home: Path) -> list[Path]:
    found: list[Path] = []
    for d in _all_skill_dirs(home):
        for link in sorted(d.iterdir()):
            if link.name.startswith("."):
                continue
            if _is_skill_link(link) or _is_topsoil_env_skill(link):
                found.append(link)
    return found


def unlink_skills(home: Path) -> int:
    found = _env_skill_links(home)
    for link in found:
        if _is_topsoil_env_skill(link):
            if _only_env_tree(link):
                _remove_env_tree(link)
            continue
        link.unlink()
    return len(found)


def link_skills(target: Target, name: str) -> None:
    """Link env/<name>/skills/* into every enabled skill dir and drop any other env skill
    link. A same-named skill from ai/ wins."""
    source = envs_dir() / name / "skills"
    skills = (
        [s for s in sorted(source.iterdir()) if (s / "SKILL.md").is_file()]
        if source.is_dir()
        else []
    )
    dirs = _skill_dirs(target)
    topsoil_skills = harness.skills_dir("topsoil", target.home)
    wanted = {d / s.name: s for d in dirs for s in skills}
    for link in _env_skill_links(target.home):
        src = wanted.get(link)
        if src is None:
            if _is_topsoil_env_skill(link) and _only_env_tree(link):
                _remove_env_tree(link)
            elif link.is_symlink():
                link.unlink()
            else:
                continue
            target.changes.note(f"removed env skill {target.tilde(link)}")
            continue
        if _is_topsoil_env_skill(link):
            if not _topsoil_skill_matches(link, src) and _only_env_tree(link):
                _remove_env_tree(link)
                target.changes.note(f"removed env skill {target.tilde(link)}")
            continue
        if str(link.readlink()) != str(src):
            link.unlink()
            target.changes.note(f"removed env skill {target.tilde(link)}")

    linked: list[str] = []
    for skill in skills:
        for d in dirs:
            dest = d / skill.name
            if d == topsoil_skills:
                if _topsoil_skill_matches(dest, skill):
                    continue
                d.mkdir(parents=True, exist_ok=True)
                made = _mirror_env_skill(target, skill, dest)
                if made:
                    target.changes.note(f"linked env skill {target.tilde(dest)}")
                    if skill.name not in linked:
                        linked.append(skill.name)
                continue
            if dest.is_symlink() and str(dest.readlink()) == str(skill):
                continue
            if dest.exists() or dest.is_symlink():
                ui.warn(f"Skill already exists, skipping: {dest}")
                continue
            d.mkdir(parents=True, exist_ok=True)
            dest.symlink_to(skill)
            target.changes.note(f"linked env skill {target.tilde(dest)}")
            if skill.name not in linked:
                linked.append(skill.name)
    if linked:
        ui.info(f"Linked env skill(s): {' '.join(linked)}")


def link(target: Target, name: str | None) -> None:
    """Link env ``name`` (default: the one linked now) into every enabled harness.

    A missing env AGENTS.md is created: from the first harness file that already has
    content (moved into agent-files), else as a stub. Either is committed there.
    """
    if not name:
        name = current_name(target.home)
        if not name:
            ui.info("Run dot ai env link <name> to set one up")
            if available := list_envs():
                ui.info(f"Existing envs: {' '.join(available)}")
            raise DotError("No env name provided and nothing currently linked")
        ui.info(f"Re-linking existing env: {name}")
    if "/" in name or name.startswith("."):
        raise DotError(f"Invalid env name: {name}")

    root = agentfiles.ensure()
    src_dir = root / "env" / name
    src = src_dir / "AGENTS.md"
    wanted = targets(target)
    if not wanted:
        raise DotError("No AI harness is enabled on this machine — nothing to link into")

    migrate_from = None
    if not src.is_file():
        migrate_from = next((t for t in wanted if t.is_file() and not t.is_symlink()), None)
    for path in wanted:
        _check_safe(path, target.home, migrate=path == migrate_from)

    if not src.is_file():
        src_dir.mkdir(parents=True, exist_ok=True)
        if migrate_from:
            shutil.copyfile(migrate_from, src)
            migrate_from.unlink()
            ui.info(f"Migrated {migrate_from} → {src}")
            agentfiles.commit(
                root, f"env/{name}", f"feat(env/{name}): import agent file from {migrate_from}"
            )
        else:
            src.write_text(STUB.format(name=name))
            ui.info(f"Created stub {src}")
            agentfiles.commit(root, f"env/{name}", f"feat(env/{name}): scaffold env agent file")

    # Only enabled harnesses get a link (and a parent dir), so a harness the profile
    # leaves out never gets its config dir created.
    for path in wanted:
        if is_legacy_hop(path, target.home):
            path.unlink()
        path.parent.mkdir(parents=True, exist_ok=True)
        fs.ensure_link(src, path, home=target.home, changes=target.changes)
    ui.info(f"Linked env {name} into {len(wanted)} target(s):")
    for path in wanted:
        ui.info(f"  {path}")
    ui.info(f"Edit the file via any of those paths (or {src} directly)")
    _write_cursor_rule(target, name, src)
    link_skills(target, name)


def sync_cursor(target: Target) -> None:
    """Sync the linked env (if any) into ~/.cursor for the Grok Build desktop app."""
    name = current_name(target.home)
    if not name:
        _remove_cursor_rule(target.home, target=target)
        return
    src = envs_dir() / name / "AGENTS.md"
    if src.is_file():
        _write_cursor_rule(target, name, src)
    if _cursor_active(target):
        link_skills(target, name)


def refresh(target: Target) -> None:
    """Drop legacy hops, point every enabled harness at the linked env (if any) and
    refresh its skills. Never replaces a file it does not manage; a hop to a
    hand-written file is kept, since removing it would drop those instructions."""
    name = current_name(target.home)
    for path in all_targets(target.home):
        if not is_legacy_hop(path, target.home):
            continue
        if path.exists() and not is_managed_link(path):
            ui.warn(
                f"{path} still reads {path.readlink()!s}; move that text into the harness's "
                "own file or a dot ai env, then delete the link"
            )
            continue
        path.unlink()
        target.changes.note(f"removed {target.tilde(path)}")
    if not name:
        _remove_cursor_rule(target.home, target=target)
        return
    src = envs_dir() / name / "AGENTS.md"
    if src.is_file():
        for path in targets(target):
            if (path.exists() or path.is_symlink()) and not is_managed_link(path):
                ui.warn(f"Leaving {path} in place (not managed by dot ai env)")
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            fs.ensure_link(src, path, home=target.home, changes=target.changes)
        _write_cursor_rule(target, name, src)
    link_skills(target, name)


def unlink(target: Target) -> int:
    """Remove the managed instruction links and env skills; returns how many."""
    removed = 0
    for path in all_targets(target.home):
        if is_managed_link(path) or is_legacy_hop(path, target.home):
            path.unlink()
            ui.info(f"Removed {path}")
            removed += 1
    if _remove_cursor_rule(target.home):
        removed += 1
    skills = unlink_skills(target.home)
    if skills:
        ui.info(f"Removed {skills} env skill link(s)")
    if not removed + skills:
        ui.info("Nothing to unlink (no managed env symlinks found)")
    return removed + skills


def status(target: Target) -> list[str]:
    lines = ["Per-env global agent files:"]
    name = current_name(target.home)
    if name:
        lines += [f"  ✓ Current env: {name}", f"    source: {envs_dir() / name / 'AGENTS.md'}"]
    else:
        lines.append("  - No env currently linked")
    lines.append("")
    for h in HARNESSES:
        path = harness.instructions(h, target.home)
        note = "" if h in target.harnesses else " (harness not enabled)"
        if is_legacy_hop(path, target.home):
            lines.append(f"    ! {path} → {path.readlink()!s} (legacy hop through another harness)")
        elif is_managed_link(path):
            lines.append(f"    ✓ {path} → {path.readlink()!s}{note}")
        elif path.is_symlink():
            lines.append(f"    ! {path} → {path.readlink()!s} (unmanaged symlink)")
        elif path.exists():
            lines.append(f"    ! {path} (regular file, not managed)")
        else:
            lines.append(f"    - {path} (absent){note}")
    if (target.home / ".cursor").is_dir():
        cursor_rule = _cursor_rule_path(target.home)
        note = "" if "grok" in target.harnesses else " (harness not enabled)"
        if _is_managed_cursor_rule(cursor_rule):
            lines.append(f"    ✓ {cursor_rule} (rendered for Grok Build desktop){note}")
        elif cursor_rule.exists() or cursor_rule.is_symlink():
            lines.append(f"    ! {cursor_rule} (not managed)")
        else:
            lines.append(f"    - {cursor_rule} (absent){note}")
    for link in _env_skill_links(target.home):
        if _is_topsoil_env_skill(link):
            skill = link / "SKILL.md"
            if skill.exists():
                lines.append(f"    ✓ {link} → {skill.readlink()!s}")
            else:
                lines.append(f"    ! {link} → {skill.readlink()!s} (dangling)")
            continue
        if link.exists():
            lines.append(f"    ✓ {link} → {link.readlink()!s}")
        else:
            lines.append(f"    ! {link} → {link.readlink()!s} (dangling)")
    return lines
