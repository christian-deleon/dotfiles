from __future__ import annotations

from pathlib import Path

import pytest

from dotcli.core import localrc


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("", None),
        ('export DOTFILES_PROFILE="desk"\n', "desk"),
        ("export DOTFILES_PROFILE=desk\n", "desk"),
        ('export DOTFILES_PROFILE="desk"\nexport DOTFILES_PROFILE=server\n', "server"),
        ('export DOTFILES_PROFILE=desk\nexport DOTFILES_PROFILE=""\n', None),
        ("# export DOTFILES_PROFILE=desk\nDOTFILES_PROFILE=desk\n", None),
    ],
)
def test_profile_pin(tmp_path: Path, text: str, expected: str | None) -> None:
    file = tmp_path / ".localrc"
    file.write_text(text)
    assert localrc.pinned_profile(file) == expected


def test_no_localrc_means_no_pin(tmp_path: Path) -> None:
    assert localrc.pinned_profile(tmp_path / ".localrc") is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("", None),
        ('export AI_TOOL="cca"\nexport AI_TOOL_RESUME="cca -c"\n', "cca"),
        ("export AI_TOOL=gra\nexport AI_TOOL=oca\n", "gra"),
        ('export AI_TOOL_RESUME="cca -c"\n', None),
        ('  export AI_TOOL="cca"\n', None),
    ],
)
def test_ai_tool_reads_the_first_line(tmp_path: Path, text: str, expected: str | None) -> None:
    file = tmp_path / ".localrc"
    file.write_text(text)
    assert localrc.ai_tool(file) == expected


def test_write_ai_tool_appends_a_block_to_a_file_without_one(tmp_path: Path) -> None:
    file = tmp_path / ".localrc"
    file.write_text("export FOO=1\n")
    backups: list[Path] = []
    localrc.write_ai_tool("cca", "cca -c", path=file, backup=backups.append)
    assert file.read_text() == (
        "export FOO=1\n"
        "\n"
        "# AI CLI tool (tav, wtc, wta)\n"
        'export AI_TOOL="cca"\n'
        'export AI_TOOL_RESUME="cca -c"\n'
    )
    assert backups == []


def test_write_ai_tool_replaces_the_old_block_and_backs_up_first(tmp_path: Path) -> None:
    file = tmp_path / ".localrc"
    file.write_text(
        "export FOO=1\n"
        "\n"
        "# AI CLI tool (tav, wtc, wta)\n"
        'export AI_TOOL="cca"\n'
        'export AI_TOOL_RESUME="cca -c"\n'
        'export AI_TOOL_PIPE="x"\n'
        "export BAR=2"
    )
    seen: list[str] = []
    localrc.write_ai_tool("gra", "gra -c", path=file, backup=lambda p: seen.append(p.read_text()))
    assert seen and "AI_TOOL_PIPE" in seen[0]
    assert file.read_text() == (
        "export FOO=1\n"
        "\n"
        "export BAR=2\n"
        "\n"
        "# AI CLI tool (tav, wtc, wta)\n"
        'export AI_TOOL="gra"\n'
        'export AI_TOOL_RESUME="gra -c"\n'
    )


def test_write_ai_tool_creates_the_file_without_a_leading_blank(tmp_path: Path) -> None:
    file = tmp_path / ".localrc"
    localrc.write_ai_tool("oca", "oca -c", path=file, backup=lambda _p: None)
    assert file.read_text() == (
        '# AI CLI tool (tav, wtc, wta)\nexport AI_TOOL="oca"\nexport AI_TOOL_RESUME="oca -c"\n'
    )


def test_write_ai_tool_after_a_line_without_newline(tmp_path: Path) -> None:
    file = tmp_path / ".localrc"
    file.write_text("export FOO=1")
    localrc.write_ai_tool("aga", "aga -c", path=file, backup=lambda _p: None)
    assert file.read_text().startswith("export FOO=1\n# AI CLI tool")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("", None),
        ("export BEDROCK_AWS_ACCOUNT_ID=123\n", "123"),
        ('BEDROCK_AWS_ACCOUNT_ID="456"\n', "456"),
        ("export BEDROCK_AWS_ACCOUNT_ID='1'\nexport BEDROCK_AWS_ACCOUNT_ID=2\n", "2"),
        ("# export BEDROCK_AWS_ACCOUNT_ID=9\n", None),
    ],
)
def test_assigned_value(tmp_path: Path, text: str, expected: str | None) -> None:
    file = tmp_path / ".localrc"
    file.write_text(text)
    assert localrc.assigned("BEDROCK_AWS_ACCOUNT_ID", file) == expected
