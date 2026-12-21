"""Commits, docs and code from the checkout's copy of origin's default branch. Nothing is
fetched: a background fetch over SSH could raise a passphrase or 1Password prompt."""

from __future__ import annotations

import re
import tarfile
import tempfile
from pathlib import Path

from dotcli.core import git, proc
from dotcli.core.errors import DotError
from dotcli.recall.entries import Export

_CODE = re.compile(
    r"\.(?:bash|c|cc|cpp|cs|css|ex|go|graphql|h|hcl|hpp|html|j2|java|jsx?|just|kt|lua|md|mts|php"
    r"|proto|ps1|py|rb|rs|sh|sql|svelte|swift|tf|toml|tpl|tsx?|vue|ya?ml|zsh)$"
)
_BUILD = re.compile(r"(?i)justfile|makefile|(?:Dockerfile|Containerfile)[^/]*")
_SKIP = re.compile(
    r"(?:^|/)(?:pnpm-lock\.yaml|[^/]*\.lock(?:\.[^/]+)?|gotk-components\.yaml)$"
    r"|(?:^|/)(?:fixtures|node_modules|vendor|testdata)/"
)
_LISTED = 40
"""Files a commit entry names before it only counts them."""


def _branch(checkout: Path) -> str:
    name = git.default_branch(checkout)
    if not name:
        raise DotError(f"{checkout} has no default branch")
    remote = f"refs/remotes/origin/{name}"
    for ref in (remote, f"refs/heads/{name}"):
        if proc.ok(["git", "-C", checkout, "rev-parse", "--verify", "--quiet", ref]):
            return ref
    raise DotError(f"{checkout} has no branch {name} (git remote set-head origin --auto)")


def commits(checkout: Path, out: Export) -> None:
    layout = "--format=%x01%h%x02%cs%x02%s%x02%b%x03"
    log = proc.capture(
        ["git", "-C", checkout, "log", _branch(checkout), "--name-only", layout],
        errors="replace",
    ).stdout
    for record in log.split("\x01")[1:]:
        commit, day, subject, rest = record.split("\x02", 3)
        body, _, names = rest.partition("\x03")
        said = re.sub(r"(?m)^Reviewed-on:.*$", "", body).strip()
        if subject.startswith("Merge ") and not said:
            continue
        files = names.split("\n")
        files = [f for f in files if f]
        more = f" and {len(files) - _LISTED} more" if len(files) > _LISTED else ""
        text = f"{body.strip()}\n\nFiles: {', '.join(files[:_LISTED])}{more}"
        out.write(f"commits/{commit}", {"kind": "commit", "date": day}, subject, text)


def _is_doc(path: str) -> bool:
    return path.endswith(".md") and (path.startswith("docs/") or "/" not in path)


def files(checkout: Path, out: Export) -> None:
    """Docs become entries. Code is copied as it is, so results name real paths, except that
    a leading dot in a folder or file name becomes ``dot-``: QMD skips hidden folders."""
    with tempfile.NamedTemporaryFile(suffix=".tar") as tmp:
        proc.run(["git", "-C", checkout, "archive", "-o", tmp.name, _branch(checkout)])
        with tarfile.open(tmp.name) as tar:
            for member in tar:
                path = member.name
                name = path.rpartition("/")[2]
                wanted = _CODE.search(name) or _BUILD.fullmatch(name)
                if not member.isfile() or not wanted or _SKIP.search(path):
                    continue
                handle = tar.extractfile(member)
                raw = handle.read() if handle else b""
                if _is_doc(path):
                    text = raw.decode(errors="replace")
                    title = re.search(r"(?m)^# (.+)", text)
                    entry = path.removesuffix(".md").replace("/", "__")
                    out.write(f"docs/{entry}", {"kind": "doc"}, title[1] if title else entry, text)
                    continue
                dest = out.root / "code" / re.sub(r"(^|/)\.", r"\1dot-", path)
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(raw)
                out.counts["code"] += 1
