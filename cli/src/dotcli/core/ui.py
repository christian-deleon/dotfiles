"""Terminal output: results on stdout, diagnostics on stderr."""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Sequence
from typing import Any


def out(text: str = "") -> None:
    print(text, flush=True)


def warn(message: str) -> None:
    print(f"dot: {message}", file=sys.stderr, flush=True)


def info(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def print_json(value: Any) -> None:
    print(json.dumps(value, indent=2, ensure_ascii=False), flush=True)


def interactive() -> bool:
    """True when both stdin and stdout are terminals, so prompting is safe."""
    return sys.stdin.isatty() and sys.stdout.isatty()


def table(rows: Sequence[Sequence[str]], gap: int = 2) -> str:
    """Left-aligned columns, like ``column -t`` but keeping empty cells."""
    if not rows:
        return ""
    widths = [max(len(row[i]) if i < len(row) else 0 for row in rows) for i in range(len(rows[0]))]
    lines: list[str] = []
    for row in rows:
        cells = [cell.ljust(widths[i]) for i, cell in enumerate(row)]
        lines.append((" " * gap).join(cells).rstrip())
    return "\n".join(lines)


def _read_answer(prompt: str) -> str | None:
    """One line from stdin after ``prompt`` on stderr; None at end of input."""
    print(prompt, end="", file=sys.stderr, flush=True)
    line = sys.stdin.readline()
    return line.strip() if line else None


def ask(prompt: str) -> str:
    """A line typed after ``prompt``, stripped; empty at end of input."""
    return _read_answer(prompt) or ""


def confirm(question: str) -> bool:
    """Ask a yes/no question that defaults to no."""
    answer = _read_answer(f"{question} (y/N): ")
    return answer is not None and answer.lower() == "y"


def pick(prompt: str, options: Sequence[str]) -> int | None:
    """The index the user chose from ``options``; None when they cancel.

    Uses fzf when it is installed, else a numbered list read from stdin.
    """
    import shutil

    if not options:
        return None
    if shutil.which("fzf"):
        found = _fzf(prompt, options, ["--no-multi"], 10)
        return found[0] if found else None

    for i, option in enumerate(options, 1):
        info(f"  {i}) {option}")
    while True:
        answer = _read_answer(f"{prompt} [1-{len(options)}, Enter to cancel]: ")
        if not answer:
            return None
        if answer.isdigit() and 1 <= int(answer) <= len(options):
            return int(answer) - 1


def _fzf(prompt: str, options: Sequence[str], extra: Sequence[str], rows: int) -> list[int] | None:
    """Indices fzf returned, in its output order; None when it was cancelled."""
    import subprocess

    lines = "".join(f"{i}\t{option}\n" for i, option in enumerate(options, 1))
    chosen = subprocess.run(
        [
            "fzf",
            "--prompt",
            f"{prompt} ",
            "--delimiter",
            "\t",
            "--with-nth",
            "2..",
            "--height",
            str(min(len(options), rows) + 2),
            "--layout",
            "reverse",
            *extra,
        ],
        input=lines,
        stdout=subprocess.PIPE,
        text=True,
        check=False,
    )
    if chosen.returncode != 0:
        return None
    numbers = [line.partition("\t")[0] for line in chosen.stdout.splitlines()]
    return [int(n) - 1 for n in numbers if n.isdigit()]


def pick_many(
    prompt: str, options: Sequence[str], selected: set[int] | None = None
) -> list[int] | None:
    """The indices the user chose, in option order; None when they cancel.

    ``selected`` starts preselected. fzf takes TAB to toggle; the numbered fallback
    takes numbers separated by spaces, Enter for the preselection, ``-`` for none.
    """
    import shutil

    if not options:
        return []
    preset = sorted(selected or ())
    if shutil.which("fzf"):
        bind = "".join(f"pos({i + 1})+select+" for i in preset)
        extra = ["--multi", "--header", "TAB: toggle, ENTER: accept"]
        if bind:
            extra += ["--bind", f"load:{bind}first"]
        found = _fzf(prompt, options, extra, 25)
        return None if found is None else sorted(set(found))

    for i, option in enumerate(options, 1):
        mark = "*" if i - 1 in preset else " "
        info(f" {mark}{i}) {option}")
    while True:
        answer = _read_answer(f"{prompt} [numbers, Enter keeps *, - for none]: ")
        if answer is None:
            return None
        if not answer:
            return preset
        if answer == "-":
            return []
        words = answer.replace(",", " ").split()
        if all(w.isdigit() and 1 <= int(w) <= len(options) for w in words):
            return sorted({int(w) - 1 for w in words})


def color_enabled(stream: Any = sys.stderr) -> bool:
    return hasattr(stream, "isatty") and stream.isatty() and "NO_COLOR" not in os.environ
