"""Which files make a project's sandbox, its name, and the settings dot reads from them."""

from __future__ import annotations

from pathlib import Path

import pytest

from dotcli.core import paths
from dotcli.core.errors import DotError
from dotcli.projects.project import Project
from dotcli.sb import config
from tests.git_fixtures import git, make_clone


@pytest.mark.parametrize(
    ("project", "name"),
    [
        ("athenisdb", "athenisdb"),
        ("My.Proj", "my-proj"),
        ("--odd__name--", "odd-name"),
        ("a  b", "a-b"),
    ],
)
def test_the_sandbox_is_named_after_the_project(project: str, name: str) -> None:
    assert config.name_for(project) == name


def test_a_name_with_nothing_usable_is_refused() -> None:
    with pytest.raises(DotError, match="cannot name a sandbox"):
        config.name_for("...")


def test_no_project_file_means_no_sandbox(proj: Path, agent_files: Path) -> None:
    project = Project.detect(proj / "main")
    assert config.load(project) is None
    assert not config.sandboxed(proj / "amber")
    with pytest.raises(DotError, match="dot sb init"):
        config.require(project)


def test_the_files_merge_public_then_private_then_project(
    proj: Path, agent_files: Path, configured: Path
) -> None:
    project = Project.detect(proj / "amber")
    public = paths.dotfiles_dir() / "sbx/defaults.sbxenv.yaml"
    found = config.require(project)
    assert found.name == "my-proj"
    assert found.files == (public, configured)

    private = agent_files / "sandbox/defaults.sbxenv.yaml"
    private.parent.mkdir()
    private.write_text(
        'schemaVersion: "1"\nargs:\n  disk:\n    default: 8g\n'
        "  signingKey:\n    default: op://Agents/bot/key\n"
    )
    found = config.require(project)
    assert found.files == (public, private, configured)
    assert found.disk == "32g"
    assert found.signing_key == "op://Agents/bot/key"


def test_settings_absent_from_every_file(proj: Path, configured: Path) -> None:
    configured.write_text('schemaVersion: "1"\n')
    found = config.require(Project.detect(proj))
    assert found.disk is None
    assert found.signing_key is None
    assert found.netbird_setup_key is None
    assert found.op_account is None
    assert found.session_secrets == {}


def test_the_netbird_key_comes_from_args(proj: Path, configured: Path) -> None:
    configured.write_text(
        'schemaVersion: "1"\nargs:\n  netbirdSetupKey:\n    default: op://Agents/nb/credential\n'
    )
    assert config.require(Project.detect(proj)).netbird_setup_key == "op://Agents/nb/credential"


def test_session_secrets_come_from_args(proj: Path, configured: Path) -> None:
    configured.write_text(
        'schemaVersion: "1"\nargs:\n'
        "  secretEnv-GITEA_TOKEN:\n    default: op://Agents/gitea/credential\n"
        "  secretEnv-OP_SERVICE_ACCOUNT_TOKEN:\n    default: op://Agents/op/credential\n"
    )
    found = config.require(Project.detect(proj))
    assert found.session_secrets == {
        "GITEA_TOKEN": "op://Agents/gitea/credential",
        "OP_SERVICE_ACCOUNT_TOKEN": "op://Agents/op/credential",
    }


@pytest.mark.parametrize("arg", ["secretEnv-", "secretEnv-1BAD", "secretEnv-has-hyphen"])
def test_a_session_secret_needs_a_variable_name(proj: Path, configured: Path, arg: str) -> None:
    configured.write_text(f'schemaVersion: "1"\nargs:\n  {arg}:\n    default: op://A/b/c\n')
    with pytest.raises(DotError, match=arg):
        _ = config.require(Project.detect(proj)).session_secrets


def test_an_unreadable_file_is_reported(proj: Path, configured: Path) -> None:
    configured.write_text("args: [not, a, mapping\n")
    with pytest.raises(DotError, match=r"sbxenv\.yaml"):
        config.require(Project.detect(proj))


def test_a_plain_clone_works_too(tmp_path: Path, agent_files: Path) -> None:
    clone = make_clone(tmp_path, "solo")
    file = agent_files / "projects/solo/sandbox/sbxenv.yaml"
    file.parent.mkdir(parents=True)
    file.write_text('schemaVersion: "1"\n')
    found = config.require(Project.detect(clone))
    assert found.project.root == clone
    assert found.name == "solo"


def test_a_git_dir_not_named_dot_git_is_refused(tmp_path: Path, agent_files: Path) -> None:
    origin = tmp_path / "origin"
    git("init", "-q", origin)
    git("commit", "-q", "--allow-empty", "-m", "x", cwd=origin)
    root = tmp_path / "odd"
    git("clone", "-q", "--bare", origin, root / "repo.git")
    git("worktree", "add", "-q", root / "wt", "main", cwd=root / "repo.git")
    file = agent_files / "projects/odd/sandbox/sbxenv.yaml"
    file.parent.mkdir(parents=True)
    file.write_text('schemaVersion: "1"\n')
    with pytest.raises(DotError, match=r"\.git"):
        config.require(Project.detect(root / "wt"))


def test_a_project_picks_its_own_service_account(
    proj: Path, agent_files: Path, configured: Path
) -> None:
    private = agent_files / "sandbox/defaults.sbxenv.yaml"
    private.parent.mkdir()
    private.write_text('schemaVersion: "1"\nargs:\n  opAccount:\n    default: personal\n')
    assert config.require(Project.detect(proj)).op_account == "personal"
    configured.write_text('schemaVersion: "1"\nargs:\n  opAccount:\n    default: work\n')
    assert config.require(Project.detect(proj)).op_account == "work"
