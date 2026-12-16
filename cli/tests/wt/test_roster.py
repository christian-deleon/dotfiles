from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from dotcli.core.errors import DotError
from dotcli.projects.project import Project
from dotcli.wt import roster
from dotcli.wt.launch import Launch
from tests.conftest import TmuxServer
from tests.git_fixtures import git
from tests.wt.conftest import wait_for_command

KEYS = [
    "branch",
    "name",
    "path",
    "detached",
    "dirty",
    "has_conflicts",
    "ahead",
    "behind",
    "rebase_conflicts",
    "integrated",
    "state",
    "fresh",
    "operation",
    "default_branch",
    "claims",
    "unacked_grants",
    "queued",
    "launch",
    "window_id",
    "session",
]


def by_name(entries: list[roster.Entry]) -> dict[str, roster.Entry]:
    return {e.name: e for e in entries}


def facts(e: roster.Entry) -> tuple[object, ...]:
    return (
        e.branch,
        e.detached,
        e.dirty,
        e.has_conflicts,
        e.ahead,
        e.behind,
        e.rebase_conflicts,
        e.integrated,
        e.state,
        e.fresh,
        e.operation,
    )


def test_git_facts_of_each_worktree(project: Path, tmux_absent: Path) -> None:
    entries = by_name(roster.load(Project.detect(project / "main")))
    assert set(entries) == {"main", "amber", "fresh", "sq", "cf", "stuck", "gone"}
    assert facts(entries["main"]) == (
        "main",
        False,
        False,
        False,
        0,
        0,
        False,
        "ancestor",
        "empty",
        False,
        None,
    )
    assert facts(entries["amber"]) == (
        "feat",
        False,
        False,
        False,
        1,
        2,
        False,
        None,
        None,
        False,
        None,
    )
    assert facts(entries["fresh"]) == (
        None,
        True,
        True,
        False,
        0,
        2,
        False,
        "ancestor",
        "integrated",
        True,
        None,
    )
    assert facts(entries["sq"]) == (
        "sq",
        False,
        False,
        False,
        1,
        2,
        False,
        "patch",
        "integrated",
        False,
        None,
    )
    assert facts(entries["cf"]) == ("cf", False, False, False, 1, 2, True, None, None, False, None)
    stuck = entries["stuck"]
    assert (stuck.dirty, stuck.has_conflicts, stuck.operation) == (True, True, "rebase")
    gone = entries["gone"]
    assert facts(gone) == ("gone", False, None, False, None, None, False, None, None, None, None)
    assert gone.path == project / "gone"
    assert all(e.default_branch == "main" for e in entries.values())
    assert all(e.session is None and e.window_id is None for e in entries.values())


def test_a_worktree_that_only_switched_is_fresh(project: Path, tmux_absent: Path) -> None:
    git("worktree", "add", "-q", "-b", "new", project / "new", "main", cwd=project)
    git("switch", "-q", "--detach", "HEAD", cwd=project / "new")
    assert by_name(roster.load(Project.detect(project)))["new"].fresh is True


def test_fast_skips_status_and_merge_checks(project: Path, tmux_absent: Path) -> None:
    entries = by_name(roster.load(Project.detect(project), fast=True))
    for entry in entries.values():
        assert facts(entry)[1:] == (
            entry.branch is None,
            None,
            False,
            None,
            None,
            False,
            None,
            None,
            None,
            None,
        )


def test_paths_are_physical(project: Path, tmp_path: Path, tmux_absent: Path) -> None:
    link = tmp_path / "link"
    link.symlink_to(project)
    git("worktree", "add", "-q", "--detach", link / "via", "main", cwd=project)
    via = by_name(roster.load(Project.detect(project)))["via"]
    assert via.path == project / "via"


