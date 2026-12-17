"""Claims against a real project's ledger, with the live sessions given."""

from __future__ import annotations

import fcntl
import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from dotcli.agent import claims
from dotcli.agent.claims import Claims
from dotcli.core.errors import LOCK_BUSY, DotError
from dotcli.projects.project import Project
from tests.git_fixtures import git


@pytest.fixture
def ledger(proj: Path, monkeypatch: pytest.MonkeyPatch) -> Claims:
    monkeypatch.setattr(claims, "_now", lambda: 100)
    return Claims(Project.detect(proj / "amber"))


def wt(proj: Path, name: str) -> str:
    return str(proj / name)


def state(proj: Path) -> dict[str, Any]:
    return json.loads((proj / ".git/orchestrate/claims/state.json").read_text())


def test_an_empty_ledger(ledger: Claims) -> None:
    assert ledger.read() == {"holders": {}, "queue": [], "seq": 0, "log": []}
    assert ledger.status({}) == "no claims held"


def test_take_a_free_resource(ledger: Claims, proj: Path) -> None:
    amber = wt(proj, "amber")
    assert ledger.take(amber, "feat", "", ["web", "db", "db"], live=[amber]) == (
        ["held: web,db,db"],
        0,
    )
    assert state(proj) == {
        "holders": {
            "db": {
                "wt": amber,
                "branch": "feat",
                "since": 100,
                "note": "",
                "granted_at": 100,
                "acked_at": 100,
            },
            "web": {
                "wt": amber,
                "branch": "feat",
                "since": 100,
                "note": "",
                "granted_at": 100,
                "acked_at": 100,
            },
        },
        "queue": [],
        "seq": 1,
        "log": [],
    }
    raw = (proj / ".git/orchestrate/claims/state.json").read_text()
    assert raw.endswith("}\n") and "\n" not in raw[:-1]


def test_take_what_another_holds_queues(ledger: Claims, proj: Path) -> None:
    amber, cobalt = wt(proj, "amber"), wt(proj, "cobalt")
    ledger.take(cobalt, "cobalt", "deploy", ["db"], live=[cobalt])
    assert ledger.take(amber, "feat", "", ["db"], live=[amber]) == (
        ["queued at position 1 for db"],
        2,
    )
    assert state(proj)["queue"] == [
        {"id": 2, "wt": amber, "branch": "feat", "res": ["db"], "note": "", "at": 100}
    ]
    assert ledger.take(amber, "feat", "", ["db"], live=[amber]) == (
        ["queued at position 1 for db"],
        2,
    )
    assert state(proj)["seq"] == 2


def test_waiting_while_holding_gets_a_note(ledger: Claims, proj: Path) -> None:
    amber, cobalt = wt(proj, "amber"), wt(proj, "cobalt")
    ledger.take(cobalt, "cobalt", "", ["db"], live=[cobalt])
    ledger.take(amber, "feat", "", ["web"], live=[amber])
    lines, code = ledger.take(amber, "feat", "", ["db"], live=[amber, cobalt])
    assert code == 2
    assert lines == [
        "queued at position 1 for db\nnote: still holding web while waiting; a session waiting"
        " for those cannot proceed, so free what you can or take everything in one call"
    ]


def test_free_hands_over_to_the_next_waiter(ledger: Claims, proj: Path) -> None:
    amber, cobalt = wt(proj, "amber"), wt(proj, "cobalt")
    ledger.take(amber, "feat", "", ["db"], live=[amber])
    ledger.take(cobalt, "old-label", "", ["db"], live=[cobalt])
    labels = {cobalt: "cobalt", amber: "feat"}
    assert ledger.free(amber, "feat", ["db"], live=[amber, cobalt], labels=labels) == [
        "freed: db",
        "granted db to cobalt — tell that session it is its turn",
    ]
    holder = state(proj)["holders"]["db"]
    assert (holder["wt"], holder["granted_at"], holder["acked_at"]) == (cobalt, 100, None)


def test_take_reports_grants_with_the_stored_label(ledger: Claims, proj: Path) -> None:
    amber, cobalt, main = wt(proj, "amber"), wt(proj, "cobalt"), wt(proj, "main")
    ledger.take(amber, "feat", "", ["db"], live=[amber])
    ledger.take(cobalt, "old-label", "", ["db", "web"], live=[cobalt])
    ledger.free(amber, "feat", ["db"], live=[amber], labels={})
    lines, code = ledger.take(main, "main", "", ["dns"], live=[main, cobalt])
    assert (lines, code) == (
        ["held: dns", "granted db,web to old-label — tell that session it is its turn"],
        0,
    )


