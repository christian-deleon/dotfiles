from __future__ import annotations

from pathlib import Path

import pytest

from dotcli.main import cli, run
from tests.git_fixtures import git, make_bare_project, make_clone, write_gitconfig


@pytest.fixture(autouse=True)
def setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    write_gitconfig(Path.home())
    for var in ("GIT_DIR", "GIT_WORK_TREE", "DOT_NO_FETCH", "EDITOR"):
        monkeypatch.delenv(var, raising=False)
    agent_files = tmp_path / "agent-files"
    agent_files.mkdir()
    git("init", "-q", agent_files)
    monkeypatch.setenv("DOT_AGENT_FILES", str(agent_files))
    return agent_files


@pytest.fixture
def clone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = make_clone(tmp_path, "solo")
    monkeypatch.chdir(path)
    return path


def test_the_group_prints_its_menu(capsys: pytest.CaptureFixture[str]) -> None:
    assert run(cli, ["project"]) == 0
    out = capsys.readouterr().out
    for name in ("show", "edit", "init", "link", "unlink", "status", "list", "pull"):
        assert name in out
    for name in ("profile", "default", "dir", "where", "harness"):
        assert name in out


def test_outside_a_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    for args in (["profile"], ["profile", "--path"], ["default"], ["dir"], ["show"], ["where"]):
        assert run(cli, ["project", *args]) == 1
        assert capsys.readouterr().err == "dot: not inside a git repository\n"


def test_status_outside_a_repository_reports_and_succeeds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    assert run(cli, ["project", "status"]) == 0
    assert "Not in a git repository — nothing to report" in capsys.readouterr().err


def test_profile_prints_the_file_byte_for_byte(
    clone: Path, capsysbinary: pytest.CaptureFixture[bytes]
) -> None:
    (clone / ".agents").mkdir()
    (clone / ".agents/profile.md").write_bytes(b"Kind: personal\r\nno newline")
    assert run(cli, ["project", "profile"]) == 0
    captured = capsysbinary.readouterr()
    assert captured.out == b"Kind: personal\r\nno newline"
    assert captured.err == b""
    assert run(cli, ["project", "profile", "--path"]) == 0
    assert capsysbinary.readouterr().out == f"{clone}/.agents/profile.md\n".encode()


