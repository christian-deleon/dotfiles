"""The functions and types a change adds, and the existing code closest to each, so that a
second implementation of something is noticed while it can still be folded into the first."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from dotcli.core import proc
from dotcli.recall import repo, search
from dotcli.recall.config import Source

_RUST = re.compile(
    r"\s*(?:pub(?:\([^)]*\))?\s+)?(?:(?:async|const|unsafe)\s+)*(?:fn|struct|enum|trait)\s+(\w+)"
)
_PYTHON = re.compile(r"\s*(?:async\s+)?(?:def|class)\s+(\w+)")
_GO = re.compile(r"(?:func\s+(?:\([^)]*\)\s*)?|type\s+)(\w+)")
_SCRIPT = re.compile(
    r"\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?"
    r"(?:(?:function\*?|class|interface|type|enum)\s+(\w+)"
    r"|const\s+(\w+)\s*(?::[^=]+)?=\s*(?:async\s*)?(?:\(|\w+\s*=>))"
)
_SHELL = re.compile(r"\s*(?:function\s+)?([\w:-]+)\s*\(\)")
_LANGUAGES = {
    **dict.fromkeys(["rs"], _RUST),
    **dict.fromkeys(["py"], _PYTHON),
    **dict.fromkeys(["go"], _GO),
    **dict.fromkeys(["js", "jsx", "mts", "svelte", "ts", "tsx", "vue"], _SCRIPT),
    **dict.fromkeys(["bash", "sh", "zsh"], _SHELL),
}
_TEST_PATH = re.compile(
    r"(?:^|/)(?:\w*_)?(?:tests?|benches|fixtures)/"
    r"|(?:^|/)(?:test_[^/]*|tests\.\w+|conftest\.py)$"
    r"|(?:_tests?|\.test|\.spec)\.\w+$"
)
_BOILERPLATE = {"__init__", "default", "drop", "fmt", "main", "new"}
"""Names every type has its own of; matching them finds nothing to merge."""
_SHORTEST = 3
"""Lines. Anything shorter has too little in it to be worth a search."""
CHECKED = 60
MATCHES = 3


@dataclass(frozen=True)
class Definition:
    path: str
    line: int
    name: str
    text: str
    """With its doc comment and attributes."""


def _pattern(path: str) -> re.Pattern[str] | None:
    return _LANGUAGES.get(path.rpartition(".")[2])


def _name(pattern: re.Pattern[str], line: str) -> str | None:
    found = pattern.match(line)
    return next((group for group in found.groups() if group), None) if found else None


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def _block(lines: list[str], start: int) -> tuple[int, int]:
    """Where the definition on line ``start`` begins, comments included, and ends."""
    indent = _indent(lines[start])
    end = start + 1
    while end < len(lines):
        line = lines[end].strip()
        deeper = not line or _indent(lines[end]) > indent
        if deeper or (_indent(lines[end]) == indent and line.startswith((")", "]", "{", "where"))):
            end += 1
            continue
        if _indent(lines[end]) == indent and (line.startswith("}") or line == "end"):
            end += 1
        break
    while not lines[end - 1].strip():
        end -= 1
    first = start
    while first and lines[first - 1].strip().startswith(("//", "#", "@", "/*", "*")):
        first -= 1
    return first, end


def _tests_from(lines: list[str]) -> int:
    """The line a Rust file's inline test module starts on; past the end without one."""
    for number, line in enumerate(lines[:-1]):
        if line.strip() == "#[cfg(test)]" and lines[number + 1].lstrip().startswith("mod "):
            return number
    return len(lines)


def _git(root: Path, *args: str) -> str:
    command = ["git", "-C", root, "-c", "core.quotepath=false", *args]
    return proc.capture(command, errors="replace").stdout


def _changes(root: Path, base: str) -> tuple[dict[str, list[int] | None], set[str]]:
    """The lines added to each file since ``base`` (None: the whole file is new and untracked)
    and the names whose definitions were removed."""
    diff = _git(
        root, "diff", "--no-ext-diff", "--no-color", "--no-renames", "-U0",
        "--src-prefix=a/", "--dst-prefix=b/", base,
    )  # fmt: skip
    added: dict[str, list[int] | None] = {}
    removed: set[str] = set()
    path, number, in_hunk = "", 0, False
    for line in diff.splitlines():
        if line.startswith("diff --git "):
            in_hunk = False
        elif not in_hunk and line.startswith(("--- a/", "+++ b/")):
            path = line[6:]
        elif found := re.match(r"@@ -\S+ \+(\d+)", line):
            number, in_hunk = int(found[1]), True
        elif in_hunk and line.startswith("+"):
            lines = added.setdefault(path, [])
            assert lines is not None
            lines.append(number)
            number += 1
        elif in_hunk and line.startswith("-") and (pattern := _pattern(path)):
            removed.add(_name(pattern, line[1:]) or "")
    for path in _git(root, "ls-files", "--others", "--exclude-standard").splitlines():
        added[path] = None
    return added, removed


def new_definitions(root: Path, base: str | None = None) -> list[Definition]:
    """What the checkout at ``root`` defines that it did not at ``base`` (where it left the
    default branch, unless given), committed or not. A definition that only moved or changed
    its signature is not new, and neither is test code."""
    base = base or _git(root, "merge-base", "HEAD", repo.branch(root)).strip()
    added, removed = _changes(root, base)
    found: list[Definition] = []
    for path, numbers in added.items():
        pattern = _pattern(path)
        file = root / path
        if not pattern or _TEST_PATH.search(path) or not file.is_file():
            continue
        lines = file.read_text(errors="replace").splitlines()
        tests = _tests_from(lines) if pattern is _RUST else len(lines)
        for number in numbers if numbers is not None else range(1, len(lines) + 1):
            if number > tests:
                continue
            name = _name(pattern, lines[number - 1])
            if not name or name in removed or name in _BOILERPLATE:
                continue
            first, end = _block(lines, number - 1)
            attributes = "".join(lines[first : number - 1])
            if end - (number - 1) >= _SHORTEST and "test" not in attributes:
                found.append(Definition(path, number, name, "\n".join(lines[first:end])))
    return found


def closest(source: Source, definition: Definition) -> list[search.Hit]:
    """Existing code in the same language, outside tests, best match first."""
    pattern = _pattern(definition.path)

    def alike(hit: search.Hit) -> bool:
        path = hit.path.removeprefix("code/")
        return _pattern(path) is pattern and not _TEST_PATH.search(path)

    return search.query(source, definition.text, kinds=["code"], limit=MATCHES, keep=alike)