def test_claims_and_launch_settings(project: Path, tmux_absent: Path) -> None:
    amber = str(project / "amber")
    ledger = {
        "holders": {
            "db": {"wt": amber, "branch": "feat", "granted_at": 5, "acked_at": None},
            "api": {"wt": amber, "branch": "feat", "granted_at": None, "acked_at": None},
            "web": {"wt": str(project / "cf"), "branch": "cf"},
        },
        "queue": [{"id": 1, "wt": amber, "res": ["web", "dns"]}],
        "seq": 1,
        "log": [],
    }
    claims = project / ".git/orchestrate/claims"
    claims.mkdir(parents=True)
    (claims / "state.json").write_text(json.dumps(ledger))
    (project / ".git/worktrees/amber/ai-launch").write_text("harness=claude\nmodel=opus\neffort=\n")
    entry = by_name(roster.load(Project.detect(project)))["amber"]
    assert entry.claims == ["db", "api"]
    assert entry.unacked_grants == ["db"]
    assert entry.queued == ["web", "dns"]
    assert entry.launch == Launch("claude", "opus", None)


def test_json_keeps_the_wto_schema(project: Path, tmux_absent: Path) -> None:
    entries = roster.load(Project.detect(project))
    out = roster.as_json(entries)
    assert [list(e) for e in out] == [KEYS] * len(entries)
    with_files = roster.as_json(entries, roster.conflict_files(entries, project))
    assert all(list(e) == [*KEYS, "conflict_files"] for e in with_files)
    files = {e["name"]: e["conflict_files"] for e in with_files}
    assert files["cf"] == ["README"]
    assert files["amber"] is None


def test_resolve_by_path_branch_or_folder(project: Path, tmux_absent: Path) -> None:
    entries = roster.load(Project.detect(project))
    assert roster.resolve(entries, str(project / "amber"), "send").name == "amber"
    assert roster.resolve(entries, "feat", "send").name == "amber"
    assert roster.resolve(entries, "fresh", "send").name == "fresh"
    with pytest.raises(DotError, match="send: no worktree for 'nope'"):
        roster.resolve(entries, "nope", "send")
    git("worktree", "add", "-q", "-b", "amber", project / "other", "main", cwd=project)
    entries = roster.load(Project.detect(project))
    with pytest.raises(DotError, match=r"send: 'amber' names more than one worktree \("):
        roster.resolve(entries, "amber", "send")
    assert roster.resolve(entries, str(project / "amber"), "send").branch == "feat"


def test_labels_name_worktrees_by_branch_or_folder(project: Path) -> None:
    labels = roster.labels(Project.detect(project))
    assert labels[str(project / "amber")] == "feat"
    assert labels[str(project / "fresh")] == "fresh"


# ─── Sessions ─────────────────────────────────────────────────────────────────


def test_a_tagged_live_session(project: Path, tmux_server: TmuxServer, stubs: Path) -> None:
    amber = project / "amber"
    now = int(time.time())
    pane = tmux_server.pane(
        f"{stubs}/claude --permission-mode bypassPermissions",
        amber,
        ai_tool="claude",
        ai_wt=str(amber),
        ai_state="idle",
        ai_state_at=str(now - 120),
        ai_session="ses_1",
    )
    tmux_server("set-option", "-w", "-t", pane, "@ai_title", "#3 fix")
    tmux_server("rename-window", "-t", pane, "agent")
    wait_for_command(tmux_server, pane, "claude")
    entry = by_name(roster.load(Project.detect(project)))["amber"]
    window = tmux_server("display-message", "-p", "-t", pane, "#{window_id}")
    name = tmux_server("display-message", "-p", "-t", pane, "#{session_name}:#{window_name}")
    assert entry.window_id == window
    session = entry.session
    assert session is not None
    assert (session.pane, session.window, session.tool, session.state) == (
        pane,
        name,
        "claude",
        "idle",
    )
    assert session.state_age is not None and 120 <= session.state_age < 140
    assert (session.auto_approve, session.running, session.tagged) == (True, True, True)
    assert (session.opencode_session, session.title) == ("ses_1", "#3 fix")