def test_no_profile_exits_1_silently(clone: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(cli, ["project", "profile"]) == 1
    assert run(cli, ["project", "profile", "--path"]) == 1
    assert capsys.readouterr() == ("", "")


def test_a_legacy_profile_section_is_printed_with_a_note(
    clone: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (clone / "AGENTS.md").write_text("# X\n## Project profile\n- Kind: work\n\n## Other\n")
    assert run(cli, ["project", "profile"]) == 0
    assert capsys.readouterr() == (
        "## Project profile\n- Kind: work\n",
        "dot: this profile is a section of AGENTS.md; /onboard moves it into its own file\n",
    )
    assert run(cli, ["project", "profile", "--path"]) == 1


def test_profile_rejects_other_arguments(clone: Path) -> None:
    assert run(cli, ["project", "profile", "--bogus"]) == 64


def test_default(clone: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(cli, ["project", "default"]) == 0
    assert capsys.readouterr().out == "main\n"


def test_default_refresh_fetches_and_fast_forwards(
    clone: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    git("checkout", "-qb", "work", cwd=clone)
    seed = tmp_path / "solo-origin-seed"
    (seed / "README").write_text("2\n")
    git("commit", "-qam", "two", cwd=seed)
    git("push", "-q", "origin", "main", cwd=seed)
    assert run(cli, ["project", "default", "--refresh"]) == 0
    assert capsys.readouterr().out == "main\n"
    assert git("rev-parse", "main", cwd=clone) == git("rev-parse", "HEAD", cwd=seed)


def test_default_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = tmp_path / "empty"
    git("init", "-q", "-b", "trunk", repo)
    git("commit", "-q", "--allow-empty", "-m", "x", cwd=repo)
    git("checkout", "-q", "--detach", cwd=repo)
    monkeypatch.chdir(repo)
    assert run(cli, ["project", "default"]) == 1
    assert capsys.readouterr().err == (
        "dot: cannot tell the default branch (git remote set-head origin --auto)\n"
    )


def test_dir_prints_and_creates_the_state_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make_bare_project(tmp_path)
    monkeypatch.chdir(root / "amber")
    assert run(cli, ["project", "dir"]) == 0
    assert capsys.readouterr().out == f"{root}/.git/orchestrate\n"
    assert (root / ".git/orchestrate").is_dir()


def test_show(clone: Path, setup: Path, capsys: pytest.CaptureFixture[str]) -> None:
    home = setup / "projects/solo"
    home.mkdir(parents=True)
    (home / "profile.md").write_text("x\n")
    assert run(cli, ["project", "show"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out == [
        "name            solo",
        f"root            {clone}",
        "layout          clone",
        "default branch  main",
        f"private home    {home}",
        "  AGENTS.md     absent",
        "  profile.md    present",
        "  sandbox/      absent",
        f"profile         {home}/profile.md (private home)",
    ]


def test_show_a_bare_project_without_a_home(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make_bare_project(tmp_path, "athena")
    monkeypatch.chdir(root)
    (root / "main/AGENTS.md").write_text("## Project profile\nx\n")
    assert run(cli, ["project", "show"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert "layout          bare" in out
    assert any(line.startswith("private home") and line.endswith("(missing)") for line in out)
    assert out[-1] == "profile         none"


@pytest.fixture
def no_tmux(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TMUX", raising=False)


@pytest.mark.usefixtures("no_tmux")
def test_where_in_a_plain_clone(clone: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(cli, ["project", "where"]) == 0
    assert capsys.readouterr().out == (
        f"Plain clone at {clone}. This folder is its main checkout, on branch main.\n"
        "No tmux: dot wt new --no-window <branch> makes a worktree in "
        f"{clone}.worktrees and prints its path.\n"
    )


@pytest.mark.usefixtures("no_tmux")
def test_where_in_a_plain_clones_linked_worktree(
    clone: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    tree = tmp_path / "solo.worktrees/calm-otter"
    git("worktree", "add", "-q", "--detach", tree, cwd=clone)
    monkeypatch.chdir(tree)
    assert run(cli, ["project", "where"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == (
        f"Plain clone at {clone}. This folder is a linked worktree of it, {tree}, "
        "on a detached HEAD."
    )


def test_where_in_a_bare_projects_worktree_under_tmux(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make_bare_project(tmp_path, "athena")
    monkeypatch.chdir(root / "amber")
    monkeypatch.setenv("TMUX", "/tmp/tmux-1000/default,1,0")
    assert run(cli, ["project", "where"]) == 0
    assert capsys.readouterr().out == (
        f"Bare project at {root}. This folder is a linked worktree of it, {root}/amber, "
        "on branch feat.\n"
        f"In tmux: dot wt new <branch> makes a worktree in {root} and opens its window.\n"
    )


@pytest.mark.usefixtures("no_tmux")
def test_where_at_a_bare_projects_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make_bare_project(tmp_path, "athena")
    monkeypatch.chdir(root)
    assert run(cli, ["project", "where"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == (
        f"Bare project at {root}. This folder is its root, which has no checkout; "
        "work in one of its worktrees."
    )


def test_edit_opens_the_private_home(
    clone: Path, setup: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    record = tmp_path / "edited"
    editor = tmp_path / "ed"
    editor.write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" > {record}\nexit 3\n')
    editor.chmod(0o755)
    monkeypatch.setenv("EDITOR", f"{editor} --wait")
    assert run(cli, ["project", "edit"]) == 1
    assert not record.exists()
    assert not (setup / "projects").exists()
    (setup / "projects/solo").mkdir(parents=True)
    assert run(cli, ["project", "edit"]) == 3
    assert record.read_text() == f"--wait\n{setup / 'projects/solo'}\n"


def test_link_list_status_unlink(
    clone: Path, setup: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(cli, ["project", "link", "solo"]) == 1
    assert run(cli, ["project", "link"]) == 0
    assert run(cli, ["project", "init"]) == 0
    assert (clone / "AGENTS.md").is_symlink()
    capsys.readouterr()
    assert run(cli, ["project", "list"]) == 0
    assert capsys.readouterr().out == "  solo\n"
    assert run(cli, ["project", "status"]) == 0
    assert "✓ AGENTS.md" in capsys.readouterr().out
    assert run(cli, ["project", "unlink"]) == 0
    assert not (clone / "AGENTS.md").exists()
