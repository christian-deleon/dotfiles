"""Merged pull and merge requests on origin's forge (GitHub, Gitea, GitLab), through the
forge's CLI: work squash-merged there counts as merged once the branch is gone locally."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Sequence
from pathlib import Path
from typing import Any, cast

from dotcli.core import git, proc

_TIMEOUT = 5
_LIMIT = "5"


def origin_host_repo(cwd: Path) -> tuple[str, str] | None:
    """origin's host and ``owner/repo`` (no ``.git``); None for a local path or no origin."""
    done = proc.capture(
        ["git", "remote", "get-url", "origin"],
        cwd=cwd,
        env=git.safe_env(),
        check=False,
        stderr=True,
    )
    return host_repo(done.stdout.strip()) if done.returncode == 0 else None


def host_repo(url: str) -> tuple[str, str] | None:
    """A remote URL's host and ``owner/repo`` (no ``.git``); None for a local path."""
    if url.startswith(("http://", "https://", "ssh://")):
        rest = url.partition("://")[2]
        if "/" not in rest:
            return None
        host, _, repo = rest.partition("/")
        host = host.rpartition("@")[2].partition(":")[0]
    elif ":" in url and "/" in url.partition(":")[2] and not url.startswith("/"):
        host, _, repo = url.partition(":")
        host = host.rpartition("@")[2]
    else:
        return None
    repo = repo.removesuffix(".git").removeprefix("/")
    return (host, repo) if host and repo else None


def _run(args: Sequence[str], cwd: Path) -> str | None:
    try:
        done = proc.capture(args, cwd=cwd, check=False, stderr=True, timeout=_TIMEOUT)
    except OSError, subprocess.TimeoutExpired:
        return None
    return done.stdout if done.returncode == 0 else None


def cli_for(host: str, cwd: Path) -> str | None:
    """The CLI for the host: gh for github.com, glab for gitlab.com, else whichever is
    logged in there (gt first)."""
    if host == "github.com":
        return "gh" if proc.which("gh") else None
    if host == "gitlab.com":
        return "glab" if proc.which("glab") else None
    probes = (
        ("gt", ["gt", "auth", "status", "--host", host]),
        ("gh", ["gh", "auth", "token", "--hostname", host]),
        ("glab", ["glab", "config", "get", "token", "--host", host]),
    )
    for name, probe in probes:
        if proc.which(name) and _run(probe, cwd) is not None:
            return name
    return None


def _rows(forge: str, host: str, repo: str, branch: str, cwd: Path) -> list[tuple[str, str, str]]:
    """(number, head commit, base branch) of the merged requests from ``branch``."""
    match forge:
        case "gh":
            args = ["gh", "pr", "list", "-R", f"{host}/{repo}", "--state", "merged"]
            args += ["--head", branch, "--limit", _LIMIT, "--json", "number,headRefOid,baseRefName"]
            keys = ("number", "headRefOid", "baseRefName")
        case "gt":
            args = ["gt", "pr", "list", "--host", host, "-R", repo, "--state", "merged"]
            args += ["--head", branch, "--limit", _LIMIT, "--json", "number,head_sha,base"]
            keys = ("number", "head_sha", "base")
        case _:
            args = ["glab", "mr", "list", "-R", f"{host}/{repo}", "--merged"]
            args += ["--source-branch", branch, "--per-page", _LIMIT, "--output", "json"]
            keys = ("iid", "sha", "target_branch")
    out = _run(args, cwd)
    try:
        data: object = json.loads(out) if out else []
    except ValueError:
        return []
    rows: list[tuple[str, str, str]] = []
    for item in cast(list[Any], data if isinstance(data, list) else []):
        if not isinstance(item, dict):
            continue
        request = cast(dict[str, Any], item)
        base: object = request.get(keys[2]) or ""
        if isinstance(base, dict):
            ref = cast(dict[str, Any], base)
            base = ref.get("ref") or ref.get("label") or ""
        rows.append((str(request.get(keys[0]) or ""), str(request.get(keys[1]) or ""), str(base)))
    return rows


def merged_home(
    head: str, branch: str | None, default: str, *, only_default: bool, cwd: Path
) -> str | None:
    """``<base> via PR #<n>`` (``MR !<n>`` on GitLab) for a merged request from ``branch``
    whose head is ``head`` or contains it; with ``only_default``, only one into the default
    branch counts."""
    found = origin_host_repo(cwd) if branch else None
    if found is None or branch is None:
        return None
    host, repo = found
    forge = cli_for(host, cwd)
    if forge is None:
        return None
    kind = "MR !" if forge == "glab" else "PR #"
    for number, sha, base in _rows(forge, host, repo, branch, cwd):
        if not number or not sha or (only_default and base != default):
            continue
        if sha == head or proc.ok(
            ["git", "merge-base", "--is-ancestor", head, sha], cwd=cwd, env=git.safe_env()
        ):
            return f"{base or default} via {kind}{number}"
    return None
