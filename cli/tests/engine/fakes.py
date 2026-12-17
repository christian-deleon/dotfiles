"""Fake host tools on PATH that log their calls."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.conftest import system_path


class FakeBin:
    """A directory of logging fakes put first on PATH. With ``alone``, it is all of
    PATH, so a tool the test does not fake is missing rather than guarded."""

    def __init__(self, root: Path, monkeypatch: pytest.MonkeyPatch, *, alone: bool = False) -> None:
        self.dir = root / "fakebin"
        self.dir.mkdir()
        self.log = root / "fakebin.log"
        self.log.touch()
        monkeypatch.setenv("PATH", str(self.dir) if alone else system_path(self.dir))

    def add(self, name: str, body: str = "exit 0") -> None:
        script = self.dir / name
        script.write_text(f'#!/bin/bash\nprintf \'%s\\n\' "{name} $*" >> "{self.log}"\n{body}\n')
        script.chmod(0o755)

    def sudo(self) -> None:
        self.add("sudo", 'exec "$@"')

    def calls(self) -> list[str]:
        return self.log.read_text().splitlines()
