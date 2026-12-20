from __future__ import annotations

import platform
from pathlib import Path

import pytest

from dotcli.engine import host
from dotcli.engine.host import Host


def no_command(_name: str) -> str | None:
    return None


@pytest.fixture
def system(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point every file the predicates read into tmp_path."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(host, "PROC_VERSION", tmp_path / "proc_version")
    monkeypatch.setattr(host, "OS_RELEASE", tmp_path / "os-release")
    monkeypatch.setattr(host, "PAM_DIR", tmp_path / "pam.d")
    monkeypatch.setattr(host, "SANDBOX_MARKER", tmp_path / "sandbox-persistent.sh")
    monkeypatch.setattr(host, "OMARCHY_SYSTEM_DIR", tmp_path / "usr-share-omarchy")
    monkeypatch.setattr(host, "PLATFORM", "linux")
    monkeypatch.setattr(host.shutil, "which", no_command)
    return tmp_path


def test_linux_and_darwin_follow_the_platform(
    system: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert Host().has("linux")
    assert not Host().has("darwin")
    monkeypatch.setattr(host, "PLATFORM", "darwin")
    assert Host().has("darwin")
    assert not Host().has("linux")


@pytest.mark.parametrize(
    ("machine", "x86_64", "aarch64"),
    [
        ("x86_64", True, False),
        ("amd64", True, False),
        ("aarch64", False, True),
        ("arm64", False, True),
        ("riscv64", False, False),
    ],
)
def test_cpu_predicates_follow_the_machine(
    system: Path, monkeypatch: pytest.MonkeyPatch, machine: str, x86_64: bool, aarch64: bool
) -> None:
    monkeypatch.setattr(platform, "machine", lambda: machine)
    assert Host().has("x86_64") is x86_64
    assert Host().has("aarch64") is aarch64


def test_wsl_reads_proc_version_case_insensitively(system: Path) -> None:
    assert not Host().has("wsl")
    (system / "proc_version").write_text("Linux version 6.6 (Microsoft@Microsoft.com) WSL2\n")
    assert Host().has("wsl")


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ('ID="amzn"', True),
        ("ID=amzn", True),
        ('ID="amzn', True),
        ("ID=arch", False),
        ('ID_LIKE="amzn"', False),
        ("ID=amzn2", False),
    ],
)
def test_amazonlinux_matches_os_release_id(system: Path, line: str, expected: bool) -> None:
    (system / "os-release").write_text(f'NAME="x"\n{line}\nVERSION=1\n')
    assert Host().has("amazonlinux") is expected


def test_omarchy_is_its_data_dir_under_home(system: Path) -> None:
    assert not Host().has("omarchy")
    (system / "home" / ".local" / "share" / "omarchy").mkdir(parents=True)
    assert Host().has("omarchy")


def test_omarchy_is_also_its_packaged_dir(system: Path) -> None:
    assert not Host().has("omarchy")
    (system / "usr-share-omarchy").mkdir()
    assert Host().has("omarchy")


def test_hyprland_is_the_command_on_path(system: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert not Host().has("hyprland")

    def which(name: str) -> str | None:
        return "/usr/bin/Hyprland" if name == "Hyprland" else None

    monkeypatch.setattr(host.shutil, "which", which)
    assert Host().has("hyprland")


def test_fprintd_looks_for_the_pam_module(system: Path) -> None:
    assert not Host().has("fprintd")
    pam = system / "pam.d"
    pam.mkdir()
    (pam / "sudo").write_text("auth include system-auth\n")
    (pam / "nested").mkdir()
    assert not Host().has("fprintd")
    (pam / "system-local-login").write_text("auth sufficient pam_fprintd.so\n")
    assert Host().has("fprintd")


def test_sandbox_is_dockers_marker_file(system: Path) -> None:
    assert not Host().has("sandbox")
    (system / "sandbox-persistent.sh").write_text("")
    assert Host().has("sandbox")


def test_predicates_are_memoized(system: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def detect() -> bool:
        calls.append("wsl")
        return False

    monkeypatch.setitem(host.DETECTORS, "wsl", detect)
    probe = Host()
    assert not probe.has("wsl")
    assert not probe.has("wsl")
    assert calls == ["wsl"]


def test_unknown_predicate_is_not_met(system: Path) -> None:
    assert not Host().has("moon")


def test_requires_met_ands_the_list() -> None:
    probe = Host(facts={"linux": True, "omarchy": True})
    assert probe.requires_met([])
    assert probe.requires_met(["linux", "omarchy"])
    assert not probe.requires_met(["linux", "wsl"])


def test_fixed_facts_leave_the_rest_false() -> None:
    probe = Host(facts={"linux": True}, pkg_manager="apt")
    assert not probe.has("darwin")
    assert probe.pkg_manager == "apt"


@pytest.mark.parametrize(
    ("platform", "commands", "expected"),
    [
        ("darwin", {"pacman", "apt-get"}, "brew"),
        ("linux", {"pacman", "apt-get", "dnf"}, "arch"),
        ("linux", {"apt-get", "dnf"}, "apt"),
        ("linux", {"dnf"}, "dnf"),
        ("linux", set[str](), "unknown"),
    ],
)
def test_detect_pkg_manager(platform: str, commands: set[str], expected: str) -> None:
    def which(name: str) -> str | None:
        return f"/usr/bin/{name}" if name in commands else None

    assert host.detect_pkg_manager(platform=platform, which=which) == expected


def test_assume_meets_predicates_and_records_the_ones_it_overrode() -> None:
    probe = Host(facts={"linux": True}, pkg_manager="arch")
    assert not probe.requires_met(["linux", "omarchy"])
    probe.assume(["linux", "omarchy"])
    assert probe.requires_met(["linux", "omarchy"])
    assert probe.assumed == frozenset({"omarchy"})
