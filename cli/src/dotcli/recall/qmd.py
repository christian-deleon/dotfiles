"""QMD (https://github.com/tobi/qmd), which embeds the export and searches it by meaning.
Every project has its own index, named after it, and its own server.

The server keeps the embedding model at hand, so a search takes a tenth of a second instead
of a few; QMD frees the graphics card after five idle minutes, and ``stop_idle`` ends the
server itself."""

from __future__ import annotations

import json
import os
import re
import signal
import socket
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, cast

from dotcli.core import fs, jsonfile, lock, paths, proc
from dotcli.core.errors import DotError
from dotcli.recall.config import Source

type Json = dict[str, Any]

COLLECTIONS = {
    "tickets": "**/*.md",
    "talks": "**/*.md",
    "commits": "**/*.md",
    "docs": "**/*.md",
    "notes": "**/*.md",
    "code": "**/*",
}
# QMD formats queries for Qwen's embedding models by the name in this path. On this kind of
# corpus it found the right ticket and the right code file more often than QMD's default.
_EMBED_MODEL = "hf:Qwen/Qwen3-Embedding-0.6B-GGUF/Qwen3-Embedding-0.6B-Q8_0.gguf"
_NVIDIA = Path("/usr/share/vulkan/icd.d/nvidia_icd.json")
_EMBEDDED = re.compile(r"Done!|already have embeddings")
GRACE = 5.0
"""Seconds QMD gets to exit once it says it is done; sometimes it never does."""
_START = 15.0


def _qmd() -> str:
    found = proc.which("qmd")
    if not found:
        raise DotError("recall is not installed on this machine (dot self install recall)")
    return found


def _env() -> dict[str, str]:
    """On a laptop with two graphics cards QMD would pick the integrated one."""
    if not _NVIDIA.exists():
        return {}
    return {"QMD_LLAMA_GPU": "vulkan", "VK_DRIVER_FILES": str(_NVIDIA)}


def _command(source: Source, *args: str) -> list[str]:
    return [_qmd(), "--index", source.name, *args]


def update(source: Source) -> None:
    """Point the index at the export and take in what changed there."""
    config: Json = {
        "collections": {
            kind: {"path": str(source.corpus / kind), "pattern": pattern}
            for kind, pattern in COLLECTIONS.items()
        },
        "models": {"embed": _EMBED_MODEL},
    }
    for kind in COLLECTIONS:
        (source.corpus / kind).mkdir(parents=True, exist_ok=True)
    file = paths.xdg_config() / "qmd" / f"{source.name}.yml"
    file.parent.mkdir(parents=True, exist_ok=True)
    fs.atomic_write(file, jsonfile.pretty(config))  # JSON is YAML
    done = proc.capture(_command(source, "update"), env=_env(), check=False, stderr=True)
    if done.returncode:
        raise DotError(f"qmd update failed: {(done.stderr or done.stdout).strip()[-300:]}")


def embed(source: Source) -> None:
    """Embed the entries that have no vectors yet; the log is ``embed.log``."""
    log = source.data / "embed.log"
    with log.open("w") as out:
        job = subprocess.Popen(
            _command(source, "embed", "--timeout", "0", "--chunk-strategy", "auto"),
            env={**os.environ, **_env()},
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=subprocess.STDOUT,
        )
    try:
        while job.poll() is None and not _EMBEDDED.search(log.read_text(errors="replace")):
            time.sleep(0.2)
        job.wait(timeout=GRACE)
    except subprocess.TimeoutExpired:
        pass
    finally:
        if job.poll() is None:
            job.kill()
            job.wait()
    said = log.read_text(errors="replace")
    if not _EMBEDDED.search(said):
        raise DotError(f"qmd embedded nothing: {said.strip()[-300:] or f'see {log}'}")


def _serve(source: Source, port: int) -> list[str]:
    # Named because QMD's default, localhost, can mean IPv6 only.
    where = ["--host", "127.0.0.1", "--port", str(port)]
    return ["--index", source.name, "mcp", "--http", *where]


def _record(source: Source) -> Path:
    return source.data / "server.json"


def running(source: Source) -> Json | None:
    """The project's live server. The process is checked to be this index's: after a reboot
    its id or port can belong to anything, another project's server included."""
    try:
        record = jsonfile.load_object(_record(source))
    except ValueError:
        return None
    if not record:
        return None
    command = proc.capture(
        ["ps", "-ww", "-o", "args=", "-p", str(record["pid"])], check=False
    ).stdout
    mine = " ".join(["", *_serve(source, record["port"])]) in command
    return record if mine else None


def _healthy(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1) as reply:
            return reply.status == 200
    except OSError:
        return False


def _port(source: Source) -> int:
    """The port of the project's server, started when it is not running."""
    source.data.mkdir(parents=True, exist_ok=True)
    with lock.held(source.data / "server.lock", timeout=_START + 5):
        record = running(source)
        if record and _healthy(record["port"]):
            return record["port"]
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port: int = probe.getsockname()[1]
        log = source.data / "server.log"
        with log.open("w") as out:
            job = subprocess.Popen(
                [_qmd(), *_serve(source, port)],
                env={**os.environ, **_env()},
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=out,
                start_new_session=True,
            )
        deadline = time.monotonic() + _START
        while not _healthy(port):
            if job.poll() is not None or time.monotonic() > deadline:
                job.kill()
                raise DotError(f"the search server did not start; see {log}")
            time.sleep(0.05)
        fs.atomic_write(_record(source), json.dumps({"pid": job.pid, "port": port}))
        return port


def ask(source: Source, query: Json) -> list[Json]:
    """The results of one structured query, best first."""
    _qmd()
    port = _port(source)
    _record(source).touch()
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/query",
        json.dumps(query).encode(),
        {"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as reply:
            return cast(list[Json], json.load(reply)["results"])
    except urllib.error.HTTPError as err:
        raise DotError(f"search failed: {err.read().decode(errors='replace')[:300]}") from err
    except OSError as err:
        raise DotError(f"search failed: {err}") from err


def stop_idle(source: Source, seconds: float) -> None:
    """End a server that answered nothing for ``seconds``: it holds about a gigabyte."""
    record = running(source)
    if record and time.time() - _record(source).stat().st_mtime >= seconds:
        os.kill(record["pid"], signal.SIGTERM)
        _record(source).unlink()
