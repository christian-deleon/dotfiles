"""The dotfiles checkout's git: remotes, the pull, and its submodules.

Fetches go over HTTPS and pushes over SSH, so a fresh machine can update before its
SSH agent is set up. Branch-tracking (private) submodules share one SSH connection;
pinned (public) ones update together in the background. Nothing here but the pull
can fail an update.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from dotcli.core import changes, proc, ui

THEMES = "omarchy/.config/omarchy/themes"
_AUTH_FAILURES = (
    "could not read Username",
    "Authentication failed",
    "terminal prompts disabled",
    "Repository not found",
    " 403",
)
_NO_PROMPT = {"GIT_TERMINAL_PROMPT": "0"}


def _git(repo: Path, *args: str | Path, env: dict[str, str] | None = None) -> str | None:
    """stdout of a git command, or None when it fails."""
    result = proc.capture(["git", "-C", repo, *args], check=False, stderr=True, env=env)
    return result.stdout.rstrip("\n") if result.returncode == 0 else None


def _label(repo: Path, root: Path) -> str:
    if repo == root:
        return "dotfiles"
    try:
        return str(repo.relative_to(root))
    except ValueError:
        return str(repo)


def split_remote(repo: Path, root: Path, *, ssh_push: bool = False) -> tuple[str, bool]:
    """For a GitHub origin: fetch over HTTPS, and push over SSH when the origin was SSH
    (or ``ssh_push``). Returns the GitHub owner ("" for other hosts) and whether pushes
    go over SSH."""
    config = _git(repo, "config", "--get-regexp", r"^remote\.origin\.(url|pushurl)$") or ""
    values = dict(line.split(" ", 1) for line in config.splitlines() if " " in line)
    url, push = values.get("remote.origin.url", ""), values.get("remote.origin.pushurl", "")
    for prefix in ("git@github.com:", "https://github.com/"):
        if url.startswith(prefix):
            path = url.removeprefix(prefix).removesuffix(".git")
            break
    else:
        return "", False
    parts = path.split("/")
    if len(parts) != 2 or not all(parts):
        return "", False
    label = _label(repo, root)
    if not push and (url.startswith("git@") or ssh_push):
        push = f"git@github.com:{path}.git"
        proc.ok(["git", "-C", repo, "config", "remote.origin.pushurl", push])
        changes.RECORDER.note(f"push {label} over SSH")
    if url.startswith("git@"):
        proc.ok(
            ["git", "-C", repo, "config", "remote.origin.url", f"https://github.com/{path}.git"]
        )
        changes.RECORDER.note(f"fetch {label} over HTTPS")
    return parts[0], push.startswith("git@")


@dataclass(frozen=True)
class Submodule:
    name: str
    path: str
    url: str
    branch: str


def gitmodules(root: Path) -> list[Submodule]:
    """Submodules in .gitmodules, in file order."""
    if not (root / ".gitmodules").is_file():
        return []
    listed = _git(
        root,
        "config",
        "--file",
        ".gitmodules",
        "--get-regexp",
        r"^submodule\..*\.(path|url|branch)$",
    )
    fields: dict[str, dict[str, str]] = {}
    for line in (listed or "").splitlines():
        key, _, value = line.partition(" ")
        name, _, field = key.removeprefix("submodule.").rpartition(".")
        fields.setdefault(name, {})[field] = value
    return [
        Submodule(name, f.get("path", ""), f.get("url", ""), f.get("branch", ""))
        for name, f in fields.items()
    ]


def push_on_demand(root: Path) -> None:
    """``git push`` pushes referenced submodule commits first."""
    if (root / ".git").exists():
        proc.ok(["git", "-C", root, "config", "push.recurseSubmodules", "on-demand"])


def split_remotes(root: Path) -> None:
    """Split the dotfiles origin and the initialized public submodules of the same
    owner; sync submodule URLs that changed in .gitmodules."""
    if not (root / ".git").exists():
        return
    owner, ssh_push = split_remote(root, root)
    local = _git(
        root, "config", "--local", "--get-regexp", r"^(submodule\..*\.url|push\.recursesubmodules)$"
    )
    values = dict(line.split(" ", 1) for line in (local or "").splitlines() if " " in line)
    if values.get("push.recursesubmodules") != "on-demand":
        push_on_demand(root)
    for mod in gitmodules(root):
        key = f"submodule.{mod.name}.url"
        if (
            key in values
            and values[key] != mod.url
            and proc.ok(["git", "-C", root, "submodule", "sync", "-q", "--", mod.path])
        ):
            changes.RECORDER.note(f"synced {mod.path} URL")
        if not owner or mod.branch or not (root / mod.path / ".git").exists():
            continue
        if mod.url.startswith((f"git@github.com:{owner}/", f"https://github.com/{owner}/")):
            split_remote(root / mod.path, root, ssh_push=ssh_push)


def pull(root: Path) -> bool:
    """``git pull --rebase --autostash`` without submodules. An HTTPS fetch that fails
    on authentication is retried once over the SSH push URL."""
    cmd = ["git", "-C", str(root), "pull", "--rebase", "--autostash", "--no-recurse-submodules"]
    first = proc.capture(cmd, check=False, stderr=True, env=_NO_PROMPT)
    out = first.stdout + first.stderr
    if first.returncode == 0:
        print(out, end="", flush=True)
        return True
    print(out, end="", file=sys.stderr, flush=True)
    if not any(marker in out for marker in _AUTH_FAILURES):
        return False
    push = _git(root, "config", "--get", "remote.origin.pushurl")
    https = _git(root, "config", "--get", "remote.origin.url")
    if not push or not https or not https.startswith("https://"):
        return False
    ui.info("Retrying the pull over SSH...")
    retry = ["git", "-C", str(root), "-c", f"url.{push}.insteadOf={https}", *cmd[3:]]
    return proc.run(retry, check=False) == 0


def report_pull(root: Path, before: str, limit: int = 10) -> None:
    """The upstream commits a pull brought and the files they changed, capped."""
    count = _git(root, "rev-list", "--count", f"{before}..@{{u}}")
    if not count or count == "0":
        return
    n = int(count)
    ui.info(f"{n} new commit(s) from upstream:")
    log = _git(
        root, "log", "--no-decorate", "--format=    %h %s", "-n", str(limit), f"{before}..@{{u}}"
    )
    ui.info(log or "")
    if n > limit:
        ui.info(f"    ... and {n - limit} more")
    names = (_git(root, "diff", "--name-status", f"{before}...@{{u}}") or "").splitlines()
    if not names:
        return
    ui.info(f"{len(names)} file(s) changed by them:")
    for line in names[:limit]:
        ui.info(f"    {line}")
    if len(names) > limit:
        ui.info(f"    ... and {len(names) - limit} more")


def ensure_clean(root: Path) -> bool:
    """False when the checkout has merge conflicts that cannot be reset away.

    Uncommitted changes and unpushed commits are fine; the pull autostashes. On a
    terminal, offer a hard reset to upstream, unless that would drop local commits.
    """
    if not (root / ".git").exists() or not _git(root, "ls-files", "-u"):
        return True
    upstream = _git(root, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}") or ""
    ahead = _git(root, "rev-list", "--count", f"{upstream}..HEAD") if upstream else None
    if ahead and int(ahead) > 0:
        ui.warn("Dotfiles repo has merge conflicts AND unpushed commits")
        ui.warn(f"Resolve manually: cd {root} && git status")
        return False
    ui.warn("Dotfiles repo has merge conflicts")
    if not ui.interactive() or not ui.confirm(f"Hard reset dotfiles to {upstream}?"):
        ui.info(f"Aborting — resolve manually: cd {root} && git status")
        return False
    if proc.run(["git", "-C", root, "reset", "--hard", upstream], check=False) != 0:
        return False
    ui.info(f"Reset dotfiles to {upstream}")
    return True


def ensure_ssh_auth_sock() -> None:
    """Point SSH at the 1Password agent when no agent socket is set."""
    current = os.environ.get("SSH_AUTH_SOCK")
    if current and Path(current).is_socket():
        return
    if sys.platform.startswith("darwin"):
        sock = Path.home() / "Library/Group Containers/2BUA8C4S2C.com.1password/t/agent.sock"
    else:
        sock = Path.home() / ".1password/agent.sock"
    if sock.is_socket():
        os.environ["SSH_AUTH_SOCK"] = str(sock)


def _ssh_base(root: Path) -> str:
    return (
        os.environ.get("GIT_SSH_COMMAND")
        or _git(root, "config", "--get", "core.sshCommand")
        or "ssh"
    )


def _status(root: Path) -> list[str]:
    return (_git(root, "submodule", "status") or "").splitlines()


def fast_forward(directory: Path, branch: str, label: str, recorded: str | None) -> bool:
    """Move a fetched branch-tracking submodule to origin/<branch>, on that branch.

    False, with a warning, when it cannot, or when ``recorded`` (the commit the parent
    records) is missing: the parent was pushed and the submodule never was.
    """
    current = _git(directory, "symbolic-ref", "--short", "-q", "HEAD")
    if current != branch and _git(directory, "checkout", "-q", branch) is None:
        ui.warn(f"Could not check out {branch} in {label}")
        return False
    if _git(directory, "merge", "--ff-only", "-q", f"origin/{branch}") is None:
        if _git(directory, "status", "--porcelain", "--untracked-files=no"):
            ui.warn(f"{label} has local changes that origin/{branch} also changes; left as is")
        else:
            ui.warn(f"{label} has commits that are not on origin/{branch}; left as is")
        return False
    if recorded and _git(directory, "cat-file", "-e", f"{recorded}^{{commit}}") is None:
        ui.warn(f"Submodule {label}: recorded commit {recorded[:12]} is not on origin/{branch}")
        ui.info(f"Push it from the machine that created it: cd {directory} && git push")
        return False
    return True


def _has_ssh_key() -> bool:
    sock = os.environ.get("SSH_AUTH_SOCK")
    if sock and Path(sock).is_socket():
        return True
    return any((Path.home() / ".ssh").glob("id_*"))


def update_submodules(root: Path) -> None:
    """Update the initialized submodules; failures warn and never stop the update."""
    mods = [m for m in gitmodules(root) if m.path and (root / m.path / ".git").exists()]
    private = [m for m in mods if m.branch]
    public = [m.path for m in mods if not m.branch]
    if not mods:
        return
    before = set(_status(root))
    with tempfile.TemporaryDirectory(prefix="dot-update.") as scratch:
        logs = Path(scratch)
        running: list[tuple[subprocess.Popen[bytes], str, Path]] = []
        env = {**os.environ, **_NO_PROMPT}
        if public:
            ui.info(f"Updating {' '.join(public)}...")
            log = logs / "public"
            with log.open("wb") as out:
                child = subprocess.Popen(
                    [
                        "git",
                        "-C",
                        root,
                        "submodule",
                        "update",
                        "--remote",
                        "--jobs",
                        "4",
                        "--",
                        *public,
                    ],
                    stdout=out,
                    stderr=subprocess.STDOUT,
                    env=env,
                )
            running.append((child, "public", log))

        fetched: list[Submodule] = []
        control = None
        if private:
            ensure_ssh_auth_sock()
            if not _has_ssh_key():
                ui.warn(
                    f"No SSH agent or key — skipping {' '.join(m.path for m in private)} "
                    "(unlock 1Password, then rerun dot self update)"
                )
            else:
                control = Path(tempfile.mkdtemp(prefix="dot-ssh.", dir="/tmp"))
                ssh = (
                    f"{_ssh_base(root)} -o ControlMaster=auto -o ControlPersist=120 "
                    f"-o ControlPath={control}/%C"
                )
                fetch_env = {**env, "GIT_SSH_COMMAND": ssh}
                ui.info(f"Fetching {' '.join(m.path for m in private)}...")
                first, rest = private[0], private[1:]
                cmd = ["git", "-C", root / first.path, "fetch", "-q", "origin", first.branch]
                if subprocess.run(cmd, env=fetch_env, check=False).returncode == 0:
                    fetched.append(first)
                    for mod in rest:
                        log = logs / f"priv-{len(running)}"
                        with log.open("wb") as out:
                            child = subprocess.Popen(
                                ["git", "-C", root / mod.path, "fetch", "-q", "origin", mod.branch],
                                stdout=out,
                                stderr=subprocess.STDOUT,
                                env=fetch_env,
                            )
                        running.append((child, mod.path, log))
                else:
                    ui.warn(f"Could not fetch {first.path} (is the 1Password SSH agent unlocked?)")
                    if rest:
                        ui.warn(f"Skipping {' '.join(m.path for m in rest)} too")

        for child, label, log in running:
            code = child.wait()
            text = log.read_text(errors="replace")
            if text:
                print(text, end="", flush=True)
            if label == "public":
                if code != 0:
                    ui.warn(f"Some of {' '.join(public)} failed to update")
            elif code == 0:
                fetched.extend(m for m in private if m.path == label)
            else:
                ui.warn(f"Could not fetch {label}")
        if control is not None:
            for sock in control.iterdir():
                if sock.is_socket():
                    proc.ok(["ssh", "-o", f"ControlPath={sock}", "-O", "exit", "dummy"])
            shutil.rmtree(control, ignore_errors=True)

    for mod in private:
        if mod in fetched:
            recorded = _git(root, "rev-parse", "-q", "--verify", f"HEAD:{mod.path}")
            fast_forward(root / mod.path, mod.branch, mod.path, recorded)

    for line in _status(root):
        if line not in before:
            words = line[1:].split()
            if len(words) > 1:
                changes.RECORDER.note(f"updated {words[1]}")


def checkout_branch(root: Path, path: str) -> bool:
    """Put a freshly initialized submodule on its configured branch instead of the
    detached HEAD ``submodule update --init`` leaves."""
    directory = root / path
    if not (directory / ".git").exists():
        return True
    branch = _git(root, "config", "--file", ".gitmodules", "--get", f"submodule.{path}.branch")
    if not branch or _git(directory, "symbolic-ref", "--short", "HEAD") == branch:
        return True
    return _git(directory, "checkout", branch) is not None


def restore_deleted(root: Path, path: str) -> None:
    """Check out files missing from a submodule's working tree; edits are reported,
    never reset."""
    directory = root / path
    if not (directory / ".git").exists():
        return
    listed = proc.capture(["git", "-C", directory, "ls-files", "-d", "-z"], check=False)
    deleted = [f for f in listed.stdout.split("\0") if f]
    if deleted:
        ui.info(f"Restoring {len(deleted)} deleted file(s) in {path}...")
        if proc.run(["git", "-C", directory, "checkout", "--", *deleted], check=False) != 0:
            ui.warn(f"Could not restore deleted files in {path}")
    if _git(directory, "status", "--porcelain", "--untracked-files=no"):
        ui.warn(f"{path} has local changes; left as is (see: git -C {directory} status)")


def theme_submodules(root: Path) -> list[str]:
    """Theme names declared as submodules under the Omarchy themes folder."""
    return sorted(Path(m.path).name for m in gitmodules(root) if m.path.startswith(f"{THEMES}/"))
