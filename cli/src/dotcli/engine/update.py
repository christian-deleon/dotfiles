"""``dot self update``: pull the checkout, then bring this machine up to it.

Phases run in order. Only the preflight and the pull stop the update; any other
phase that fails is reported and the rest still run. When the pull changes the CLI
itself, the update finishes in a new process running the new code, carried over by
a run-state file (``--resumed``).
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Callable
from pathlib import Path

from dotcli.core import changes, paths, proc, ui
from dotcli.core.errors import DotError
from dotcli.engine import gitops, handlers, host, install, machine, profiles, release
from dotcli.engine.model import load_manifest


def _git_repo(root: Path) -> bool:
    return (root / ".git").exists()


def phase_preflight(root: Path) -> None:
    if not gitops.ensure_clean(root):
        raise DotError("Resolve the merge conflicts in the dotfiles checkout first")


def _head(root: Path) -> str:
    return proc.output(["git", "-C", root, "rev-parse", "HEAD"])


def pull(root: Path) -> None:
    """Pull; when the CLI changed, finish the update in the new code (never returns)."""
    gitops.split_remote(root, root)
    before = _head(root)
    ui.info("Pulling latest dotfiles...")
    if not gitops.pull(root):
        raise DotError("Could not pull dotfiles")
    after = _head(root)
    if after == before:
        return
    gitops.report_pull(root, before)
    changes.RECORDER.note(f"pulled dotfiles {before[:7]}..{after[:7]}")
    changed = proc.output(["git", "-C", root, "diff", "--name-only", before, after, "--", "cli"])
    if changed:
        resume(root)


def resume(root: Path) -> None:
    paths.state_dir().mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix="update-", suffix=".json", dir=paths.state_dir())
    os.close(fd)
    changes.RECORDER.save(Path(name))
    ui.info("dot changed; finishing the update with the new version...")
    launcher = str(root / "bin" / "dot")
    os.execv(launcher, [launcher, "self", "update", "--resumed", name])


def phase_submodules(root: Path) -> None:
    gitops.split_remotes(root)
    gitops.update_submodules(root)


def phase_hygiene(root: Path) -> None:
    machine.link_dot_cli(root)
    machine.clean_stale_links(root)


def phase_tombstones(root: Path) -> None:
    install.apply_tombstones(root, host.current())


def reconcile_profile(root: Path) -> None:
    """Install the active profile's missing items; add-only."""
    name = profiles.active_name(root)
    if not name:
        return
    if not profiles.path(root, name).is_file():
        ui.warn(f"Active profile '{name}' not found in profiles/ — skipping reconciliation")
        return
    profile = profiles.load(root, name)
    here = host.current()
    if not profiles.active_compatible(root, profile, here):
        ui.warn(
            f"Active profile '{name}' is not compatible with this host — skipping reconciliation"
        )
        return
    ui.info(f"Reconciling profile '{name}' (add missing items)...")
    if not profile.items:
        ui.info("Profile has no items")
        return
    if install.install_items(profile.items, root=root, host=here, profile=profile):
        ui.info("Profile reconciliation complete")
    else:
        ui.warn("Profile reconciliation finished with failures")


def phase_reconcile(root: Path) -> None:
    reconcile_profile(root)
    handlers.run_once("sync_lumos_config", root=root)


def phase_releases(root: Path) -> None:
    release.upgrade_auto_items(load_manifest(root / "manifest.yaml"))


def phase_ai(root: Path) -> None:
    from dotcli.ai import harness

    if not (root / "ai").is_dir():
        return
    for name in harness.enabled_list(profiles.active(root), Path.home()):
        if not handlers.run_once(f"install_ai_{name}", root=root):
            ui.warn(f"Failed to install {name} config")


def phase_env(root: Path) -> None:
    from dotcli.ai import env, tool
    from dotcli.ai.target import Target

    env.refresh(Target.host())
    tool.apply_default(Target.host())


def phase_completion(root: Path) -> None:
    from dotcli import completion

    completion.write_cache()


def _run(name: str, phase: Callable[[Path], None], root: Path) -> None:
    changes.RECORDER.start(name)
    try:
        phase(root)
    except DotError as err:
        ui.warn(f"{name} failed: {err.message}")
    except Exception as err:
        ui.warn(f"{name} failed: {err}")


def update(root: Path, *, resumed: Path | None = None) -> None:
    recorder = changes.RECORDER
    ui.info("Updating dotfiles...")
    if resumed is not None:
        earlier = changes.Changes.load(resumed)
        resumed.unlink(missing_ok=True)
        recorder.entries[:0] = earlier.entries
        recorder.phases[:0] = earlier.phases
        recorder.start("restart")
    else:
        recorder.start("preflight")
        phase_preflight(root)
        if _git_repo(root):
            recorder.start("pull")
            pull(root)
    later: list[tuple[str, Callable[[Path], None]]] = [
        ("hygiene", phase_hygiene),
        ("tombstones", phase_tombstones),
        ("reconcile", phase_reconcile),
        ("releases", phase_releases),
        ("ai", phase_ai),
        ("env", phase_env),
        ("completion", phase_completion),
    ]
    if _git_repo(root):
        later.insert(0, ("submodules", phase_submodules))
    for name, phase in later:
        _run(name, phase, root)
    recorder.report()
    ui.info("Dotfiles updated")
