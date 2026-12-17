"""A dotfiles checkout with an ``ai/`` tree, and an empty home to render it into."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from dotcli.ai.harness import enabled_list
from dotcli.ai.target import Target
from dotcli.core.changes import Changes
from dotcli.engine.model import Profile, load_profile
from tests.fixture_repo import make_repo

MODELS = """\
plan:
  claude: {model: opus, effort: xhigh}
  grok: {model: grok-4.7, effort: xhigh}
  opencode: {model: amazon-bedrock/claude-opus, effort: xhigh}
  antigravity: {model: pro, effort: xhigh}
small:
  claude: {model: sonnet, effort: medium}
  grok: {model: grok-fast}
  opencode: {model: amazon-bedrock/claude-sonnet, effort: medium}
  antigravity: {model: flash, effort: medium}
"""

ROSTER = {
    "context7": {
        "command": "npx",
        "args": ["-y", "@upstash/context7-mcp", "--api-key", "op://vp/ctx/credential"],
        "description": "Docs",
        "default": True,
    },
    "flux": {
        "command": "flux-operator-mcp",
        "args": ["serve"],
        "env": {"KUBECONFIG": "$HOME/.kube/config"},
        "description": "Flux",
    },
    "github": {
        "type": "http",
        "url": "https://api.example.com/mcp/",
        "headers": {"Authorization": "Bearer op://vw/gh/credential"},
    },
    "docker": {"command": "uvx", "args": ["mcp-server-docker"], "default": True},
}

PLANNER = """\
---
name: planner
description: Plans a change.
job: plan
disallowedTools: Write, Edit
mode: subagent
---

Plan it.

---
Keep going.
"""

SCOUT = """\
---
name: scout
description: "Searches."
job: small
tools: Read, Grep
mode: subagent
---

Search.
"""

PLAIN = """\
---
name: plain
description: A helper with no job.
---

Help.
"""

HOOKED = """\
---
name: hooked
description: Has Claude hooks.
hooks:
  PreToolUse:
    - matcher: "x"
      hooks:
        - type: command
mode: subagent
---

Body.
"""


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def make_ai(root: Path) -> Path:
    """Add skills, agents, rules, hooks, models and an MCP roster under ``root/ai``."""
    ai = root / "ai"
    for skill in ("alpha", "beta"):
        write(ai / "skills" / skill / "SKILL.md", f"# {skill}\n")
    write(ai / "skills" / ".gitkeep", "")
    write(ai / "agents" / "planner.md", PLANNER)
    write(ai / "agents" / "scout.md", SCOUT)
    write(ai / "agents" / "plain.md", PLAIN)
    write(ai / "agents" / "hooked.md", HOOKED)
    write(ai / "rules" / "common" / "one.md", "# One\n")
    write(ai / "rules" / "common" / "two.md", "# Two\n")
    write(ai / "rules" / "common" / ".gitkeep", "")
    write(ai / "hooks" / "session_state.sh", "#!/bin/sh\n")
    write(ai / "hooks" / "dotfiles.json", "{}\n")
    write(ai / "models.yaml", MODELS)
    write(ai / "mcp-servers.json.tpl", json.dumps(ROSTER))
    return root


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return make_ai(make_repo(tmp_path / "dotfiles"))


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "home"
    path.mkdir()
    monkeypatch.setenv("HOME", str(path))
    for var in ("XDG_STATE_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_CONFIG_HOME"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.delenv("BEDROCK_AWS_ACCOUNT_ID", raising=False)
    monkeypatch.delenv("FORCE_MCP_REGEN", raising=False)
    monkeypatch.delenv("BACKUP_DIR", raising=False)
    return path


type MakeTarget = Callable[..., Target]


@pytest.fixture
def make_target(root: Path, home: Path) -> MakeTarget:
    def make(
        *harnesses: str,
        profile: Profile | None = None,
        profile_text: str | None = None,
    ) -> Target:
        if profile_text is not None:
            profile = load_profile(write(root / "profiles" / "custom.yaml", profile_text))
        return Target(
            root=root,
            home=home,
            profile=profile,
            harnesses=harnesses
            or (
                enabled_list(profile, home)
                if profile
                else ("claude", "grok", "opencode", "antigravity")
            ),
            changes=Changes(),
        )

    return make
