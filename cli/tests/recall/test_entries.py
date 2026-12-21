from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from dotcli.recall.entries import Export, merge


@pytest.fixture
def export(tmp_path: Path) -> Export:
    return Export(tmp_path / "new", ("acme/widget", "acme/widget-db"))


def test_refs_reads_links_and_numbers_in_the_texts_own_repo(export: Export) -> None:
    text = (
        "See #12, widget-db#7 and acme/widget#3. "
        "https://git.example.com/acme/widget-db/issues/9#comment-1 "
        "https://github.com/acme/widget/pull/14 "
        "not a&#39; or color/#99 or other/thing#5 or my-widget#6 "
        "or https://git.example.com/notacme/widget/issues/8"
    )
    found = export.refs(text, "widget-db")
    assert set(found) == {
        "widget-db#12",
        "widget-db#7",
        "widget#3",
        "widget-db#9",
        "widget#14",
    }


def test_an_entry_carries_its_metadata_and_records_what_it_points_at(export: Export) -> None:
    meta = {"kind": "issue", "ticket": "widget#4", "milestone": None, "date": "2026-01-02"}
    export.write("tickets/0004/000", meta, "Fix:\n the pump", "Replaces #2, not #4 itself.")
    raw = (export.root / "tickets/0004/000.md").read_text()
    _, front, body = raw.split("---\n", 2)
    assert yaml.safe_load(front) == {
        "qmd": {"metadata": {"kind": "issue", "ticket": "widget#4", "date": "2026-01-02"}}
    }
    assert body == "# Fix: the pump\n\nReplaces #2, not #4 itself.\n"
    assert export.points == {"tickets/0004/000.md": ["widget#2"]}
    assert export.seen["widget#2"][0]["path"] == "tickets/0004/000.md"


@pytest.mark.parametrize(
    "secret",
    [
        "ghp_" + "a1B2" * 9,
        "AKIA" + "ABCD1234" * 2,
        "eyJhbGciOiJIUzI1.eyJzdWIiOiIxMjM0.SflKxwRJSMeKKF2QT4",
        "password: hunter2hunter2",
        "-----BEGIN OPENSSH PRIVATE KEY-----\nabc\n-----END OPENSSH PRIVATE KEY-----",
    ],
)
def test_secrets_never_reach_an_entry(export: Export, secret: str) -> None:
    export.write("talks/x/000", {"kind": "conversation"}, f"t {secret}", f"use {secret} now")
    raw = (export.root / "talks/x/000.md").read_text()
    assert secret not in raw
    assert "use [REDACTED] now" in raw


def _tree(root: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    return root


def test_merge_copies_differences_and_drops_what_is_gone(tmp_path: Path) -> None:
    live = _tree(tmp_path / "live", {"tickets/1/000.md": "a", "tickets/2/000.md": "b", "c/x": "1"})
    new = _tree(tmp_path / "new", {"tickets/1/000.md": "a2", "c/x": "1", "c/y": "2"})
    untouched = (live / "c/x").stat().st_mtime_ns
    assert merge(new, live) == (1, 1, 1)
    assert (live / "tickets/1/000.md").read_text() == "a2"
    assert not (live / "tickets/2/000.md").exists()
    assert (live / "c/x").stat().st_mtime_ns == untouched


def test_merge_keeps_what_a_harness_let_go_of(tmp_path: Path) -> None:
    live = _tree(tmp_path / "live", {"talks/old/a.md": "a", "talks/now/b.md": "compacted away"})
    new = _tree(tmp_path / "new", {"talks/now/c.md": "c"})
    assert merge(new, live) == (1, 0, 0)
    assert (live / "talks/old/a.md").exists()
    assert (live / "talks/now/b.md").exists()


def test_merge_lets_a_file_become_a_folder_and_back(tmp_path: Path) -> None:
    live = _tree(tmp_path / "live", {"code/Dockerfile": "1", "code/make/a.sh": "2"})
    new = _tree(tmp_path / "new", {"code/Dockerfile/a.sh": "1", "code/make": "2"})
    assert merge(new, live) == (2, 0, 2)
    assert (live / "code/Dockerfile/a.sh").is_file()
    assert (live / "code/make").is_file()