def test_free_what_another_holds_needs_force(ledger: Claims, proj: Path) -> None:
    amber, cobalt = wt(proj, "amber"), wt(proj, "cobalt")
    ledger.take(cobalt, "cobalt", "", ["db"], live=[cobalt])
    with pytest.raises(DotError, match=r"claim free: held by another worktree: db \(use --force\)"):
        ledger.free(amber, "feat", ["db", "web"], live=[amber], labels={})
    assert ledger.free(amber, "feat", ["db"], force=True, live=[amber], labels={}) == ["freed: db"]
    assert state(proj)["log"] == [{"at": 100, "forced_by": "feat", "res": "db", "from": "cobalt"}]
    assert state(proj)["holders"] == {}


def test_free_all_drops_holds_and_requests(ledger: Claims, proj: Path) -> None:
    amber, cobalt = wt(proj, "amber"), wt(proj, "cobalt")
    ledger.take(cobalt, "cobalt", "", ["db"], live=[cobalt])
    ledger.take(amber, "feat", "", ["web"], live=[amber])
    ledger.take(amber, "feat", "", ["db"], live=[amber])
    assert ledger.free(amber, "feat", [], all=True, live=[amber], labels={}) == [
        "freed: web",
        "no longer waiting for db",
    ]
    st = state(proj)
    assert (list(st["holders"]), st["queue"]) == (["db"], [])
    assert ledger.free(amber, "feat", ["nope"], live=[amber], labels={}) == ["nothing to free"]


def test_the_log_keeps_the_last_fifty(ledger: Claims, proj: Path) -> None:
    amber, cobalt = wt(proj, "amber"), wt(proj, "cobalt")
    for i in range(52):
        ledger.take(cobalt, "cobalt", "", [f"r{i}"], live=[cobalt])
        ledger.free(amber, "feat", [f"r{i}"], force=True, live=[amber], labels={})
    log = state(proj)["log"]
    assert len(log) == 50 and log[0]["res"] == "r2"


def test_gc_drops_removed_worktrees_and_hands_over(ledger: Claims, proj: Path) -> None:
    amber, cobalt = wt(proj, "amber"), wt(proj, "cobalt")
    ledger.take(cobalt, "cobalt", "", ["db"], live=[cobalt])
    ledger.take(amber, "feat", "", ["db"], live=[amber])
    shutil.rmtree(proj / "cobalt")
    git("worktree", "prune", cwd=proj)
    assert ledger.gc(live=[amber], labels={amber: "feat"}) == [
        "granted db to feat — tell that session it is its turn"
    ]
    assert state(proj)["holders"]["db"]["wt"] == amber


def test_bump_moves_a_waiter_to_the_front(ledger: Claims, proj: Path) -> None:
    amber, cobalt, main = wt(proj, "amber"), wt(proj, "cobalt"), wt(proj, "main")
    ledger.take(main, "main", "", ["db"], live=[main])
    ledger.take(amber, "feat", "", ["db"], live=[amber])
    ledger.take(cobalt, "cobalt", "", ["db"], live=[cobalt])
    assert ledger.bump(cobalt, "cobalt", live=[], labels={}) == []
    assert [e["wt"] for e in state(proj)["queue"]] == [cobalt, amber]
    with pytest.raises(DotError, match="claim bump: main is not waiting for anything"):
        ledger.bump(main, "main", live=[], labels={})


def test_check_acknowledges_a_grant(ledger: Claims, proj: Path) -> None:
    amber, cobalt = wt(proj, "amber"), wt(proj, "cobalt")
    ledger.take(amber, "feat", "", ["db"], live=[amber])
    ledger.take(cobalt, "cobalt", "", ["db"], live=[cobalt])
    ledger.free(amber, "feat", ["db"], live=[cobalt], labels={})
    labels = {cobalt: "cobalt"}
    assert ledger.check(amber, ["db", "web"], labels) == [
        "db: held by cobalt",
        "web: free (take it first)",
    ]
    assert state(proj)["holders"]["db"]["acked_at"] is None
    assert ledger.check(cobalt, ["db"], labels) == []
    assert state(proj)["holders"]["db"]["acked_at"] == 100


