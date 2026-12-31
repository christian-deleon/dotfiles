"""dot wt new, open, layout and close against a private tmux server with stub harnesses."""

from __future__ import annotations

import io
import json
import subprocess
import sys
import time
from collections.abc import Callable, Collection, Sequence
from pathlib import Path
from typing import Any

import pytest

from dotcli.core import tmux, ui
from dotcli.main import cli, run
from dotcli.wt import roster
from tests.conftest import TmuxServer, system_path
from tests.git_fixtures import git, make_bare_project, make_clone
from tests.wt.conftest import commit

LOCALRC = 'export AI_TOOL="cca"\nexport AI_TOOL_RESUME="cca -c"\n'


class Terminal(io.StringIO):
    def isatty(self) -> bool:
        return True


@pytest.fixture
def proj(tmp_path: Path) -> Path:
    return make_bare_project(tmp_path)


@pytest.fixture
def launcher(
    tmp_path: Path, tmux_server: TmuxServer, stubs: Path, monkeypatch: pytest.MonkeyPatch
) -> TmuxServer:
    """AI_TOOL in ~/.localrc, stub harnesses (and nvim, k9s) for the server's panes, and
    an empty agent-files."""
    (Path.home() / ".localrc").write_text(LOCALRC)
    for name in ("nvim", "k9s"):
        (stubs / name).write_text("#!/bin/sh\nsleep 600\n")
        (stubs / name).chmod(0o755)
    path = system_path(tmux_server.bin_dir, stubs)
    monkeypatch.setenv("PATH", path)
    monkeypatch.setenv("SHELL", "/bin/sh")
    tmux_server("set-environment", "-g", "PATH", path)
    tmux_server("set-environment", "-g", "SHELL", "/bin/sh")
    (tmp_path / "agent-files").mkdir()
    monkeypatch.setenv("DOT_AGENT_FILES", str(tmp_path / "agent-files"))
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    return tmux_server


def wait(check: Callable[[], object], what: str) -> None:
    deadline = time.monotonic() + 15
    while not check():
        assert time.monotonic() < deadline, f"timed out waiting for {what}"
        time.sleep(0.1)


def harness_args(server: TmuxServer, pane: str, name: str) -> str:
    """The command line of the harness ``name`` running under the pane."""
    pid = server("display-message", "-p", "-t", pane, "#{pane_pid}")
    found: list[str] = []

    def look() -> bool:
        listed = subprocess.run(
            ["ps", "-ww", "-e", "-o", "pid=,ppid=,ucomm=,args="],
            capture_output=True,
            text=True,
        ).stdout
        parents: dict[str, str] = {}
        rows: list[tuple[str, str, str]] = []
        for line in listed.splitlines():
            words = line.split(None, 3)
            if len(words) == 4:
                parents[words[0]] = words[1]
                rows.append((words[0], words[2], words[3]))
        for child, comm, args in rows:
            if args == f"[{name}]":
                continue  # ps brackets the name while the command line is still empty
            cur = child
            for _ in range(8):
                if cur == pid and comm == name:
                    found.append(args)
                    return True
                cur = parents.get(cur, "")
        return False

    wait(look, f"{name} in {pane}")
    return found[0]


def window_panes(server: TmuxServer, window: str) -> list[str]:
    return server("list-panes", "-t", window, "-F", "#{pane_id}").split("\n")


def new_folder(proj: Path, known: set[str]) -> Path:
    found = [p for p in proj.iterdir() if p.name not in known and p.name != ".git"]
    assert len(found) == 1, found
    return found[0]


# ─── new ──────────────────────────────────────────────────────────────────────


