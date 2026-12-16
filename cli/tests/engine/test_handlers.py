from __future__ import annotations

import pytest

from dotcli.engine import handlers


def test_ai_handlers_are_registered_under_their_manifest_names() -> None:
    assert {
        "install_ai_claude",
        "install_ai_grok",
        "install_ai_opencode",
        "install_ai_antigravity",
        "generate_mcp_configs",
    } <= set(handlers.PYTHON_HANDLERS)
    assert handlers.defined("generate_mcp_configs", set())


def test_run_once_runs_a_handler_once_per_process(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    monkeypatch.setitem(handlers.PYTHON_HANDLERS, "demo", lambda: calls.append("demo"))
    monkeypatch.setattr(handlers, "_ran", set[str]())
    handlers.run_once("demo")
    handlers.run_once("demo")
    assert calls == ["demo"]