def test_wait_when_not_waiting(
    ledger: Claims, proj: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert ledger.wait(wt(proj, "amber"), 5, lambda w: [w]) == 1
    assert capsys.readouterr().out == "not waiting for anything\n"


def test_wait_hands_over_on_its_own_behalf(
    ledger: Claims, proj: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    amber, cobalt = wt(proj, "amber"), wt(proj, "cobalt")
    ledger.take(cobalt, "cobalt", "", ["db"], live=[cobalt])
    ledger.take(amber, "feat", "", ["db"], live=[amber])
    shutil.rmtree(proj / "cobalt")
    git("worktree", "prune", cwd=proj)
    assert ledger.wait(amber, 5, lambda w: [w]) == 0
    assert capsys.readouterr().out == "waiting #1 for db\ngranted\n"
    assert state(proj)["holders"]["db"]["acked_at"] == 100


def test_wait_times_out(ledger: Claims, proj: Path, capsys: pytest.CaptureFixture[str]) -> None:
    amber, cobalt = wt(proj, "amber"), wt(proj, "cobalt")
    ledger.take(cobalt, "cobalt", "", ["db"], live=[cobalt])
    ledger.take(amber, "feat", "", ["db"], live=[amber])
    assert ledger.wait(amber, 0, lambda w: [w]) == 2
    assert capsys.readouterr().out == "waiting #1 for db\nstill waiting\n"


def test_status_lists_holders_and_the_queue(ledger: Claims, proj: Path) -> None:
    amber, cobalt = wt(proj, "amber"), wt(proj, "cobalt")
    ledger.take(cobalt, "old", "deploying", ["db"], live=[cobalt])
    ledger.take(amber, "feat", "", ["db", "web"], live=[amber])
    ledger.take(amber, "feat", "", ["web"], live=[amber])
    assert ledger.status({cobalt: "cobalt"}).split("\n") == [
        "db      held by cobalt    in use  deploying",
        "db,web  waiting #1: feat  queued",
    ]


def test_status_without_holders(ledger: Claims, proj: Path) -> None:
    amber, cobalt = wt(proj, "amber"), wt(proj, "cobalt")
    ledger.take(cobalt, "cobalt", "", ["db"], live=[])
    ledger.take(amber, "feat", "", ["db"], live=[])
    assert ledger.status({}).split("\n") == [
        "no claims held",
        "db              waiting #1: cobalt  queued",
        "db              waiting #2: feat    queued",
    ]


def test_a_busy_lock_exits_75(ledger: Claims, proj: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(claims, "LOCK_TIMEOUT", 0.2)
    lock = proj / ".git/orchestrate/claims/lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    with lock.open("a") as other:
        fcntl.flock(other, fcntl.LOCK_EX)
        with pytest.raises(DotError) as err:
            ledger.gc(live=[], labels={})
    assert err.value.code == LOCK_BUSY


def test_an_unreadable_ledger_is_left_alone(ledger: Claims, proj: Path) -> None:
    file = proj / ".git/orchestrate/claims/state.json"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("{broken")
    with pytest.raises(DotError, match="not valid JSON"):
        ledger.take(wt(proj, "amber"), "feat", "", ["db"], live=[])
    assert file.read_text() == "{broken"


# ─── Resource names from the profile ─────────────────────────────────────────


def commit_profile(proj: Path, text: str) -> None:
    main = proj / "main"
    (main / ".agents").mkdir(exist_ok=True)
    (main / ".agents/profile.md").write_text(text)
    git("add", ".agents/profile.md", cwd=main)
    git("commit", "-qm", "profile", cwd=main)


def test_names_come_from_the_default_branch(proj: Path, capsys: pytest.CaptureFixture[str]) -> None:
    commit_profile(
        proj,
        "# Profile\n- Kind: x\n  -  Shared resources: `web`, db,none, deploy/<service>, web ;"
        " gate: dot agent claim check\n- Shared resources: other\n",
    )
    (proj / "amber/.agents").mkdir()
    (proj / "amber/.agents/profile.md").write_text("- Shared resources: local\n")
    assert claims.names(Project.detect(proj / "amber")) == ["db", "web"]
    assert capsys.readouterr().err == (
        'dot: profile: "deploy/<service>" in Shared resources is not a resource name; ignored\n'
    )


def test_names_fall_back_to_the_worktree_profile(proj: Path) -> None:
    (proj / "amber/.agents").mkdir()
    (proj / "amber/.agents/profile.md").write_text("- Shared resources: local, a.b@c:d+e\n")
    assert claims.names(Project.detect(proj / "amber")) == ["a.b@c:d+e", "local"]
    assert claims.names(Project.detect(proj / "main")) == []


def test_unknown_names_are_refused(proj: Path) -> None:
    project = Project.detect(proj / "amber")
    claims.check_registry(project, ["anything"])
    commit_profile(proj, "- Shared resources: db, web\n")
    claims.check_registry(project, ["db"])
    with pytest.raises(DotError, match=r"claim: unknown resource 'dns' \(known: db web\); add it"):
        claims.check_registry(project, ["db", "dns"])
