"""Worktree windows of a project with a sandbox: their agents run in it, unless a window
was opened with --no-sandbox."""

from __future__ import annotations

import os
import shlex
import subprocess
import time
from pathlib import Path

import pytest

from dotcli.ai import history
from dotcli.core import paths
from dotcli.main import cli, run
from dotcli.projects.project import Project
from dotcli.sb import export, state
from dotcli.wt import launch, roster, window
from tests.conftest import TmuxServer, system_path
from tests.git_fixtures import git
from tests.sb.conftest import FakeSbx

DOT = shlex.quote(str(paths.dotfiles_dir() / "bin/dot"))
CLAUDE = "claude --permission-mode bypassPermissions --name proj/x"


def test_placed_runs_the_agent_in_the_sandbox(proj: Path, configured: Path) -> None:
    amber = proj / "amber"
    assert window.placed(CLAUDE, amber, prompt=False, sandbox=True) == f"{DOT} sb agent claude"
    assert window.placed(CLAUDE + ' "$DOT_PROMPT"', amber, prompt=True, sandbox=True) == (
        f'{DOT} sb agent claude -- "$DOT_PROMPT"'
    )
    assert window.placed("opencode", amber, prompt=True, sandbox=True) == (
        f'{DOT} sb agent opencode -- --prompt="$DOT_PROMPT"'
    )
    assert window.placed(CLAUDE, amber, prompt=False, sandbox=False) == CLAUDE
    assert window.placed("my-wrapper --x", amber, prompt=False, sandbox=True) == "my-wrapper --x"
    launch.save(amber, "claude", sandbox=False)
    assert window.placed(CLAUDE, amber, prompt=False, sandbox=True) == CLAUDE


def test_placed_without_a_sandbox_config(proj: Path, agent_files: Path) -> None:
    assert window.placed(CLAUDE, proj / "amber", prompt=False, sandbox=True) == CLAUDE


# ─── through dot wt new, on a private tmux server ───────────────────────────


def _wait(check: object, what: str) -> None:
    deadline = time.monotonic() + 30
    while not check():  # type: ignore[operator]
        assert time.monotonic() < deadline, f"timed out waiting for {what}"
        time.sleep(0.1)


@pytest.fixture(autouse=True)
def no_opencode_history(monkeypatch: pytest.MonkeyPatch) -> None:
    """OpenCode's sessions sit behind its server, which a stub cannot answer."""
    monkeypatch.setattr(history, "opencode_dirs", set)

    def no_session(path: Path) -> None:
        return None

    monkeypatch.setattr(history, "opencode_resume_id", no_session)


@pytest.fixture
def windows(
    proj: Path,
    configured: Path,
    agent_files: Path,
    fake_sbx: FakeSbx,
    tmux_server: TmuxServer,
    stubs: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> TmuxServer:
    """Panes reach the fake sbx (which keeps a launched session running) and stub
    harnesses; the export is already made, so the panes' dot finds nothing to render."""
    source = tmp_path / "dotfiles-src"
    git("init", "-q", source)
    (source / "README").write_text("x\n")
    git("add", ".", cwd=source)
    git("commit", "-q", "-m", "x", cwd=source)
    monkeypatch.setenv("DOT_SB_EXPORT_FROM", str(source))

    def render(home: Path, root: Path) -> None:
        home.mkdir(parents=True)

    monkeypatch.setattr(export, "render", render)
    export.refresh()
    fake_sbx.sandboxes({"name": "my-proj", "status": "running"})
    (Path.home() / ".localrc").write_text('export AI_TOOL="cca"\nexport AI_TOOL_RESUME="cca -c"\n')
    for name in ("nvim", "k9s"):
        (stubs / name).write_text("#!/bin/sh\nsleep 600\n")
        (stubs / name).chmod(0o755)
    (stubs / "sbx").unlink()
    path = system_path(tmux_server.bin_dir, fake_sbx.folder, stubs)
    monkeypatch.setenv("PATH", path)
    monkeypatch.setenv("SHELL", "/bin/sh")
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    for key, value in {
        "PATH": path,
        "SHELL": "/bin/sh",
        "DOT_AGENT_FILES": str(agent_files),
        "DOT_SB_EXPORT_FROM": str(source),
    }.items():
        tmux_server("set-environment", "-g", key, value)
    return tmux_server


def _agent_pane(server: TmuxServer, worktree: Path) -> str:
    window_id = roster.windows()[str(worktree)]
    return server("list-panes", "-t", window_id, "-F", "#{pane_id}").split("\n")[0]


def _new_worktree(proj: Path, known: set[str]) -> Path:
    found = [p for p in proj.iterdir() if p.name not in known | {".git"}]
    assert len(found) == 1, found
    return found[0]


def test_wt_new_starts_the_agent_in_the_sandbox(
    proj: Path, windows: TmuxServer, fake_sbx: FakeSbx, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(proj)
    assert run(cli, ["wt", "new"]) == 0
    wt = _new_worktree(proj, {"main", "amber"})
    pane = _agent_pane(windows, wt)
    assert windows("show-options", "-pqv", "-t", pane, "@ai_tool") == "claude"

    def launched() -> bool:
        return any(c["argv"][:1] == ["exec"] for c in fake_sbx.calls())

    _wait(launched, "sbx exec")
    argv = next(c["argv"] for c in fake_sbx.calls() if c["argv"][:1] == ["exec"])
    assert argv[argv.index("-w") + 1] == str(wt)
    assert f"TMUX_PANE={pane}" in argv
    launcher = argv.index("my-proj") + 1
    assert argv[launcher].endswith("/current/dotfiles/sbx/guest/launch")
    assert argv[launcher + 1 : launcher + 3] == ["claude", "claude"]

    def tagged() -> bool:
        entry = next(e for e in roster.load(Project.detect(proj)) if e.path == wt)
        return entry.session is not None and entry.session.tool == "claude"

    _wait(tagged, "the roster to see the sandboxed claude")
    registered = state.pane(pane)
    assert registered is not None and registered.sandbox == "my-proj"


def test_no_sandbox_keeps_the_window_on_the_host(
    proj: Path, windows: TmuxServer, fake_sbx: FakeSbx, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(proj)
    assert run(cli, ["wt", "new", "--no-sandbox"]) == 0
    wt = _new_worktree(proj, {"main", "amber"})
    saved = launch.read(wt)
    assert saved is not None and not saved.sandbox
    pane = _agent_pane(windows, wt)
    pid = windows("display-message", "-p", "-t", pane, "#{pane_pid}")

    def claude_runs() -> bool:
        listed = subprocess.run(
            ["ps", "-o", "ucomm=", "--ppid", pid], capture_output=True, text=True
        ).stdout
        return "claude" in listed.split() or bool(
            subprocess.run(["pgrep", "-P", pid, "-f", "claude"], capture_output=True).stdout
        )

    _wait(claude_runs, "claude on the host")
    assert not any(c["argv"][:1] == ["exec"] for c in fake_sbx.calls())
    assert os.environ.get("TMUX") is None
