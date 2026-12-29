from __future__ import annotations

import re

import pytest

from dotcli.ai import grok_toml

COMPAT = (
    "[compat.claude]\nskills = false\nrules = false\nagents = false\nmcps = false\n"
    "hooks = false\nsessions = false\n"
    "\n[compat.cursor]\nrules = false\nhooks = false\n"
)
TRUST_OFF = "[folder_trust]\nenabled = false\n"

SEED = """\
[cli]
auto_update = true

[models]
default = "grok-build"
web_search = "grok-4.20-multi-agent"

[ui]
theme = "tokyonight"
fork_secondary_model = "grok-build"

[subagents]
enabled = true
default_model = "grok-build"
"""

OVERLAY = """\
[models]
default = "us-gov.xai.grok-4.6"
web_search = "us-gov.xai.grok-4.6"
hidden_models = ["grok-4.6", "grok-4.5"]
session_summary = "us-gov.xai.grok-4.6"
max_retries = 2

[ui]
fork_secondary_model = "us-gov.xai.grok-4.6"

[subagents]
default_model = "us-gov.xai.grok-4.6"

[model."us-gov.xai.grok-4.6"]
model = "us-gov.xai.grok-4.6"
base_url = "http://127.0.0.1:18787/openai/v1"
name = "GovCloud Grok 4.6"
api_backend = "responses"
env_key = "GROK_BEDROCK_API_KEY"
context_window = 500000
"""


def test_merge_forces_folder_trust_off() -> None:
    text = grok_toml.merge_config("[cli]\nauto_update = true\n")
    assert re.search(r"(?m)^\[folder_trust\]\nenabled = false\n", text)


def test_merge_replaces_existing_folder_trust_on() -> None:
    text = grok_toml.merge_config("[cli]\nauto_update = true\n\n[folder_trust]\nenabled = true\n")
    assert re.search(r"(?m)^\[folder_trust\]\nenabled = false\n", text)
    assert not re.search(r"(?m)^enabled = true\n", text)
    assert text.count("[folder_trust]") == 1


def test_merge_replaces_existing_cursor_compat() -> None:
    text = grok_toml.merge_config("[compat.cursor]\nrules = true\nhooks = true\n\n[cli]\nx = 1\n")
    assert text == f"[cli]\nx = 1\n\n{COMPAT}\n{TRUST_OFF}"


def test_merge_layout() -> None:
    assert grok_toml.merge_config("[cli]\nauto_update = true\n") == (
        f"[cli]\nauto_update = true\n\n{COMPAT}\n{TRUST_OFF}"
    )
    assert grok_toml.merge_config("") == f"{COMPAT}\n{TRUST_OFF}"


def test_merge_is_idempotent() -> None:
    once = grok_toml.merge_config(SEED)
    assert grok_toml.merge_config(once) == once


def test_overlay_pins_bedrock_and_keeps_personal_ui() -> None:
    text = grok_toml.overlay_config(SEED, OVERLAY)
    assert 'default = "us-gov.xai.grok-4.6"' in text
    assert 'default = "grok-build"' not in text
    assert 'theme = "tokyonight"' in text
    assert 'fork_secondary_model = "us-gov.xai.grok-4.6"' in text
    assert '[model."us-gov.xai.grok-4.6"]' in text
    assert 'name = "GovCloud Grok 4.6"' in text
    assert "enabled = true" in text


def test_overlay_reapply_is_idempotent() -> None:
    once = grok_toml.overlay_config(SEED, OVERLAY)
    twice = grok_toml.overlay_config(once, OVERLAY)
    assert twice.count('[model."us-gov.xai.grok-4.6"]') == 1
    assert twice.count('default = "us-gov.xai.grok-4.6"') == 1


def test_overlay_replaces_an_existing_model_table() -> None:
    live = SEED + '\n[model."us-gov.xai.grok-4.6"]\nname = "old"\n'
    text = grok_toml.overlay_config(live, OVERLAY)
    assert 'name = "GovCloud Grok 4.6"' in text
    assert 'name = "old"' not in text


def test_overlay_ignores_mcp_tables() -> None:
    text = grok_toml.overlay_config(SEED, '[mcp_servers.x]\ncommand = "y"\n')
    assert "mcp_servers" not in text


def test_overlay_upserts_multiline_values() -> None:
    live = '[tools]\nlist = [\n  "a",\n  "b",\n]\nother = 1\n'
    text = grok_toml.overlay_config(live, '[tools]\nlist = ["c"]\n')
    assert text == '[tools]\nlist = ["c"]\nother = 1\n'


def test_mcp_tables_replace_old_ones_and_leave_disabled_list() -> None:
    live = (
        "[tools]\n"
        'disabled_mcp_servers = [ "github", "other" ] # off\n'
        "\n"
        "[mcp_servers.stale]\n"
        'command = "x"\n'
    )
    servers: dict[str, object] = {
        "context7": {"command": "npx", "args": ["-y", "c7"], "env": {"K": 'v"q'}},
        "github": {"type": "http", "url": "https://h/mcp", "headers": {"Authorization": "B t"}},
        "bare": {"url": "https://u"},
    }
    text = grok_toml.merge_config(live, servers, {"context7", "github", "bare"})
    assert text == (
        "[tools]\n"
        'disabled_mcp_servers = [ "other" ]\n'
        "\n"
        f"{COMPAT}\n{TRUST_OFF}\n"
        "[mcp_servers.context7]\n"
        'command = "npx"\n'
        'args = [ "-y", "c7" ]\n'
        'env = { K = "v\\"q" }\n'
        "enabled = true\n"
        "\n"
        "[mcp_servers.github]\n"
        'url = "https://h/mcp"\n'
        'headers = { Authorization = "B t" }\n'
        "enabled = true\n"
        "\n"
        "[mcp_servers.bare]\n"
        'url = "https://u"\n'
        "enabled = true\n"
    )
    assert grok_toml.merge_config(text, servers, {"context7", "github", "bare"}) == text


def test_control_characters_in_secrets_stay_valid_toml() -> None:
    import tomlkit

    text = grok_toml.merge_config("", {"s": {"command": "c", "env": {"T": "a\nb"}}}, {"s"})
    assert tomlkit.parse(text)["mcp_servers"]["s"]["env"]["T"] == "a\nb"  # type: ignore[index]


def test_values() -> None:
    assert grok_toml.toml_value(True) == "true"
    assert grok_toml.toml_value(3) == "3"
    assert grok_toml.toml_value(1.5) == "1.5"
    assert grok_toml.toml_value(["a", 1]) == '[ "a", 1 ]'


def _config_pass(text: str, overlays: tuple[str, ...]) -> str:
    """What grok.ensure_config does to the live file on every run."""
    text = grok_toml.merge_config(text)
    for i, overlay in enumerate(overlays):
        if i:
            text = grok_toml.merge_config(text)
        text = grok_toml.overlay_config(text, overlay)
    return text


@pytest.mark.parametrize("overlays", [(OVERLAY,), (OVERLAY, '[ui]\ntheme = "work"\n')])
def test_a_run_that_skips_mcp_leaves_the_last_full_run_alone(overlays: tuple[str, ...]) -> None:
    seed = SEED + f"\n{TRUST_OFF}\n{COMPAT}\n[plugins]\nenabled = true\n"
    servers = {"context7": {"command": "npx", "args": ["-y", "c7"]}, "web": {"url": "https://w"}}
    full = grok_toml.merge_config(_config_pass(seed, overlays), servers, {"context7"})
    assert _config_pass(full, overlays) == full
    assert grok_toml.merge_config(_config_pass(full, overlays), servers, {"context7"}) == full