def test_new_opens_a_codename_worktree_in_its_own_window(
    proj: Path,
    launcher: TmuxServer,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(proj)
    assert run(cli, ["wt", "new"]) == 0
    wt = new_folder(proj, {"main", "amber"})
    out = capsys.readouterr().out
    assert out == (f"  create  proj:{wt.name}  (cca)\n  ready   proj:{wt.name}  (staying put)\n")
    assert git("rev-parse", "HEAD", cwd=wt) == git("rev-parse", "main", cwd=proj)
    assert git("branch", "--show-current", cwd=wt) == ""
    assert (proj / f".git/worktrees/{wt.name}/ai-launch").read_text() == (
        "harness=claude\nmodel=\neffort=\n"
    )
    window = roster.windows()[str(wt)]
    panes = window_panes(launcher, window)
    assert len(panes) == 3
    agent = panes[0]
    assert launcher("show-options", "-pqv", "-t", agent, "@ai_tool") == "claude"
    assert launcher("show-options", "-wqv", "-t", agent, "@ai_wt") == str(wt)
    assert launcher("show-options", "-pqv", "-t", agent, "@ai_state") == "starting"
    assert launcher("display-message", "-p", "-t", agent, "#{session_name}") == "proj"
    args = harness_args(launcher, agent, "claude")
    assert args.endswith(f"claude --permission-mode bypassPermissions --name proj/{wt.name}")
    assert f'[folders."{wt}"]' in (Path.home() / ".grok/trusted_folders.toml").read_text()
    settings = Path.home() / ".gemini/antigravity-cli/settings.json"
    assert json.loads(settings.read_text()) == {"trustedWorkspaces": [str(wt)]}


def test_new_branch_with_model_effort_and_prompt(
    proj: Path, launcher: TmuxServer, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(proj / "main")
    assert run(cli, ["wt", "new", "-m", "opus", "-e", "high", "-p", "do it", "fix/9-x"]) == 0
    wt = new_folder(proj, {"main", "amber"})
    assert git("branch", "--show-current", cwd=wt) == "fix/9-x"
    assert (proj / f".git/worktrees/{wt.name}/ai-launch").read_text() == (
        "harness=claude\nmodel=opus\neffort=high\n"
    )
    agent = window_panes(launcher, roster.windows()[str(wt)])[0]
    args = harness_args(launcher, agent, "claude")
    assert args.endswith("--name proj/fix/9-x --model opus --effort high do it")
    assert not list(tmp_path.glob("dot-prompt.*"))


def test_new_reads_the_prompt_file_before_making_the_worktree(
    proj: Path,
    launcher: TmuxServer,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(proj)
    assert run(cli, ["wt", "new", "-f", str(proj / "missing"), "b"]) == 1
    assert "prompt file not found" in capsys.readouterr().err
    assert sorted(p.name for p in proj.iterdir()) == [".git", "amber", "main"]
    assert git("branch", "--list", "b", cwd=proj) == ""


def test_new_refuses_bad_values(
    proj: Path, launcher: TmuxServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(proj)
    assert run(cli, ["wt", "new", "-m", "a b"]) == 64
    assert run(cli, ["wt", "new", "-e", "High"]) == 64
    assert run(cli, ["wt", "new", "bad..name"]) == 64


def test_new_on_a_branch_checked_out_elsewhere_saves_the_job_there(
    proj: Path,
    launcher: TmuxServer,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    state = Path.home() / ".local/state/dotfiles"
    state.mkdir(parents=True)
    (state / "ai-models.json").write_text(
        json.dumps({"review": {"claude": {"model": "sonnet", "effort": "low"}}})
    )
    monkeypatch.chdir(proj)
    assert run(cli, ["wt", "new", "-j", "review", "feat", "main"]) == 0
    out, err = capsys.readouterr()
    assert f"feat is checked out in {proj / 'amber'}; opening that" in err
    assert "feat already exists; ignoring base main" in err
    assert "  create  proj:feat  (cca)" in out
    assert (proj / ".git/worktrees/amber/ai-launch").read_text() == (
        "harness=claude\nmodel=sonnet\neffort=low\n"
    )
    assert sorted(p.name for p in proj.iterdir()) == [".git", "amber", "main"]
    agent = window_panes(launcher, roster.windows()[str(proj / "amber")])[0]
    assert harness_args(launcher, agent, "claude").endswith("--model sonnet --effort low")


def test_new_saves_the_project_harness(
    proj: Path,
    tmux_absent: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (Path.home() / ".localrc").write_text(LOCALRC)
    home = tmp_path / "agent-files/projects/proj"
    home.mkdir(parents=True)
    (home / "harness").write_text("grok\n")
    monkeypatch.setenv("DOT_AGENT_FILES", str(tmp_path / "agent-files"))
    monkeypatch.chdir(proj)
    assert run(cli, ["wt", "new", "--no-window", "b"]) == 0
    wt = new_folder(proj, {"main", "amber"})
    assert capsys.readouterr().out == f"{wt}\n"
    assert (proj / f".git/worktrees/{wt.name}/ai-launch").read_text() == (
        "harness=grok\nmodel=\neffort=\n"
    )


def test_new_without_a_window_needs_no_tmux(
    proj: Path,
    tmux_absent: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (Path.home() / ".localrc").write_text(LOCALRC)
    (tmp_path / "agent-files").mkdir()
    monkeypatch.setenv("DOT_AGENT_FILES", str(tmp_path / "agent-files"))
    monkeypatch.chdir(proj)
    assert run(cli, ["wt", "new", "--no-window", "-e", "low", "b"]) == 0
    wt = new_folder(proj, {"main", "amber"})
    assert capsys.readouterr().out == f"{wt}\n"
    assert git("branch", "--show-current", cwd=wt) == "b"
    assert (proj / f".git/worktrees/{wt.name}/ai-launch").read_text() == (
        "harness=claude\nmodel=\neffort=low\n"
    )


def test_window_commands_need_tmux(
    proj: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (Path.home() / ".localrc").write_text(LOCALRC)
    monkeypatch.setattr(tmux, "installed", lambda: False)
    monkeypatch.chdir(proj)
    assert run(cli, ["wt", "new"]) == 1
    assert run(cli, ["wt", "open", "feat"]) == 1
    assert capsys.readouterr().err.count("tmux is required") == 2
    assert run(cli, ["wt", "layout"]) == 1
    assert "layout: run it inside tmux" in capsys.readouterr().err


def test_new_in_a_plain_clone_lands_beside_it(
    tmp_path: Path,
    tmux_absent: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A desktop app opens a normal clone. The new worktree sits beside it, and the
    clone's own checkout is left on its branch."""
    (Path.home() / ".localrc").write_text(LOCALRC)
    (tmp_path / "agent-files").mkdir()
    monkeypatch.setenv("DOT_AGENT_FILES", str(tmp_path / "agent-files"))
    clone = make_clone(tmp_path, "other")
    monkeypatch.chdir(clone)
    assert run(cli, ["wt", "new", "--no-window", "desk"]) == 0
    printed = Path(capsys.readouterr().out.strip())
    assert printed.parent == tmp_path / "other.worktrees"
    assert git("branch", "--show-current", cwd=printed) == "desk"
    assert git("branch", "--show-current", cwd=clone) == "main"


# ─── open ─────────────────────────────────────────────────────────────────────


def test_open_skips_a_worktree_with_a_window_and_warns_about_the_prompt(
    proj: Path,
    launcher: TmuxServer,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(proj / "main")
    assert run(cli, ["wt", "open", "feat"]) == 0
    assert capsys.readouterr().out == (
        "  create  proj:feat  (cca)\n  ready   proj:feat  (staying put)\n"
    )
    assert run(cli, ["wt", "open", "-p", "hi", "amber"]) == 0
    out, err = capsys.readouterr()
    assert out == "  skip    proj:feat (already has a window)\n  ready   proj:feat  (staying put)\n"
    assert "feat already has a window; the prompt was not sent" in err


def test_new_and_open_accept_the_old_no_switch_flag(
    proj: Path,
    launcher: TmuxServer,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(proj / "main")
    assert run(cli, ["wt", "open", "-n", "feat"]) == 0
    assert run(cli, ["wt", "open", "--switch", "--no-switch", "feat"]) == 0
    assert run(cli, ["wt", "new", "-n", "--no-window", "b"]) == 0
    assert "staying put" in capsys.readouterr().out


def test_open_keeps_the_saved_harness_over_the_project_harness(
    proj: Path,
    launcher: TmuxServer,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    home = tmp_path / "agent-files/projects/proj"
    home.mkdir(parents=True)
    (home / "harness").write_text("topsoil\n")
    (proj / ".git/worktrees/amber/ai-launch").write_text("harness=grok\nmodel=\neffort=\n")
    monkeypatch.chdir(proj)
    assert run(cli, ["wt", "open", "feat"]) == 0
    assert "  create  proj:feat  (gra)" in capsys.readouterr().out


def test_layout_uses_the_project_harness_unless_overridden(
    proj: Path, launcher: TmuxServer, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    home = tmp_path / "agent-files/projects/proj"
    home.mkdir(parents=True)
    (home / "harness").write_text("topsoil\n")
    pane = launcher.pane("sleep 600", proj / "amber")
    socket = launcher("display-message", "-p", "#{socket_path}")
    monkeypatch.setenv("TMUX", f"{socket},1,0")
    monkeypatch.setenv("TMUX_PANE", pane)
    monkeypatch.chdir(proj / "amber")
    assert run(cli, ["wt", "layout"]) == 0
    assert launcher("show-options", "-pqv", "-t", pane, "@ai_tool") == "topsoil"


def test_open_all_opens_every_worktree_and_resumes_with_the_saved_harness(
    proj: Path,
    launcher: TmuxServer,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (proj / ".git/worktrees/amber/ai-launch").write_text("harness=grok\nmodel=\neffort=\n")
    monkeypatch.chdir(proj)
    assert run(cli, ["wt", "open", "--all"]) == 0
    assert capsys.readouterr().out == ("  create  proj:feat  (gra)\n  create  proj:main  (cca)\n")
    windows = roster.windows()
    assert set(windows) == {str(proj / "amber"), str(proj / "main")}
    agent = window_panes(launcher, windows[str(proj / "amber")])[0]
    assert "grok --always-approve --trust" in harness_args(launcher, agent, "grok")
    assert run(cli, ["wt", "open", "--all", "main"]) == 64


# ─── layout ───────────────────────────────────────────────────────────────────


def test_layout_splits_the_calling_pane(
    proj: Path, launcher: TmuxServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    pane = launcher.pane("sleep 600", proj / "amber")
    socket = launcher("display-message", "-p", "#{socket_path}")
    monkeypatch.setenv("TMUX", f"{socket},1,0")
    monkeypatch.setenv("TMUX_PANE", pane)
    monkeypatch.chdir(proj / "amber")
    assert run(cli, ["wt", "layout", "--k9s", "-t", "oc", "fix", "it"]) == 0
    window = launcher("display-message", "-p", "-t", pane, "#{window_id}")
    assert len(window_panes(launcher, window)) == 4
    args = harness_args(launcher, pane, "opencode")
    assert args.endswith("opencode --auto --prompt=fix it")
    assert run(cli, ["wt", "layout"]) == 1


# ─── close ────────────────────────────────────────────────────────────────────


def test_close_a_worktree_whose_work_is_merged(
    proj: Path,
    launcher: TmuxServer,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    amber = proj / "amber"
    pane = launcher.pane("sleep 600", amber, ai_wt=str(amber))
    window = launcher("display-message", "-p", "-t", pane, "#{window_id}")
    monkeypatch.chdir(proj / "main")
    assert run(cli, ["wt", "close", "feat"]) == 0
    assert (
        capsys.readouterr().out
        == "feat: ok (in main)\nclosed feat (deleted branch feat, was "
        + (git("rev-parse", "--short", "main", cwd=proj) + ")\n")
    )
    assert not amber.exists()
    assert window not in launcher("list-windows", "-a", "-F", "#{window_id}")


def test_close_deletes_the_other_branches_the_worktree_used(
    proj: Path,
    launcher: TmuxServer,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    amber, main = proj / "amber", proj / "main"
    git("switch", "-q", "-c", "first", "main", cwd=amber)
    first = commit(amber, "a", "a\n", "a")
    git("merge", "-q", "--squash", "first", cwd=main)
    git("commit", "-qm", "squash first", cwd=main)
    git("switch", "-q", "-c", "wip", "main", cwd=amber)
    commit(amber, "w", "w\n", "w")
    git("switch", "-q", "-c", "held", "main", cwd=amber)
    git("switch", "-q", "-c", "second", "main", cwd=amber)
    git("worktree", "add", "-q", proj / "calm", "held", cwd=proj)
    git("branch", "unrelated", "main", cwd=proj)
    short = git("rev-parse", "--short", "main", cwd=proj)
    monkeypatch.chdir(main)
    assert run(cli, ["wt", "close", "second"]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == (
        f"closed second (deleted branch second, was {short}; "
        f"deleted branch feat, was {git('rev-parse', '--short', 'main~1', cwd=proj)}; "
        f"deleted branch first, was {first[:7]}; "
        "kept branch held: checked out in calm; "
        "kept branch wip: 1 commit(s) exist only there)"
    )
    left = git("for-each-ref", "--format=%(refname:short)", "refs/heads", cwd=proj).split()
    assert left == ["held", "main", "unrelated", "wip"]


def test_close_merged_keeps_an_earlier_branch_that_is_only_on_origin(
    proj: Path,
    launcher: TmuxServer,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    amber = proj / "amber"
    commit(amber, "a", "a\n", "a")
    git("push", "-q", "origin", "feat", cwd=amber)
    git("switch", "-q", "--detach", "main", cwd=amber)
    monkeypatch.chdir(proj / "main")
    assert run(cli, ["wt", "close", "--merged", "amber"]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == (
        "closed amber (kept branch feat: not merged into main)"
    )
    assert git("rev-parse", "refs/heads/feat", cwd=proj)


def test_close_refuses_unmerged_work_and_parks_or_discards_it(
    proj: Path,
    launcher: TmuxServer,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    commit(proj / "amber", "a", "a\n", "a")
    git("worktree", "add", "-q", "-b", "gone", proj / "calm", "main", cwd=proj)
    commit(proj / "calm", "c", "c\n", "c")
    monkeypatch.chdir(proj / "main")
    assert run(cli, ["wt", "close", "feat"]) == 1
    err = capsys.readouterr().err
    assert "feat: refused" in err
    assert "1 commit(s) exist only here, not in main, another branch, or origin" in err
    assert run(cli, ["wt", "close", "--merged", "--park", "feat"]) == 64
    assert run(cli, ["wt", "close", "feat", "gone"]) == 1
    assert run(cli, ["wt", "close", "--park", "-y", "feat"]) == 0
    out = capsys.readouterr().out
    assert "feat: ok (pushes to origin/feat first)\npushed feat to origin\n" in out
    assert git("rev-parse", "refs/heads/feat", cwd=proj.parent / "proj-origin.git")
    assert not (proj / "amber").exists()
    monkeypatch.setattr(sys, "stdin", Terminal("y\n"))
    assert run(cli, ["wt", "close", "--discard", "gone"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("gone: ok (discards 1 commit(s))\n")
    assert "closed gone" in out
    assert not (proj / "calm").exists()


def test_the_close_picker_refuses_rows_and_previews_each_worktree(
    proj: Path, tmux_absent: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, Any] = {}

    def pick_many(
        prompt: str,
        options: list[str],
        selected: set[int] | None = None,
        *,
        refused: Collection[int] = (),
        previews: Sequence[str] | None = None,
    ) -> list[int]:
        seen.update(options=options, refused=refused, previews=previews)
        return []

    monkeypatch.setattr(ui, "interactive", lambda: True)
    monkeypatch.setattr(ui, "pick_many", pick_many)
    monkeypatch.chdir(proj / "main")
    assert run(cli, ["wt", "close"]) == 0
    assert seen["options"] == [
        "feat  amber  no session  can close",
        "main  main  no session  refused: you are in it; wtx closes it",
    ]
    assert set(seen["refused"]) == {1}
    preview = subprocess.run(
        ["sh", "-c", seen["previews"][0]], capture_output=True, text=True, check=True
    ).stdout
    assert preview.startswith("## feat")
    assert "\n\n" in preview
    assert preview.rstrip().splitlines()[-1].endswith(" one")


def _hold_db(proj: Path, wt: Path) -> Path:
    claims = proj / ".git/orchestrate/claims"
    claims.mkdir(parents=True, exist_ok=True)
    (claims / "state.json").write_text(
        json.dumps(
            {
                "holders": {"db": {"wt": str(wt), "branch": "feat", "acked_at": 1}},
                "queue": [],
                "seq": 0,
                "log": [],
            }
        )
    )
    return claims / "state.json"


def test_a_failed_removal_keeps_the_worktrees_claims(
    proj: Path,
    launcher: TmuxServer,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from dotcli.core import proc

    ledger = _hold_db(proj, proj / "amber")
    real = proc.run

    def run_cmd(cmd: Sequence[object], **kwargs: Any) -> int:
        if "remove" in [str(c) for c in cmd]:
            return 1
        return real(cmd, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(proc, "run", run_cmd)
    monkeypatch.chdir(proj / "main")
    assert run(cli, ["wt", "close", "amber"]) == 1
    assert "the worktree and its claims remain" in capsys.readouterr().err
    assert list(json.loads(ledger.read_text())["holders"]) == ["db"]
    monkeypatch.setattr(proc, "run", real)
    assert run(cli, ["wt", "close", "amber"]) == 0
    assert json.loads(ledger.read_text())["holders"] == {}


def test_closing_the_last_worktree_frees_its_claims(
    proj: Path,
    launcher: TmuxServer,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    git("worktree", "remove", proj / "main", cwd=proj)
    claims = proj / ".git/orchestrate/claims"
    claims.mkdir(parents=True)
    wt = str(proj / "amber")
    (claims / "state.json").write_text(
        json.dumps(
            {
                "holders": {"db": {"wt": wt, "branch": "feat", "acked_at": 1}},
                "queue": [{"id": 1, "wt": wt, "branch": "feat", "res": ["web"], "note": ""}],
                "seq": 1,
                "log": [],
            }
        )
    )
    monkeypatch.chdir(proj)
    assert run(cli, ["wt", "close", "amber"]) == 0
    out = capsys.readouterr().out
    assert "freed: db\nno longer waiting for web\n" in out
    state = json.loads((claims / "state.json").read_text())
    assert (state["holders"], state["queue"]) == ({}, [])


def test_close_here_closes_from_a_detached_job(
    proj: Path,
    launcher: TmuxServer,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    dotfiles = tmp_path / "dotfiles"
    (dotfiles / "bin").mkdir(parents=True)
    (dotfiles / "bin/dot").write_text(
        f'#!/bin/sh\nexec {sys.executable} -c "from dotcli.main import main; main()" "$@"\n'
    )
    (dotfiles / "bin/dot").chmod(0o755)
    monkeypatch.setenv("DOTFILES_DIR", str(dotfiles))
    amber = proj / "amber"
    pane = launcher.pane("sleep 600", amber, ai_wt=str(amber))
    window = launcher("display-message", "-p", "-t", pane, "#{window_id}")
    socket = launcher("display-message", "-p", "#{socket_path}")
    monkeypatch.setenv("TMUX", f"{socket},1,0")
    monkeypatch.setenv("TMUX_PANE", pane)
    monkeypatch.chdir(amber)
    assert run(cli, ["wt", "close", "--here", "-y"]) == 0
    log = proj / ".git/orchestrate/close-amber.log"
    assert capsys.readouterr().out == f"closing amber in a moment; result in {log}\n"
    assert launcher("show-options", "-wqv", "-t", window, "@wt_closing") == "1"
    wait(lambda: log.exists() and "closed feat" in log.read_text(), "the close log")
    wait(lambda: window not in launcher("list-windows", "-a", "-F", "#{window_id}"), "the kill")
    assert not amber.exists()
