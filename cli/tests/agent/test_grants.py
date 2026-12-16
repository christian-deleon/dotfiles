"""The grant pass on its own: which waiters get what, in queue order."""

from __future__ import annotations

from typing import Any

from dotcli.agent.claims import Grant, grant_pass

A, B, C, H = "/p/a", "/p/b", "/p/c", "/p/h"
EXIST = [A, B, C, H]


def held(wt: str, branch: str = "x") -> dict[str, Any]:
    return {"wt": wt, "branch": branch, "since": 1, "note": "", "granted_at": None, "acked_at": 1}


def waiting(id: int, wt: str, *res: str, branch: str = "w") -> dict[str, Any]:
    return {"id": id, "wt": wt, "branch": branch, "res": list(res), "note": "", "at": 1}


def ledger(holders: dict[str, Any], queue: list[dict[str, Any]]) -> dict[str, Any]:
    return {"holders": holders, "queue": queue, "seq": len(queue), "log": []}


def test_free_resources_go_to_live_waiters_in_order() -> None:
    st, grants = grant_pass(
        ledger({}, [waiting(1, A, "db", branch="a"), waiting(2, B, "db", "web", branch="b")]),
        exist=EXIST,
        live=[A, B],
        now=9,
    )
    assert grants == [Grant("a", A, ["db"])]
    assert st["holders"] == {
        "db": {"wt": A, "branch": "a", "since": 9, "note": "", "granted_at": 9, "acked_at": None}
    }
    assert [e["id"] for e in st["queue"]] == [2]
    assert list(st) == ["holders", "queue", "seq", "log"]


def test_a_waiter_without_a_session_keeps_its_place_and_reserves_nothing() -> None:
    st, grants = grant_pass(
        ledger({}, [waiting(1, A, "db"), waiting(2, B, "db", branch="b")]),
        exist=EXIST,
        live=[B],
        now=9,
    )
    assert grants == [Grant("b", B, ["db"])]
    assert [e["id"] for e in st["queue"]] == [1]


def test_an_earlier_live_waiter_reserves_what_it_wants() -> None:
    st, grants = grant_pass(
        ledger({"x": held(H)}, [waiting(1, A, "x", "y"), waiting(2, B, "y")]),
        exist=EXIST,
        live=[A, B],
        now=9,
    )
    assert grants == []
    assert [e["id"] for e in st["queue"]] == [1, 2]
    assert set(st["holders"]) == {"x"}


def test_a_reservation_that_would_deadlock_is_not_honoured() -> None:
    st, grants = grant_pass(
        ledger({"z": held(B)}, [waiting(1, A, "y", "z"), waiting(2, B, "y", branch="b")]),
        exist=EXIST,
        live=[A, B],
        now=9,
    )
    assert grants == [Grant("b", B, ["y"])]
    assert st["holders"]["y"]["wt"] == B
    assert [e["id"] for e in st["queue"]] == [1]


def test_a_waiter_is_not_blocked_by_its_own_earlier_request() -> None:
    st, grants = grant_pass(
        ledger({"x": held(H)}, [waiting(1, A, "x", "y"), waiting(2, A, "y", branch="a")]),
        exist=EXIST,
        live=[A],
        now=9,
    )
    assert grants == [Grant("a", A, ["y"])]
    assert [e["id"] for e in st["queue"]] == [1]


def test_only_what_is_still_needed_is_granted_and_met_requests_leave() -> None:
    st, grants = grant_pass(
        ledger({"db": held(A)}, [waiting(1, A, "db", "web", branch="a"), waiting(2, A, "db")]),
        exist=EXIST,
        live=[A],
        now=9,
    )
    assert grants == [Grant("a", A, ["web"])]
    assert st["queue"] == []


def test_removed_worktrees_lose_claims_and_requests() -> None:
    st, grants = grant_pass(
        ledger({"db": held("/p/gone")}, [waiting(1, "/p/gone", "web"), waiting(2, A, "db")]),
        exist=EXIST,
        live=[A],
        now=9,
    )
    assert grants == [Grant("w", A, ["db"])]
    assert st["queue"] == []
    assert st["holders"]["db"]["wt"] == A


def test_a_ledger_missing_its_lists_is_completed() -> None:
    st, grants = grant_pass({"seq": 0}, exist=EXIST, live=[], now=9)
    assert grants == []
    assert st == {"seq": 0, "holders": {}, "queue": []}
