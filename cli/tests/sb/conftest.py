"""A bare-layout project with a sandbox config in a scratch agent-files, and a fake sbx
that records its calls."""

from __future__ import annotations

import json
import shlex
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import system_path
from tests.git_fixtures import git, make_bare_project, write_gitconfig

PROJECT_FILE = """schemaVersion: "1"
args:
  disk:
    default: 32g
sandboxOptions:
  memory: 4g
"""


@pytest.fixture(autouse=True)
def gitconfig(monkeypatch: pytest.MonkeyPatch) -> None:
    write_gitconfig(Path.home())
    for var in ("GIT_DIR", "GIT_WORK_TREE", "EDITOR", "SSH_AUTH_SOCK", "DOT_SB_EXPORT_FROM"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("DOT_NO_FETCH", "1")


@pytest.fixture
def agent_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "agent-files"
    path.mkdir()
    git("init", "-q", path)
    git("commit", "-q", "--allow-empty", "-m", "init", cwd=path)
    monkeypatch.setenv("DOT_AGENT_FILES", str(path))
    return path


@pytest.fixture
def proj(tmp_path: Path) -> Path:
    return make_bare_project(tmp_path / "work", "My.Proj")


@pytest.fixture
def configured(proj: Path, agent_files: Path) -> Path:
    """``proj`` with a project sandbox file; returns that file."""
    file = agent_files / "projects/My.Proj/sandbox/sbxenv.yaml"
    file.parent.mkdir(parents=True)
    file.write_text(PROJECT_FILE)
    return file


@dataclass(frozen=True)
class FakeSbx:
    """``sbx`` on PATH: each call appends {argv, env, stdin} to ``log``, stdin read only
    for ``exec -i``; ``ls --json`` prints ``listing``; ``policy`` subcommands print the
    JSON in ``policy-*``; ``exec … test -s <path>`` succeeds when a reply file named
    ``has-<basename>`` exists; a session started through the guest launcher keeps
    running."""

    folder: Path
    log: Path
    listing: Path

    def calls(self) -> list[dict[str, Any]]:
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def argv(self) -> list[list[str]]:
        return [c["argv"] for c in self.calls()]

    def sandboxes(self, *rows: dict[str, Any]) -> None:
        self.listing.write_text(json.dumps(list(rows)))

    def reply(self, name: str, text: str) -> None:
        (self.folder / name).write_text(text)


_SBX = """#!/usr/bin/env python3
import json, os, sys
folder = {folder!r}
args = [a for a in sys.argv[1:] if a != "--no-input"]
stdin = sys.stdin.read() if args[:2] == ["exec", "-i"] else None
with open(os.path.join(folder, "log"), "a") as log:
    env = {{k: os.environ.get(k) for k in ("DOCKER_SANDBOXES_DOCKER_SIZE", "SSH_AUTH_SOCK")}}
    entry = {{"argv": sys.argv[1:], "env": env, "cwd": os.getcwd(), "stdin": stdin}}
    log.write(json.dumps(entry) + "\\n")
if args[:1] == ["exec"] and "test" in args and "-s" in args:
    probe = "has-" + os.path.basename(args[-1])
    sys.exit(0 if os.path.exists(os.path.join(folder, probe)) else 1)
def show(name):
    path = os.path.join(folder, name)
    if os.path.exists(path):
        sys.stdout.write(open(path).read())
if args[:2] == ["ls", "--json"]:
    show("listing")
elif args[:2] == ["policy", "check"]:
    show("policy-check")
    path = os.path.join(folder, "policy-check")
    try:
        allowed = json.load(open(path)).get("allowed")
    except (OSError, ValueError):
        sys.stderr.write("Error: cannot reach sandboxd\\n")
        sys.exit(1)
    sys.exit(0 if allowed else 1)  # sbx exits 1 when the policy denies
elif args[:2] == ["policy", "log"]:
    show("policy-log")
elif args[:1] == ["exec"] and any(a.endswith("/sbx/guest/launch") for a in args):
    import time
    time.sleep(600)
"""


@pytest.fixture
def fake_sbx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeSbx]:
    folder = tmp_path / "fake-sbx"
    folder.mkdir()
    script = folder / "sbx"
    script.write_text(_SBX.format(folder=str(folder)))
    script.chmod(0o755)
    fake = FakeSbx(folder, folder / "log", folder / "listing")
    fake.sandboxes()
    monkeypatch.setenv("PATH", system_path(folder))
    yield fake


def quoted(argv: list[str]) -> str:
    return shlex.join(argv)
