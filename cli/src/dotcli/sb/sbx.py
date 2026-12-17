"""The sbx calls behind ``dot sb``. Every ``sbx env`` command addressing a sandbox gets the
same name, files and arguments, so sbx resolves the same environment each time."""

from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from dotcli.core import proc
from dotcli.core.errors import DotError
from dotcli.sb.config import Config

PORT = 47787
"""The bridge's port. The dotfiles kit allows the guest to reach exactly this one."""

PROBE_HOST = "dot-doctor.invalid"


def bridge_port() -> int:
    return int(os.environ.get("DOT_SB_BRIDGE_PORT") or PORT)


def _env_argv(command: str, cfg: Config, export: Path, *flags: str) -> list[str]:
    return [
        "sbx",
        "env",
        command,
        *flags,
        "--name",
        cfg.name,
        "--env-arg",
        f"root={cfg.root}",
        "--env-arg",
        f"export={export}",
        "--env-arg",
        f"bridgePort={bridge_port()}",
        *map(str, cfg.files),
    ]


def _run(argv: Sequence[str], *, env: Mapping[str, str | None] | None = None) -> None:
    full = dict(os.environ)
    for key, value in (env or {}).items():
        if value is None:
            full.pop(key, None)
        else:
            full[key] = value
    try:
        code = subprocess.run(list(argv), env=full, check=False).returncode
    except FileNotFoundError:
        raise DotError("sbx is not installed (dot self install sbx)") from None
    if code != 0:
        raise DotError(f"{' '.join(argv[:3])} failed (exit {code})", code)


def plan(cfg: Config, export: Path) -> None:
    _run(_env_argv("plan", cfg, export))


def agent_env(agent: Path | None) -> dict[str, str | None]:
    """sbx hands ``SSH_AUTH_SOCK`` to the ssh-agent kit, so it is the bot's agent or
    nothing: never the user's own keys."""
    return {"SSH_AUTH_SOCK": str(agent) if agent else None}


def create(cfg: Config, export: Path, *, yes: bool, agent: Path | None) -> None:
    flags = ["--force"] if yes else []
    env = agent_env(agent)
    if cfg.disk:
        env["DOCKER_SANDBOXES_DOCKER_SIZE"] = cfg.disk
    _run(_env_argv("create", cfg, export, *flags), env=env)


def remove(cfg: Config, export: Path) -> None:
    """Remove the sandbox and its own secrets. Bindings stay: those from the shared
    defaults serve every sandbox."""
    _run(_env_argv("rm", cfg, export, "--force"))


def stop(name: str) -> None:
    _run(["sbx", "stop", name])


def start(name: str, agent: Path | None) -> None:
    """sbx has no start: running anything in a stopped sandbox starts it."""
    _run(["sbx", "exec", name, "true"], env=agent_env(agent))


def guest(name: str, command: Sequence[str], *, input: str | None = None) -> bool:
    """Run ``command`` in the sandbox, ``input`` on its stdin; whether it exited 0."""
    argv = ["sbx", "exec", *(["-i"] if input is not None else []), name, *command]
    return proc.capture(argv, check=False, stderr=True, input=input).returncode == 0


def listing() -> list[dict[str, Any]]:
    try:
        done = proc.capture(["sbx", "ls", "--json"], check=False, stderr=True)
    except FileNotFoundError:
        raise DotError("sbx is not installed (dot self install sbx)") from None
    if done.returncode != 0:
        raise DotError(f"sbx ls failed: {done.stderr.strip()}")
    try:
        data: object = json.loads(done.stdout or "[]")
    except ValueError:
        raise DotError("sbx ls --json printed something unreadable") from None
    if not isinstance(data, list):
        raise DotError("sbx ls --json printed something unreadable")
    rows = cast(list[object], data)
    return [cast(dict[str, Any], r) for r in rows if isinstance(r, dict)]


def status(name: str) -> str | None:
    """running, stopped, …; None when there is no such sandbox."""
    for row in listing():
        if row.get("name") == name:
            return str(row.get("status") or "unknown")
    return None


def exec_argv(
    name: str,
    command: Sequence[str],
    *,
    cwd: Path,
    env: Mapping[str, str],
    env_file: Path | None,
    tty: bool,
) -> list[str]:
    argv = ["sbx", "exec", *(["-it"] if tty else []), "-w", str(cwd)]
    if env_file is not None:
        argv += ["--env-file", str(env_file)]
    for key, value in env.items():
        argv += ["-e", f"{key}={value}"]
    return [*argv, name, *command]


def policy_check() -> tuple[bool, str]:
    """Whether the global network policy denies a host nobody allowed. sbx exits 1 when
    it denies, so only output that is not its JSON answer means the check failed."""
    result = proc.capture(
        ["sbx", "policy", "check", "network", "--json", PROBE_HOST], check=False, stderr=True
    )
    try:
        answer = json.loads(result.stdout)
    except ValueError:
        said = result.stderr.strip().splitlines() or ["no answer from sbx"]
        return False, f"could not check the policy: {said[-1]}"
    if answer.get("allowed"):
        return False, "the global policy allows unknown hosts"
    return True, f"the global policy denies unknown hosts ({answer.get('reason', '')})"


@dataclass(frozen=True)
class Refused:
    host: str
    count: int
    last_seen: str
    reason: str


def refused(name: str) -> list[Refused]:
    """The hosts the sandbox was refused, most recent first."""
    done = proc.capture(["sbx", "policy", "log", name, "--json"], check=False, stderr=True)
    if done.returncode != 0:
        raise DotError(f"sbx policy log failed: {done.stderr.strip()}")
    try:
        data = cast(dict[str, Any], json.loads(done.stdout or "{}"))
    except ValueError:
        raise DotError("sbx policy log --json printed something unreadable") from None
    blocked = cast(list[object], data.get("blocked") or [])
    rows = [cast(dict[str, Any], r) for r in blocked if isinstance(r, dict)]
    found = [
        Refused(
            str(r.get("host", "")),
            int(r.get("count") or 0),
            str(r.get("last_seen") or ""),
            str(r.get("reason") or r.get("rule") or ""),
        )
        for r in rows
    ]
    return sorted(found, key=lambda r: r.last_seen, reverse=True)
