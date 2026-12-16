"""dot wt ls, each and rebase."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

import pytest

from dotcli.main import cli, run
from tests.conftest import TmuxServer
from tests.git_fixtures import git, make_bare_project
from tests.wt.conftest import commit, wait_for_command


def cells(out: str) -> list[list[str]]:
    return [re.split(r"\s{2,}", line) for line in out.rstrip("\n").split("\n")]


def test_the_group_prints_its_menu(capsys: pytest.CaptureFixture[str]) -> None:
    assert run(cli, ["wt"]) == 0
    out = capsys.readouterr().out
    for name in ("ls", "each", "rebase"):
        assert name in out


def test_ls_prints_a_table(
    tmp_path: Path,
    tmux_absent: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = make_bare_project(tmp_path)
    commit(root / "amber", "a", "a\n", "a")
    git("worktree", "add", "-q", "--detach", root / "fresh", "main", cwd=root)
    commit(root / "fresh", "b", "b\n", "b")
    (root / "main/loose").write_text("x")
    (root / ".git/worktrees/amber/ai-launch").write_text("harness=claude\nmodel=\neffort=high\n")
    claims = root / ".git/orchestrate/claims"
    claims.mkdir(parents=True)
    wt = str(root / "amber")
    (claims / "state.json").write_text(
        json.dumps(
            {
                "holders": {
                    "db": {"wt": wt, "branch": "feat"},
                    "api": {"wt": wt, "branch": "feat"},
                },
                "queue": [{"wt": wt, "res": ["web"]}],
            }
        )
    )
    monkeypatch.chdir(root / "main")
    assert run(cli, ["wt", "ls"]) == 0
    out, err = capsys.readouterr()
    assert cells(out) == [
        [
            "BRANCH",
            "FOLDER",
            "SESSION",
            "TOOL",
            "MODEL",
            "AHEAD",
            "BEHIND",
            "DIRTY",
            "REBASE",
            "CLAIMS",
            "WINDOW",
        ],
        [
            "feat",
            "amber",
            "-",
            "claude",
            "default high",
            "1",
            "0",
            "-",
            "-",
            "db,api waiting: web",
            "-",
        ],
        ["(no branch)", "fresh", "-", "-", "-", "1", "0", "-", "-", "-", "-"],
        ["main", "main", "-", "-", "-", "0", "0", "yes", "-", "-", "-"],
    ]
    assert err == (
        "dot: fresh has 1 commit(s) on no branch; name one there with git switch -c <branch>\n"
    )


def test_ls_shows_sessions_and_rebase_states(
    project: Path,
    tmux_server: TmuxServer,
    stubs: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    pane = tmux_server.pane(
        f"{stubs}/claude",
        project / "amber",
        ai_tool="claude",
        ai_wt=str(project / "amber"),
        ai_state="idle",
        ai_state_at=str(int(time.time()) - 130),
    )
    tmux_server("rename-window", "-t", pane, "agent")
    wait_for_command(tmux_server, pane, "claude")
    monkeypatch.chdir(project)
    assert run(cli, ["wt", "ls"]) == 0
    rows = {row[1]: row for row in cells(capsys.readouterr().out)[1:]}
    assert rows["amber"][2:4] == ["idle 2m", "claude"]
    assert rows["amber"][-1] == "test:agent"
    assert rows["amber"][8] == "clean"
    assert rows["cf"][8] == "conflicts"
    assert rows["stuck"][8] == "rebase"
    assert rows["gone"][5:9] == ["-", "-", "?", "-"]
    assert rows["main"][8] == "-"


def test_ls_json_and_files(
    project: Path,
    tmux_absent: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(project / "main")
    assert run(cli, ["wt", "ls", "--json"]) == 0
    plain = json.loads(capsys.readouterr().out)
    assert {e["name"]: e["has_conflicts"] for e in plain}["stuck"] is True
    assert all("conflict_files" not in e for e in plain)
    assert run(cli, ["wt", "ls", "--json", "--files"]) == 0
    files = {e["name"]: e["conflict_files"] for e in json.loads(capsys.readouterr().out)}
    assert files == {
        "main": None,
        "amber": None,
        "fresh": None,
        "sq": None,
        "cf": ["README"],
        "stuck": None,
        "gone": None,
    }


def test_each_runs_everywhere_and_goes_on(
    project: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(project / "main")
    script = 'basename "$PWD"; [ "${PWD##*/}" != cf ]'
    assert run(cli, ["wt", "each", "--", "sh", "-c", script]) == 1
    out = capfd.readouterr().out
    assert out.startswith(f"\n── feat ({project / 'amber'})\namber\n")
    assert (
        f"\n── gone ({project / 'gone'})\nskipped: folder is gone (git worktree prune drops it)\n"
        in out
    )
    assert f"\n── fresh ({project / 'fresh'})\nfresh\n" in out
    assert out.endswith("\n7 worktree(s): 5 ok, 1 failed, 1 skipped\nfailed: cf (1)\n")


def test_each_reports_a_missing_command(
    project: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(project / "main")
    assert run(cli, ["wt", "each", "no-such-command-x"]) == 1
    out, err = capfd.readouterr()
    assert "failed: feat (127), cf (127), fresh (127), main (127)" in out
    assert "dot: each: no-such-command-x: command not found" in err
    assert run(cli, ["wt", "each"]) == 64


def _short(path: Path, rev: str = "HEAD") -> str:
    return git("rev-parse", "--short", rev, cwd=path)


def test_rebase_all(
    project: Path,
    tmux_absent: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(project)
    amber_before = _short(project / "amber")
    edit, squash = _short(project / "main"), _short(project / "main", "HEAD~1")
    assert run(cli, ["wt", "rebase", "--all"]) == 1
    lines = capsys.readouterr().out.rstrip("\n").split("\n")
    assert lines[0] == "cf: rebase failed, conflicts in README; left as it was"
    assert lines[1:7] == [
        f"feat: rebased 1 commit(s) onto main (HEAD {amber_before} -> {_short(project / 'amber')})",
        "  2 new commit(s) from main:",
        f"    {edit} edit",
        f"    {squash} squash sq",
        "  1 file(s) changed by them:",
        "    M\tREADME",
    ]
    assert lines[7:9] == ["gone: skipped, folder is gone", "main: already on top of main"]
    assert lines[9].startswith("sq: rebased 1 commit(s) onto main (HEAD ")
    assert lines[-3:] == [
        "fresh: skipped, uncommitted changes",
        "stuck: skipped, in the middle of a rebase",
        "3 on top of main, 3 skipped, 1 failed",
    ]
    assert git("status", "--porcelain", cwd=project / "cf") == ""


def test_rebase_this_worktree_or_named_ones(
    project: Path,
    tmux_absent: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (project / "fresh/scratch").unlink()
    monkeypatch.chdir(project / "fresh")
    before = _short(project / "fresh")
    assert run(cli, ["wt", "rebase"]) == 0
    assert capsys.readouterr().out.split("\n")[0] == (
        f"fresh: moved to the latest main (HEAD {before} -> {_short(project / 'main')})"
    )
    assert run(cli, ["wt", "rebase", "main", "gone"]) == 0
    assert capsys.readouterr().out == (
        "main: already on top of main\ngone: skipped, folder is gone\n"
        "1 on top of main, 1 skipped, 0 failed\n"
    )
    git("commit", "-q", "--allow-empty", "-m", "own", cwd=project / "fresh")
    commit(project / "main", "c", "c\n", "c")
    assert run(cli, ["wt", "rebase", "fresh"]) == 0
    assert capsys.readouterr().out == (
        "fresh: skipped, detached with 1 commit(s) of its own; name a branch first\n"
    )


def test_rebase_argument_errors(
    project: Path,
    tmux_absent: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(project)
    assert run(cli, ["wt", "rebase"]) == 64
    assert "rebase: name worktrees or pass --all when outside a session folder" in (
        capsys.readouterr().err
    )
    assert run(cli, ["wt", "rebase", "--all", "main"]) == 64
    assert "rebase: give --all or names, not both" in capsys.readouterr().err
    assert run(cli, ["wt", "rebase", "nope"]) == 1
    assert capsys.readouterr().err == "dot: rebase: no worktree for 'nope'\n"


def test_rebase_skips_busy_agents_and_notifies_moved_ones(
    project: Path,
    tmux_server: TmuxServer,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    receiver = tmp_path / "receiver"
    receiver.mkdir()
    (receiver / "claude").write_text(
        '#!/bin/sh\nexec 3>"$1"\nwhile IFS= read -r l; do echo "$l" >&3; done\n'
    )
    (receiver / "claude").chmod(0o755)
    got = tmp_path / "got"
    idle = tmux_server.pane(
        f"{receiver}/claude {got}",
        project / "amber",
        ai_tool="claude",
        ai_wt=str(project / "amber"),
        ai_state="idle",
    )
    busy = tmux_server.pane(
        f"{receiver}/claude {tmp_path / 'other'}",
        project / "sq",
        ai_tool="claude",
        ai_wt=str(project / "sq"),
        ai_state="working",
    )
    wait_for_command(tmux_server, idle, "claude")
    wait_for_command(tmux_server, busy, "claude")
    monkeypatch.chdir(project / "main")
    assert run(cli, ["wt", "rebase", "--notify", "feat", "sq"]) == 0
    out = capsys.readouterr().out.split("\n")
    head = _short(project / "amber")
    assert out[0].startswith("feat: rebased 1 commit(s) onto main")
    assert "  notify feat: sent (claude, idle)" in out
    assert "sq: skipped, its agent is working" in out
    deadline = time.monotonic() + 10
    while "edit them." not in (got.read_text() if got.exists() else ""):
        assert time.monotonic() < deadline
        time.sleep(0.05)
    assert got.read_text() == (
        "[session message · from proj/main (session) · agent notice]\n"
        f"dot wt rebase rebased 1 commit(s) onto main in this worktree; HEAD is now {head}. "
        "Files you read before this may have changed: read them again before you edit them.\n"
    )
