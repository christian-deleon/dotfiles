from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from dotcli.core import changes, paths
from dotcli.core.errors import DotError
from dotcli.engine import update


def git(*args: str | Path, cwd: Path) -> str:
    return subprocess.run(
        ["git", *map(str, args)], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


class Phases:
    def __init__(self) -> None:
        self.log: list[str] = []
        self.fail: set[str] = set()


@pytest.fixture
def phases(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Phases:
    record = Phases()

    def step(name: str):  # type: ignore[no-untyped-def]
        def run(root: Path) -> None:
            record.log.append(name)
            if name in record.fail:
                raise RuntimeError(f"{name} broke")

        return run

    for name in (
        "preflight",
        "submodules",
        "hygiene",
        "tombstones",
        "reconcile",
        "releases",
        "ai",
        "env",
        "completion",
    ):
        monkeypatch.setattr(update, f"phase_{name}", step(name))
    return record


@pytest.fixture
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (Path.home() / ".gitconfig").write_text(
        "[user]\n\tname = T\n\temail = t@e\n[init]\n\tdefaultBranch = main\n"
    )
    bare = tmp_path / "origin.git"
    git("init", "--bare", "-q", bare, cwd=tmp_path)
    work = tmp_path / "work"
    git("clone", "-q", bare, work, cwd=tmp_path)
    (work / "manifest.yaml").write_text("{}\n")
    git("add", ".", cwd=work)
    git("commit", "-qm", "one", cwd=work)
    git("push", "-q", "origin", "main", cwd=work)
    root = tmp_path / "dotfiles"
    git("clone", "-q", bare, root, cwd=tmp_path)
    monkeypatch.setenv("DOTFILES_DIR", str(root))
    return work


def push_change(work: Path, rel: str) -> None:
    file = work / rel
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("changed\n")
    git("add", ".", cwd=work)
    git("commit", "-qm", f"change {rel}", cwd=work)
    git("push", "-q", "origin", "main", cwd=work)


def test_phases_run_in_order_and_failures_continue(
    phases: Phases, checkout: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    phases.fail.add("tombstones")
    update.update(paths.dotfiles_dir())
    assert phases.log == [
        "preflight",
        "submodules",
        "hygiene",
        "tombstones",
        "reconcile",
        "releases",
        "ai",
        "env",
        "completion",
    ]
    captured = capsys.readouterr()
    assert "tombstones failed: tombstones broke" in captured.err
    assert "No changes" in captured.out
    names = [name for name, _ in changes.RECORDER.phases]
    assert names[:3] == ["preflight", "pull", "submodules"]


def test_a_pull_records_the_range(phases: Phases, checkout: Path) -> None:
    push_change(checkout, "README.md")
    update.update(paths.dotfiles_dir())
    assert changes.RECORDER.entries[0].startswith("pulled dotfiles ")


def test_a_failed_pull_aborts(phases: Phases, checkout: Path) -> None:
    root = paths.dotfiles_dir()
    git("remote", "set-url", "origin", root.parent / "missing.git", cwd=root)
    with pytest.raises(DotError, match="Could not pull dotfiles"):
        update.update(root)
    assert phases.log == ["preflight"]


def test_a_cli_change_resumes_in_a_new_process(
    phases: Phases, checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    execs: list[list[str]] = []

    def execv(path: str, argv: list[str]) -> None:
        execs.append(argv)
        raise SystemExit(0)

    monkeypatch.setattr(update.os, "execv", execv)
    push_change(checkout, "cli/uv.lock")
    root = paths.dotfiles_dir()
    with pytest.raises(SystemExit):
        update.update(root)
    assert phases.log == ["preflight"]
    argv = execs[0]
    assert argv[:4] == [str(root / "bin" / "dot"), "self", "update", "--resumed"]
    state = json.loads(Path(argv[4]).read_text())
    assert state["changes"][0].startswith("pulled dotfiles ")
    assert [p[0] for p in state["phases"]] == ["preflight", "pull"]


def test_resumed_runs_skip_the_pull_and_keep_earlier_changes(
    phases: Phases, checkout: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"phases": [["pull", 2]], "changes": ["pulled dotfiles a..b"]}))
    update.update(paths.dotfiles_dir(), resumed=state)
    assert phases.log[0] == "submodules"
    assert not state.exists()
    out = capsys.readouterr().out
    assert "changed: pulled dotfiles a..b" in out
    assert [n for n, _ in changes.RECORDER.phases][:2] == ["pull", "restart"]


# ─── Reconciling an overridden profile ───────────────────────────────────────


def reconcile_setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, list[str]]:
    from dotcli.engine import host, install, profiles
    from tests.fixture_repo import make_repo

    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("DOTFILES_PROFILE", raising=False)
    monkeypatch.delenv("DOTFILES_PROFILE_FROM_STATE", raising=False)
    root = make_repo(tmp_path / "dotfiles")
    (root / ".active-profile").write_text("server\n")
    here = host.Host(facts={"linux": True}, pkg_manager="arch")
    monkeypatch.setattr(host, "current", lambda: here)
    seen: list[str] = []

    def items(names: object, **kwargs: object) -> bool:
        seen.append("installed")
        return True

    monkeypatch.setattr(install, "install_items", items)
    assert profiles.path(root, "server").is_file()
    return root, seen


def test_reconcile_skips_an_undetected_profile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, seen = reconcile_setup(tmp_path, monkeypatch)
    update.reconcile_profile(root)
    assert seen == []


def test_reconcile_keeps_reconciling_a_forced_profile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from dotcli.engine import profiles

    root, seen = reconcile_setup(tmp_path, monkeypatch)
    profiles.set_override(root, "server")
    update.reconcile_profile(root)
    assert seen == ["installed"]
