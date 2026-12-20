from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import pytest

from dotcli.core import changes, ui
from dotcli.core.errors import DotError
from dotcli.engine import install, machine, profiles
from dotcli.engine.host import Host
from dotcli.engine.model import GitIdentity, Profile
from tests.fixture_repo import make_repo

DESK = Host(facts={"linux": True, "omarchy": True}, pkg_manager="arch")


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = make_repo(tmp_path / "dotfiles")
    for name in (".commonrc", ".aliases", ".functions", ".bashrc", ".gitconfig.dotfiles"):
        (root / name).write_text(f"# {name}\n")
    (root / "bin").mkdir()
    (root / "bin" / "dot").write_text("#!/bin/bash\n")
    monkeypatch.setenv("DOTFILES_DIR", str(root))
    monkeypatch.setattr(machine, "platform", lambda: "linux")
    return root


# ─── Shell config ─────────────────────────────────────────────────────────────


def test_shell_config_links_and_appends_the_source_line(repo: Path) -> None:
    home = Path.home()
    (home / ".bashrc").write_text("# system\n")
    machine.install_shell_config(repo)
    for name in (".commonrc", ".aliases", ".functions"):
        assert (home / name).resolve() == (repo / name).resolve()
    text = (home / ".bashrc").read_text()
    assert text.endswith(
        '\n# Dotfiles customizations\n[[ -f "$HOME/.commonrc" ]] && source "$HOME/.commonrc"\n'
    )
    first = list(changes.RECORDER.entries)
    machine.install_shell_config(repo)
    assert changes.RECORDER.entries == first
    assert (home / ".bashrc").read_text() == text


def test_shell_config_installs_a_missing_bashrc(repo: Path) -> None:
    machine.install_shell_config(repo)
    assert (Path.home() / ".bashrc").read_text() == "# .bashrc\n"


def test_shell_config_replaces_a_broken_bashrc_link(repo: Path) -> None:
    (Path.home() / ".bashrc").symlink_to("/gone/.bashrc")
    machine.install_shell_config(repo)
    bashrc = Path.home() / ".bashrc"
    assert not bashrc.is_symlink()
    assert bashrc.read_text().startswith("# .bashrc\n")


