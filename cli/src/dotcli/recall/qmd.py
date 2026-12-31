"""QMD (https://github.com/tobi/qmd), which embeds the export and searches it by meaning.
Every project has its own index, named after it, and its own server.

The server (recall/server.mjs) keeps the embedding model at hand, so a search takes a tenth of
a second instead of a few. QMD frees the graphics card after five idle minutes, and the server
ends itself after thirty."""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import socket
import subprocess
import time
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
EMBED_MODEL = "hf:Qwen/Qwen3-Embedding-0.6B-GGUF/Qwen3-Embedding-0.6B-Q8_0.gguf"
_NVIDIA = Path("/usr/share/vulkan/icd.d/nvidia_icd.json")
_EMBEDDED = re.compile(r"Done!|already have embeddings")
GRACE = 5.0
"""Seconds QMD gets to exit once it says it is done; sometimes it never does."""
_START = 15.0
_LOG_LIMIT = 1_000_000
"""Bytes of ``server.log`` kept; it outlives servers so a timeout can be looked up later."""


def require() -> str:
    """Where QMD is; an error that says how to get it when it is not installed."""
    found = proc.which("qmd")
    if not found:
        raise DotError("recall is not installed on this machine (dot self install recall)")
    return found


def _env() -> dict[str, str]:
    # Set in the caller's shell, these would point every project at one index.
    env = {"INDEX_PATH": "", "QMD_CONFIG_DIR": ""}
    if _NVIDIA.exists():
        # On a laptop with two graphics cards QMD would pick the integrated one.
        env |= {"QMD_LLAMA_GPU": "vulkan", "VK_DRIVER_FILES": str(_NVIDIA)}
    return env


def _config(source: Source) -> Path:
    return paths.xdg_config() / "qmd" / f"{source.name}.yml"


def _command(source: Source, *args: str) -> list[str]:
    return [require(), "--index", source.name, *args]


def update(source: Source) -> None:
    """Point the index at the export and take in what changed there."""
    config: Json = {
        "collections": {
            kind: {"path": str(source.corpus / kind), "pattern": pattern}
            for kind, pattern in COLLECTIONS.items()
        },
        "models": {"embed": EMBED_MODEL},
    }
    for kind in COLLECTIONS:
        (source.corpus / kind).mkdir(parents=True, exist_ok=True)
    file = _config(source)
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


def _script() -> Path:
    return paths.dotfiles_dir() / "recall/server.mjs"


def _socket(source: Source) -> Path:
    """Where the project's server listens. Named after the data folder, the model and the
    server's own code, so the socket itself says whose server it is, also between two homes that
    share a runtime folder, that it can read the index, and that it knows what it is asked: a
    server in use outlives an update."""
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    made_of = f"{source.data}\n{EMBED_MODEL}\n{_script().read_text()}"
    name = hashlib.sha256(made_of.encode()).hexdigest()[:16]
    return Path(runtime or source.data) / f"dot-recall-{name}.sock"


def answers(source: Source) -> bool:
    """Whether the project's server is up. A busy one is: the kernel takes the connection."""
    with socket.socket(socket.AF_UNIX) as probe:
        try:
            probe.connect(str(_socket(source)))
        except OSError:
            return False
        return True


def serve(source: Source) -> None:
    """Start the project's server unless it is up."""
    package = Path(require()).resolve().parents[1]
    if not _config(source).exists():
        # It would settle on QMD's own model and keep it, whatever the index is made with.
        raise DotError(f"{source.name} is not indexed yet (dot recall refresh)")
    if answers(source):
        return
    source.data.mkdir(parents=True, exist_ok=True)
    with lock.held(source.data / "server.lock", timeout=_START + 5):
        if answers(source):
            return
        log = source.data / "server.log"
        grown = log.exists() and log.stat().st_size > _LOG_LIMIT
        with log.open("w" if grown else "a") as out:
            job = subprocess.Popen(
                [
                    "node",
                    _script(),
                    package,
                    paths.xdg_cache() / "qmd" / f"{source.name}.sqlite",
                    _config(source),
                    _socket(source),
                ],
                env={**os.environ, **_env()},
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=out,
                start_new_session=True,
            )
        deadline = time.monotonic() + _START
        while not answers(source):
            if job.poll() is not None or time.monotonic() > deadline:
                job.kill()
                raise DotError(f"the search server did not start; see {log}")
            time.sleep(0.05)


class _Connection(http.client.HTTPConnection):
    def __init__(self, path: Path) -> None:
        super().__init__("localhost", timeout=60)
        self._path = path

    def connect(self) -> None:
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(self.timeout)
        self.sock.connect(str(self._path))


def ask(source: Source, query: Json) -> list[Json]:
    """The entries that answer ``query``, in the order its ``by`` names."""
    serve(source)
    link = _Connection(_socket(source))
    try:
        link.request("POST", "/", json.dumps(query))
        reply = cast(Json, json.load(link.getresponse()))
    except (OSError, http.client.HTTPException, ValueError) as err:
        raise DotError(f"search failed: {err}") from err
    finally:
        link.close()
    if "error" in reply:
        raise DotError(f"search failed: {reply['error'][:300]}")
    return cast(list[Json], reply["results"])
