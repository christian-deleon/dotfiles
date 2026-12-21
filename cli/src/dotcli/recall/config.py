"""Which projects recall covers: ``recall.yaml`` in each one's private home in agent-files.

    checkout: ~/code/widget              # origin's default branch there gives commits, docs, code
    repos: [acme/widget, acme/widget-db] # trackers on origin's forge; a bare #12 is the first's
    folders: [~/old/widget]              # more folders conversations were held in or under

A project is on this machine only while its checkout is, so one machine's agent-files can
name projects another machine never indexes.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import yaml

from dotcli.core import paths, proc, ui
from dotcli.core.errors import DotError
from dotcli.projects.project import home_of
from dotcli.wt import forge

FILE = "recall.yaml"
_KEYS = {"checkout", "repos", "folders"}


@dataclass(frozen=True)
class Source:
    name: str
    checkout: Path
    repos: tuple[str, ...]
    folders: tuple[Path, ...]
    """Where conversations count as the project's; the checkout is always first."""

    @property
    def data(self) -> Path:
        """The export and what is known about it. Data, not cache: it keeps conversations
        after the harness that held them has deleted its transcript."""
        return paths.xdg_data() / "dotfiles/recall" / self.name

    @property
    def corpus(self) -> Path:
        return self.data / "corpus"

    @property
    def links(self) -> Path:
        return self.data / "links.json"

    def depth(self, folder: str | Path) -> int:
        """How deep the closest of ``folders`` holding ``folder`` is; 0 when none does."""
        if not str(folder):
            return 0
        here = Path(folder)
        return max(
            (
                len(root.parts)
                for own in self.folders
                for root in (own, own.with_name(f"{own.name}.worktrees"))
                if here.is_relative_to(root)
            ),
            default=0,
        )

    def covers(self, folder: str | Path) -> bool:
        return self.depth(folder) > 0


def file_of(name: str) -> Path:
    return home_of(name) / FILE


def _strings(value: object, key: str, file: Path) -> list[str]:
    if isinstance(value, list) and all(isinstance(v, str) for v in cast(list[Any], value)):
        return cast(list[str], value)
    raise DotError(f"{file}: {key} must be a list of strings")


def _folder(name: str, file: Path) -> Path:
    try:
        path = Path(name).expanduser()
    except RuntimeError:  # no such user
        path = Path()
    if not path.is_absolute():
        raise DotError(f"{file}: {name!r} must be a full path or start with ~/")
    if Path.home().is_relative_to(path):
        raise DotError(f"{file}: {name!r} is too wide; it holds every project")
    return path


def _scalar(value: str) -> str:
    return value if re.fullmatch(r"[\w~./@+-]+", value) else json.dumps(value)


def move(text: str, checkout: str) -> str:
    """``text`` with another checkout, and its comments left alone."""
    return re.sub(
        r"(?m)^checkout:.*?(?=\s+#|\s*$)", lambda _: f"checkout: {_scalar(checkout)}", text
    )


def extend(text: str, key: str, values: Sequence[str]) -> str:
    """``text`` with ``values`` added to the list ``key``, and its comments left alone."""
    if not values:
        return text
    plain = [_scalar(v) for v in values]
    inline = re.search(rf"(?m)^{key}: *\[([^\]\n]*)\]", text)
    if inline:
        items = ", ".join([*([inline[1].strip()] if inline[1].strip() else []), *plain])
        return f"{text[: inline.start()]}{key}: [{items}]{text[inline.end() :]}"
    block = re.search(rf"(?m)^{key}:[^\n]*\n(?:( *)- [^\n]*(?:\n|\Z))+", text)
    if block:
        end = block.end()
        lines = "".join(f"{block[1]}- {v}\n" for v in plain)
        return f"{text[:end]}{'' if text[:end].endswith('\n') else '\n'}{lines}{text[end:]}"
    lines = "".join(f"  - {v}\n" for v in plain)
    return f"{text}{'' if text.endswith('\n') or not text else '\n'}{key}:\n{lines}"


def load(name: str) -> Source:
    file = file_of(name)
    try:
        text = file.read_text()
    except OSError as err:
        raise DotError(f"{name} has no {FILE} (dot recall init)") from err
    return parse(name, text)


def parse(name: str, text: str) -> Source:
    file = file_of(name)
    try:
        raw: object = yaml.safe_load(text)
    except yaml.YAMLError as err:
        raise DotError(f"{file}: {err}") from err
    if not isinstance(raw, dict):
        raise DotError(f"{file} must be a mapping")
    data = cast(dict[str, Any], raw)
    if unknown := sorted(set(data) - _KEYS):
        raise DotError(f"{file}: unknown {', '.join(unknown)}")
    checkout = data.get("checkout")
    if not isinstance(checkout, str):
        raise DotError(f"{file}: checkout must name a folder")
    repos = _strings(data.get("repos"), "repos", file)
    if not repos or any(repo.count("/") != 1 for repo in repos):
        raise DotError(f"{file}: repos must list owner/repo names")
    if len({repo.rpartition("/")[2] for repo in repos}) != len(repos):
        raise DotError(f"{file}: two repos have the same name")
    folders = [checkout, *_strings(data.get("folders", []), "folders", file)]
    expanded = tuple(dict.fromkeys(_folder(f, file) for f in folders))
    return Source(name, expanded[0], tuple(repos), expanded)


def every() -> list[Source]:
    """The configured projects whose checkout is on this machine."""
    return [source for source in _configured() if source.checkout.is_dir()]


def of_repo(host: str, repo: str) -> Source | None:
    """The project ``repo`` is part of, even one whose checkout has moved away."""
    for source in _configured():
        if repo in source.repos:
            origin = forge.origin_host_repo(source.checkout) if source.checkout.is_dir() else None
            if origin is None or origin[0] == host:
                return source
    return None


def _configured() -> list[Source]:
    found: list[Source] = []
    for file in sorted((paths.agent_files_dir() / "projects").glob(f"*/{FILE}")):
        try:
            source = load(file.parent.name)
        except DotError as err:
            ui.warn(err.message)
            continue
        found.append(source)
    return found


def owns(source: Source) -> Callable[[str | Path], bool]:
    """Tells the project's folders from those of a project nested in it."""
    others = every()

    def mine(folder: str | Path) -> bool:
        depth = source.depth(folder)
        return depth > 0 and all(other.depth(folder) <= depth for other in others)

    return mine


def holding(folder: Path) -> Source | None:
    best = max(every(), key=lambda s: s.depth(folder), default=None)
    return best if best and best.covers(folder) else None


def ready(folder: Path) -> bool:
    """Whether a search from ``folder`` can be answered on this machine."""
    if proc.which("qmd") is None:
        return False
    source = holding(folder)
    return source is not None and source.links.exists()


def here(name: str | None, folder: Path) -> Source:
    """The project called ``name``, else the one whose folder holds ``folder``."""
    if name:
        return load(name)
    best = holding(folder)
    if best is None:
        raise DotError(f"recall does not cover {folder} yet; dot recall init adds its project")
    return best