def test_macos_chains_bash_profile(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(machine, "platform", lambda: "darwin")
    (Path.home() / ".bashrc").write_text(".commonrc\n")
    machine.install_shell_config(repo)
    assert ".bashrc" in (Path.home() / ".bash_profile").read_text()
    assert "added .bashrc source line to ~/.bash_profile" in changes.RECORDER.entries


# ─── dot on PATH ──────────────────────────────────────────────────────────────


def test_link_dot_cli_links_dot_and_retires_wto(repo: Path, tmp_path: Path) -> None:
    bins = Path.home() / ".local" / "bin"
    bins.mkdir(parents=True)
    (bins / "wto").symlink_to(repo / "bin" / "wto")
    machine.link_dot_cli(repo)
    assert (bins / "dot").resolve() == (repo / "bin" / "dot").resolve()
    assert not (bins / "wto").is_symlink()
    assert changes.RECORDER.entries == ["linked ~/.local/bin/dot", "removed ~/.local/bin/wto"]
    machine.link_dot_cli(repo)
    assert len(changes.RECORDER.entries) == 2


def test_link_dot_cli_keeps_a_wto_from_elsewhere(repo: Path, tmp_path: Path) -> None:
    bins = Path.home() / ".local" / "bin"
    bins.mkdir(parents=True)
    other = tmp_path / "other" / "bin" / "wto"
    other.parent.mkdir(parents=True)
    other.write_text("")
    (bins / "wto").symlink_to(other)
    machine.link_dot_cli(repo)
    assert (bins / "wto").is_symlink()


def test_link_dot_cli_retires_wto_from_another_dotfiles_checkout(
    repo: Path, tmp_path: Path
) -> None:
    bins = Path.home() / ".local" / "bin"
    bins.mkdir(parents=True)
    other = make_repo(tmp_path / "old-checkout")
    (bins / "wto").symlink_to(other / "bin" / "wto")
    machine.link_dot_cli(repo)
    assert not (bins / "wto").is_symlink()


# ─── Link hygiene ─────────────────────────────────────────────────────────────


def test_stale_links_into_the_repo_are_removed(repo: Path) -> None:
    config = Path.home() / ".config"
    config.mkdir()
    (config / "gone").symlink_to(repo / "gone" / ".config" / "gone")
    (config / "kept").symlink_to(repo / "manifest.yaml")
    (config / "foreign").symlink_to("/nowhere")
    machine.clean_stale_links(repo)
    assert not (config / "gone").is_symlink()
    assert (config / "kept").is_symlink()
    assert (config / "foreign").is_symlink()
    assert changes.RECORDER.entries == [f"removed stale link {config / 'gone'}"]


def test_legacy_links_are_remapped_or_removed(repo: Path) -> None:
    home = Path.home()
    (home / ".commonrc").symlink_to(home / "dotfiles" / ".commonrc")
    (home / ".old").symlink_to(home / "dotfiles" / "gone")
    machine.migrate_legacy_links(repo)
    assert (home / ".commonrc").readlink() == repo / ".commonrc"
    assert not (home / ".old").is_symlink()


@pytest.mark.parametrize(
    "top", [".config", ".local", ".ssh", ".tmux", ".vim", ".cursor", ".vscode", ".warp"]
)
def test_legacy_links_are_found_three_levels_below_the_config_folders(repo: Path, top: str) -> None:
    home = Path.home()
    deep = home / top / "a" / "b"
    deep.mkdir(parents=True)
    (deep / "commonrc").symlink_to(home / "dotfiles" / ".commonrc")
    machine.migrate_legacy_links(repo)
    assert (deep / "commonrc").readlink() == repo / ".commonrc"


def test_legacy_links_reached_from_two_roots_are_handled_once(repo: Path) -> None:
    home = Path.home()
    (home / ".config").mkdir()
    (home / ".config" / "old").symlink_to(home / "dotfiles" / "gone")
    machine.migrate_legacy_links(repo)
    assert not (home / ".config" / "old").is_symlink()
    assert changes.RECORDER.entries == ["removed ~/.config/old"]


def test_legacy_scan_does_not_follow_a_linked_config_folder(repo: Path, tmp_path: Path) -> None:
    home = Path.home()
    elsewhere = tmp_path / "elsewhere"
    (elsewhere / "a" / "b").mkdir(parents=True)
    (elsewhere / "a" / "b" / "commonrc").symlink_to(home / "dotfiles" / ".commonrc")
    (home / ".vim").symlink_to(elsewhere)
    machine.migrate_legacy_links(repo)
    assert (elsewhere / "a" / "b" / "commonrc").readlink() == home / "dotfiles" / ".commonrc"


# ─── SSH and git config ───────────────────────────────────────────────────────


def test_ssh_config_is_generated_once(repo: Path) -> None:
    machine.ssh_config(repo)
    cfg = Path.home() / ".ssh" / "config"
    text = cfg.read_text()
    assert 'IdentityAgent "~/.1password/agent.sock"' in text
    assert f"Include {repo}/.ssh/config" in text
    assert cfg.stat().st_mode & 0o777 == 0o600
    assert changes.RECORDER.entries == ["generated ~/.ssh/config"]
    machine.ssh_config(repo)
    assert changes.RECORDER.entries == ["generated ~/.ssh/config"]


def test_git_config_without_a_terminal_only_links(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    machine.git_config(repo)
    assert (Path.home() / ".gitconfig").is_symlink()
    assert "No terminal to ask for Git name/email" in capsys.readouterr().err


ADA = Profile(name="p", git=GitIdentity("Ada Lovelace", "ada@example.com"))


def test_git_config_writes_the_profile_identity_without_a_terminal(repo: Path) -> None:
    machine.git_config(repo, ADA)
    local = Path.home() / ".gitconfig.local"
    assert local.read_text() == "[user]\n    name = Ada Lovelace\n    email = ada@example.com\n"
    assert changes.RECORDER.entries[-1] == "wrote ~/.gitconfig.local"


def test_git_config_keeps_an_existing_local_file_without_a_terminal(repo: Path) -> None:
    local = Path.home() / ".gitconfig.local"
    local.write_text("[user]\n    name = Someone\n")
    machine.git_config(repo, ADA)
    assert local.read_text() == "[user]\n    name = Someone\n"


def test_git_config_without_identity_still_warns_without_a_terminal(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    machine.git_config(repo, Profile(name="p"))
    assert not (Path.home() / ".gitconfig.local").exists()
    assert "No terminal to ask for Git name/email" in capsys.readouterr().err


def _terminal(monkeypatch: pytest.MonkeyPatch, answers: list[str]) -> list[str]:
    asked: list[str] = []

    def ask(prompt: str) -> str:
        asked.append(prompt)
        return answers.pop(0)

    monkeypatch.setattr(ui, "interactive", lambda: True)
    monkeypatch.setattr(ui, "ask", ask)

    def confirm(_question: str) -> bool:
        return bool(answers)

    monkeypatch.setattr(ui, "confirm", confirm)
    return asked


def test_git_config_with_identity_asks_only_about_signing(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked = _terminal(monkeypatch, ["1", "ssh-ed25519 AAAA"])
    machine.git_config(repo, ADA)
    assert asked == ["Choice (1 or 2): ", "Enter your Git public signing key: "]
    text = (Path.home() / ".gitconfig.local").read_text()
    assert text.startswith("[user]\n    name = Ada Lovelace\n    email = ada@example.com\n")
    assert "signingkey = ssh-ed25519 AAAA" in text


def test_git_config_without_identity_asks_for_name_and_email(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked = _terminal(monkeypatch, ["Grace", "grace@example.com"])
    machine.git_config(repo, Profile(name="p"))
    assert asked == ["Enter your Git name: ", "Enter your Git email: "]
    text = (Path.home() / ".gitconfig.local").read_text()
    assert text == "[user]\n    name = Grace\n    email = grace@example.com\n"


# ─── Profiles ─────────────────────────────────────────────────────────────────


@pytest.fixture
def ran(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    log: list[str] = []

    def items(names: Iterable[str], **kwargs: object) -> bool:
        profile = kwargs.get("profile")
        assert isinstance(profile, Profile)
        log.append(f"items {' '.join(names)} as {profile.name}")
        return True

    monkeypatch.setattr(install, "install_items", items)
    for extra in machine.EXTRAS:
        monkeypatch.setitem(
            machine.EXTRAS, extra, lambda root, profile, name=extra: log.append(f"extra {name}")
        )
    return log


def test_install_profile_runs_extras_items_then_ai_tool(repo: Path, ran: list[str]) -> None:
    assert machine.install_profile(repo, "desk", DESK)
    assert ran == ["extra git-config", "items jq rg neovim hypr claude as desk", "extra ai-tool"]
    assert (repo / ".active-profile").read_text() == "desk\n"


def test_install_profile_refuses_an_incompatible_host(repo: Path, ran: list[str]) -> None:
    with pytest.raises(DotError, match="requirements not met"):
        machine.install_profile(repo, "server", DESK)
    assert not (repo / ".active-profile").exists()


def desk() -> Host:
    return Host(facts={"linux": True, "omarchy": True}, pkg_manager="arch")


def test_install_profile_can_be_forced_onto_an_undetected_host(repo: Path, ran: list[str]) -> None:
    assert machine.install_profile(repo, "server", desk(), force=True)
    assert ran[0] == "items jq mise as server"
    assert (repo / ".active-profile").read_text() == "server\n"
    assert profiles.override_file(repo).read_text() == "server\n"


def test_a_normal_install_clears_an_earlier_override(repo: Path, ran: list[str]) -> None:
    machine.install_profile(repo, "server", desk(), force=True)
    assert machine.install_profile(repo, "desk", desk())
    assert not profiles.override_file(repo).exists()


def test_forcing_a_detected_profile_leaves_no_override(repo: Path, ran: list[str]) -> None:
    assert machine.install_profile(repo, "desk", desk(), force=True)
    assert not profiles.override_file(repo).exists()


def test_the_picker_lists_undetected_profiles_last_and_says_why(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shown: list[list[str]] = []

    def pick(prompt: str, options: list[str]) -> int:
        shown.append(options)
        return 1

    monkeypatch.setattr(machine.ui, "pick", pick)
    assert machine.pick_profile(repo, desk()) == "server"
    labels = shown[0]
    assert labels[0].startswith("desk")
    assert labels[1] == "server — Server (not detected: amazonlinux)"
    assert labels[-1] == machine.MANUAL


def test_the_picker_still_offers_manual(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:

    def last(prompt: str, options: list[str]) -> int:
        return len(options) - 1

    monkeypatch.setattr(machine.ui, "pick", last)
    assert machine.pick_profile(repo, desk()) == "manual"


def test_install_profile_respects_a_pin(repo: Path, ran: list[str]) -> None:
    (Path.home() / ".localrc").write_text('export DOTFILES_PROFILE="server"\n')
    with pytest.raises(DotError, match="pinned"):
        machine.install_profile(repo, "desk", DESK)
