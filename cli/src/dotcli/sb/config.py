"""A project's sandbox: its name and the environment files sbx merges, in order:

1. ``sbx/defaults.sbxenv.yaml`` in the dotfiles (public),
2. ``agent-files/sandbox/defaults.sbxenv.yaml`` (yours, optional),
3. ``agent-files/projects/<name>/sandbox/sbxenv.yaml`` (the project's; without it the
   project has no sandbox).

dot reads a few settings of its own from the files' ``args`` defaults, which sbx leaves
alone when nothing references them: ``disk`` (the Docker disk size at creation),
``opAccount`` (the agents' service account dot reads 1Password with, and every session
gets as ``OP_SERVICE_ACCOUNT_TOKEN``), ``signingKey`` (a 1Password reference to the bot's
SSH signing key), ``netbirdSetupKey``
(a 1Password reference to the setup key the NetBird kit joins with) and
``secretEnv-<NAME>`` (a 1Password reference whose value every session gets as ``NAME``).
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from dotcli.core import paths
from dotcli.core.errors import DotError
from dotcli.projects.project import Project, home_of

PUBLIC = Path("sbx/defaults.sbxenv.yaml")
_UNSAFE = re.compile(r"[^a-z0-9]+")
_SECRET_ENV = "secretEnv-"
_ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def name_for(project: str) -> str:
    """An sbx-safe sandbox name: lowercase letters, digits and single hyphens."""
    name = _UNSAFE.sub("-", project.lower()).strip("-")
    if not name:
        raise DotError(f"cannot name a sandbox after the project '{project}'")
    return name


def _file_of(name: str) -> Path:
    return home_of(name) / "sandbox" / "sbxenv.yaml"


def project_file(project: Project) -> Path:
    return _file_of(project.name)


def declined_file(project: Project) -> Path:
    """Beside where the project's sandbox file would be: the user said no when dot sb
    offer asked, so it never asks again for this project."""
    return project_file(project).with_name("declined")


def off_everywhere_file() -> Path:
    """``dot sb disable --all`` writes it: no project's agents run in a sandbox and none
    is offered one. Configs and running sandboxes are left alone."""
    return paths.agent_files_dir() / "sandbox" / "disabled"


def private_defaults() -> Path:
    return paths.agent_files_dir() / "sandbox" / "defaults.sbxenv.yaml"


@dataclass(frozen=True)
class Config:
    project: Project
    name: str
    files: tuple[Path, ...]
    args: dict[str, str]
    """The ``args`` defaults of every file, later files winning."""

    @property
    def root(self) -> Path:
        return self.project.root

    @property
    def disk(self) -> str | None:
        return self.args.get("disk")

    @property
    def op_account(self) -> str | None:
        return self.args.get("opAccount")

    def require_op_account(self) -> str:
        """The service account for dot's own 1Password reads."""
        if self.op_account is None:
            raise DotError(f"{self.name} reads 1Password but sets no opAccount (docs/sandbox.md)")
        return self.op_account

    @property
    def signing_key(self) -> str | None:
        return self.args.get("signingKey")

    @property
    def netbird_setup_key(self) -> str | None:
        return self.args.get("netbirdSetupKey")

    @property
    def session_secrets(self) -> dict[str, str]:
        """Variable name to 1Password reference, from the ``secretEnv-<NAME>`` args."""
        found: dict[str, str] = {}
        for key, ref in self.args.items():
            if not key.startswith(_SECRET_ENV):
                continue
            name = key.removeprefix(_SECRET_ENV)
            if not _ENV_NAME.fullmatch(name):
                raise DotError(f"{key}: the part after {_SECRET_ENV} must be a variable name")
            found[name] = ref
        return found


def _arg_defaults(file: Path) -> dict[str, str]:
    import yaml

    try:
        data: object = yaml.safe_load(file.read_text())
    except (OSError, yaml.YAMLError) as err:
        raise DotError(f"cannot read {file}: {err}") from None
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise DotError(f"{file} is not a mapping")
    found: object = cast(dict[str, Any], data).get("args") or {}
    if not isinstance(found, dict):
        raise DotError(f"{file}: args is not a mapping")
    out: dict[str, str] = {}
    for key, value in cast(dict[str, Any], found).items():
        if isinstance(value, dict) and "default" in value:
            out[key] = str(cast(dict[str, Any], value)["default"])
    return out


def load(project: Project) -> Config | None:
    """The project's sandbox; None when it has no sandbox file."""
    own = project_file(project)
    if not own.is_file():
        return None
    if os.path.realpath(project.common_dir) != os.path.realpath(project.root / ".git"):
        raise DotError(
            f"{project.name}: sandboxes mount {project.root}/.git, but this project keeps "
            f"its git dir at {project.common_dir}"
        )
    private = private_defaults()
    files = (
        paths.dotfiles_dir() / PUBLIC,
        *((private,) if private.is_file() else ()),
        own,
    )
    args: dict[str, str] = {}
    for file in files:
        args.update(_arg_defaults(file))
    return Config(project, name_for(project.name), files, args)


def require(project: Project) -> Config:
    found = load(project)
    if found is None:
        raise DotError(
            f"{project.name} has no sandbox ({project_file(project)} is missing); "
            "dot sb init writes one"
        )
    return found


def sandboxed(folder: Path) -> bool:
    """Whether agents for ``folder`` run in a sandbox: its project has a sandbox file,
    sandboxes are not off everywhere, and no --no-sandbox keeps the folder on the host.

    The project is the recorded root holding the folder (dot sb init and up record it),
    never what git says, since a sandbox can rewrite the git links in its folders. A
    folder under no recorded root has had no sandbox of this machine write to it, so
    there git names the project, and a configured one's root is recorded from then on.
    """
    from dotcli.sb import state

    if off_everywhere_file().is_file():
        return False
    top = state.covering(folder)
    if top is None:
        try:
            project = Project.detect(folder)
        except DotError:
            return False
        if not project_file(project).is_file():
            return False
        state.remember(name_for(project.name), project.root)
        top = project.root
    return _file_of(top.name).is_file() and not state.on_host(folder)