def test_an_untagged_harness_and_a_sandboxed_one(
    project: Path, tmux_server: TmuxServer, stubs: Path
) -> None:
    grok = tmux_server.pane(f"{stubs}/grok", project / "main")
    sandboxed = tmux_server.pane(
        f"{stubs}/sbx exec -it -w /work proj-box /exp/sbx/guest/launch agy -x",
        project / "fresh",
    )
    wait_for_command(tmux_server, grok, "grok")
    wait_for_command(tmux_server, sandboxed, "sbx")
    entries = by_name(roster.load(Project.detect(project)))
    session = entries["main"].session
    assert session is not None
    assert (session.tool, session.state, session.running, session.tagged) == (
        "grok",
        "unknown",
        True,
        False,
    )
    assert (session.auto_approve, session.state_age, session.title) == (False, None, None)
    assert entries["main"].window_id is None
    session = entries["fresh"].session
    assert session is not None
    assert (session.pane, session.tool, session.state, session.running) == (
        sandboxed,
        "agy",
        "unknown",
        True,
    )


def test_a_sandbox_shell_is_no_agent_session(
    project: Path, tmux_server: TmuxServer, stubs: Path
) -> None:
    shell = tmux_server.pane(
        f"{stubs}/sbx exec -it -w /work proj-box /exp/sbx/guest/launch shell bash -l",
        project / "fresh",
    )
    wait_for_command(tmux_server, shell, "sbx")
    assert by_name(roster.load(Project.detect(project)))["fresh"].session is None


def test_a_live_session_beats_a_leftover_pane(
    project: Path, tmux_server: TmuxServer, stubs: Path
) -> None:
    amber = str(project / "amber")
    tmux_server.pane("sleep 600", project / "amber", ai_tool="claude", ai_wt=amber)
    live = tmux_server.pane(
        f"{stubs}/claude", project / "amber", ai_tool="claude", ai_wt=amber, ai_state="working"
    )
    wait_for_command(tmux_server, live, "claude")
    session = by_name(roster.load(Project.detect(project)))["amber"].session
    assert session is not None
    assert (session.pane, session.state, session.running) == (live, "working", True)


def test_a_tagged_pane_without_a_harness_has_exited(project: Path, tmux_server: TmuxServer) -> None:
    amber = str(project / "amber")
    tmux_server.pane("sleep 600", project / "amber", ai_tool="claude", ai_wt=amber)
    session = by_name(roster.load(Project.detect(project)))["amber"].session
    assert session is not None
    assert (session.tool, session.state, session.running, session.auto_approve) == (
        "claude",
        "exited",
        False,
        None,
    )


def test_plain_shells_are_no_sessions(project: Path, tmux_server: TmuxServer) -> None:
    tmux_server.pane("sleep 600", project / "amber")
    assert by_name(roster.load(Project.detect(project)))["amber"].session is None


def test_windows_maps_tagged_worktrees_to_their_first_window(
    project: Path, tmux_server: TmuxServer
) -> None:
    amber = str(project / "amber")
    first = tmux_server.pane("sleep 600", project / "amber", ai_wt=amber)
    tmux_server.pane("sleep 600", project / "amber", ai_wt=amber)
    tmux_server.pane("sleep 600", project / "main")
    window = tmux_server("display-message", "-p", "-t", first, "#{window_id}")
    assert roster.windows() == {amber: window}


def test_windows_without_tmux(tmux_absent: Path) -> None:
    assert roster.windows() == {}


def test_runs_harness_looks_under_the_pane(
    project: Path, tmux_server: TmuxServer, stubs: Path
) -> None:
    shell = tmux_server.pane("sleep 600", project / "main")
    agent = tmux_server.pane(f"sh -c '{stubs}/grok; true'", project / "main")
    pid = tmux_server("display-message", "-p", "-t", agent, "#{pane_pid}")
    deadline = time.monotonic() + 10
    while not roster.runs_harness(pid):
        assert time.monotonic() < deadline
        time.sleep(0.05)
    assert not roster.runs_harness(tmux_server("display-message", "-p", "-t", shell, "#{pane_pid}"))


def test_reading_the_roster_runs_no_command_the_repository_config_names(
    project: Path, tmp_path: Path, tmux_absent: Path
) -> None:
    marker = tmp_path / "ran"
    script = tmp_path / "fsmonitor.sh"
    script.write_text(f"#!/bin/sh\ntouch {marker}\nexit 1\n")
    script.chmod(0o755)
    git("config", "core.fsmonitor", str(script), cwd=project)
    (project / "amber/a").write_text("changed\n")
    assert by_name(roster.load(Project.detect(project)))["amber"].dirty is True
    assert not marker.exists()
