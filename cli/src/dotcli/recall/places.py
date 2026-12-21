"""Finds the other folders a project was worked on from: second clones, and places it has
moved away from. Those are most of a project's past, and they are where its conversations
are filed."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from dotcli.core import git, proc
from dotcli.recall import talks
from dotcli.recall.entries import short
from dotcli.wt import forge


@dataclass(frozen=True)
class Places:
    """Folders, with how many conversations were held in each."""

    sure: dict[Path, int]
    unsure: dict[Path, int]
    """Gone, and only the name says they were the project's."""


def _wide(folder: Path) -> bool:
    return Path.home().is_relative_to(folder)


def _repository(folder: Path) -> tuple[Path, tuple[str, str] | None] | None:
    """The project root around a folder, and its origin; None when neither the folder nor
    what is left of the path to it is in a repository."""
    here = next(p for p in (folder, *folder.parents) if p.is_dir())
    if _wide(here) or not proc.ok(["git", "-C", here, "rev-parse"]):
        return None
    common = git.common_dir(here)
    root = common.parent if common.name == ".git" else git.toplevel(here) or common
    return (root, forge.origin_host_repo(here)) if not _wide(root) else None


def _known_commits(checkout: Path, commits: Iterable[str]) -> set[str]:
    asked = "".join(f"{commit}\n" for commit in commits)
    said = proc.capture(
        ["git", "-C", checkout, "cat-file", "--batch-check=%(objectname) %(objecttype)"],
        input=asked,
    ).stdout
    return {line.split()[0] for line in said.splitlines() if line.endswith(" commit")}


def look(checkout: Path, repos: tuple[str, ...]) -> Places:
    """Where conversations about ``checkout``'s project were held outside of it.

    A folder that exists is asked for its origin. One that is gone is the project's when Grok
    noted one of its remotes there, or a commit the checkout has, which holds even after a
    move to another host."""
    origin = forge.origin_host_repo(checkout)
    ours = {(origin[0], repo) for repo in repos} if origin else set[tuple[str, str]]()
    held: Counter[Path] = Counter()
    gone: defaultdict[Path, list[talks.Held]] = defaultdict(list)
    sure: set[Path] = set()
    others: set[Path] = set()
    asked: dict[Path, tuple[Path, tuple[str, str] | None] | None] = {}
    for talk in talks.held():
        folder = Path(talk.folder)
        if not folder.is_absolute() or _wide(folder):
            continue
        held[folder] += 1
        if folder not in asked:
            asked[folder] = _repository(folder)
        if found := asked[folder]:
            (sure if found[1] in ours else others).add(found[0])
        else:
            gone[Path(talk.root) if talk.root else folder].append(talk)

    noted = {t.commit for there in gone.values() for t in there if t.commit}
    commits = {found for clone in {checkout, *sure} for found in _known_commits(clone, noted)}
    remotes = {
        root: {forge.host_repo(url) for talk in there for url in talk.remotes}
        for root, there in gone.items()
    }
    proven = {root for root, there in gone.items() if any(t.commit in commits for t in there)}
    # A lone remote was the origin; beside others it could be the upstream of a fork.
    former = {next(iter(remotes[root])) for root in proven if len(remotes[root]) == 1}
    moved = proven | {root for root in gone if remotes[root] & (ours | former)}
    others |= {root for root in gone if remotes[root]} - moved
    sure = {p for p in sure | moved | _gathered(moved, others) if not _wide(p)}

    def count(folders: set[Path]) -> dict[Path, int]:
        """Each folder once, under the outermost that holds it, most used first."""
        tops = {f for f in folders if not any(p in folders for p in f.parents)}
        numbers = {
            top: sum(n for folder, n in held.items() if folder.is_relative_to(top)) for top in tops
        }
        return dict(sorted(numbers.items(), key=lambda item: (-item[1], item[0])))

    def outside(folder: Path) -> bool:
        return not folder.is_relative_to(checkout)

    names = {checkout.name.lstrip("."), *(short(repo) for repo in repos)}
    guesses = {
        named
        for root in gone
        if root not in others and not any(root.is_relative_to(s) for s in sure)
        for named in (root, *root.parents)
        if named.name.lstrip(".") in names and not named.exists()
    }
    return Places(count({p for p in sure if outside(p)}), count({p for p in guesses if outside(p)}))


def _gathered(moved: set[Path], others: set[Path]) -> set[Path]:
    """The folders, gone too, that held several of the project's worktrees and nothing else:
    they also cover the worktrees nothing is known about."""
    held = Counter(folder.parent for folder in moved)
    return {
        parent
        for parent, number in held.items()
        if number > 1
        and not parent.exists()
        and not any(other.is_relative_to(parent) for other in others)
    }
