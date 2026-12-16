from __future__ import annotations

from pathlib import Path

import pytest

from dotcli.core import jsonfile


def test_pretty_matches_jq() -> None:
    value: dict[str, object] = {"a": [], "b": {}, "c": [1, {"d": "ü"}], "e": None}
    assert jsonfile.pretty(value) == (
        '{\n  "a": [],\n  "b": {},\n  "c": [\n    1,\n    {\n      "d": "ü"\n    }\n  ],\n'
        '  "e": null\n}\n'
    )


def test_compact_and_sorted() -> None:
    assert jsonfile.compact({"b": 1, "a": [1, 2]}) == '{"b":1,"a":[1,2]}'
    assert jsonfile.compact({"b": 1, "a": 2}, sort_keys=True) == '{"a":2,"b":1}'


def test_load_object(tmp_path: Path) -> None:
    file = tmp_path / "x.json"
    assert jsonfile.load_object(file) is None
    file.write_text("")
    assert jsonfile.load_object(file, empty={}) == {}
    file.write_text('{"a": 1}')
    assert jsonfile.load_object(file) == {"a": 1}
    file.write_text("[1]")
    with pytest.raises(ValueError, match="not a JSON object"):
        jsonfile.load_object(file)
    file.write_text("{oops")
    with pytest.raises(ValueError):
        jsonfile.load_object(file)
