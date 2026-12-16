"""The sbx item's config step: the bridge as a systemd user unit or a LaunchAgent."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

from dotcli.core import changes, paths
from dotcli.engine import machine
from dotcli.sb import bridge, sbx, service
from tests.conftest import system_path
from tests.sb.conftest import FakeSbx


@pytest.fixture
def managers(fake_sbx: FakeSbx, monkeypatch: pytest.MonkeyPatch) -> Path:
    """systemctl and launchctl that log their calls next to the fake sbx; ``is-enabled``
    and ``print`` fail until something was enabled or bootstrapped."""
    folder = fake_sbx.folder
    for name in ("systemctl", "launchctl"):
        script = folder / name
        script.write_text(
            "#!/bin/sh\n"
            f'echo "{name} $*" >> "{folder}/managers.log"\n'
            'case "$*" in\n'
            f'  *is-enabled*|*print*) [ -e "{folder}/{name}.on" ] || exit 1;;\n'
            f'  *enable*|*bootstrap*) touch "{folder}/{name}.on";;\n'
            "esac\n"
        )
        script.chmod(0o755)
    fake_sbx.reply("policy-check", json.dumps({"allowed": False, "reason": "deny"}))
    monkeypatch.setenv("PATH", system_path(folder))
    monkeypatch.setenv("DOT_SB_BRIDGE_PORT", "1")
    return folder / "managers.log"


def calls(log: Path) -> list[str]:
    return log.read_text().splitlines() if log.exists() else []


def test_linux_writes_and_enables_the_unit_once(
    managers: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(machine, "platform", lambda: "linux")
    service.install()
    unit = Path.home() / ".config/systemd/user/dot-sb-bridge.service"
    text = unit.read_text()
    assert f"ExecStart={paths.dotfiles_dir()}/bin/dot sb bridge serve\n" in text
    assert "Restart=on-failure" in text
    assert calls(managers) == [
        "systemctl --user daemon-reload",
        "systemctl --user is-enabled --quiet dot-sb-bridge.service",
        "systemctl --user enable --now dot-sb-bridge.service",
    ]
    assert changes.RECORDER.entries == [
        "wrote ~/.config/systemd/user/dot-sb-bridge.service",
        "enabled dot-sb-bridge.service",
    ]

    service.install()
    assert calls(managers)[3:] == ["systemctl --user is-enabled --quiet dot-sb-bridge.service"]
    assert len(changes.RECORDER.entries) == 2

    unit.write_text("old\n")
    service.install()
    assert calls(managers)[4:] == [
        "systemctl --user daemon-reload",
        "systemctl --user is-enabled --quiet dot-sb-bridge.service",
        "systemctl --user try-restart dot-sb-bridge.service",
    ]


def test_macos_bootstraps_a_launch_agent(managers: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(machine, "platform", lambda: "darwin")
    service.install()
    plist = Path.home() / "Library/LaunchAgents/dev.dotfiles.sb-bridge.plist"
    text = plist.read_text()
    assert f"<string>{paths.dotfiles_dir()}/bin/dot</string>" in text
    assert "<key>KeepAlive</key>" in text
    domain = service.launchd_domain()
    assert calls(managers) == [
        f"launchctl print {domain}/dev.dotfiles.sb-bridge",
        f"launchctl bootstrap {domain} {plist}",
    ]
    service.install()
    assert calls(managers)[2:] == [f"launchctl print {domain}/dev.dotfiles.sb-bridge"]


def test_without_sbx_nothing_is_installed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(machine, "platform", lambda: "linux")
    monkeypatch.setenv("PATH", str(tmp_path))
    service.install()
    assert not (Path.home() / ".config/systemd").exists()


def test_it_warns_when_the_global_policy_allows_everything(
    managers: Path,
    fake_sbx: FakeSbx,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(machine, "platform", lambda: "linux")
    fake_sbx.reply("policy-check", json.dumps({"allowed": True}))
    service.install()
    assert "global policy allows unknown hosts" in capsys.readouterr().err


def test_the_handler_is_registered() -> None:
    from dotcli.engine.handlers import PYTHON_HANDLERS

    assert "install_sbx_config" in PYTHON_HANDLERS


@pytest.fixture
def old_bridge(managers: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[int]:
    """A bridge answering on its own port with code older than the checkout's."""
    server = bridge.make_server(0)
    server.code = "0ld"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]
    monkeypatch.setenv("DOT_SB_BRIDGE_PORT", str(port))
    monkeypatch.setattr(machine, "platform", lambda: "linux")
    monkeypatch.setattr(service, "WAIT", 0.3)
    try:
        yield port
    finally:
        server.shutdown()
        server.server_close()


def test_a_bridge_running_old_code_is_restarted(
    old_bridge: int, managers: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    unit = service.unit_path()
    unit.parent.mkdir(parents=True)
    unit.write_text(service.unit_text())
    assert service.ensure_running(old_bridge)
    assert calls(managers) == ["systemctl --user restart dot-sb-bridge.service"]
    assert "older code" in capsys.readouterr().err

    service.install()
    assert calls(managers)[-1] == "systemctl --user restart dot-sb-bridge.service"


def test_another_checkouts_bridge_is_left_alone(old_bridge: int, managers: Path) -> None:
    unit = service.unit_path()
    unit.parent.mkdir(parents=True)
    unit.write_text("[Service]\nExecStart=/elsewhere/bin/dot sb bridge serve\n")
    assert service.ensure_running(old_bridge)
    assert calls(managers) == []


def test_a_current_bridge_is_left_alone(managers: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    server = bridge.make_server(0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        unit = service.unit_path()
        unit.parent.mkdir(parents=True)
        unit.write_text(service.unit_text())
        monkeypatch.setattr(machine, "platform", lambda: "linux")
        assert service.ensure_running(server.server_address[1])
        assert sbx.bridge_port() == 1
        assert calls(managers) == []
    finally:
        server.shutdown()
        server.server_close()
