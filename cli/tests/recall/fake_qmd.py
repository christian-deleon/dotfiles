"""A ``qmd``, and a ``node`` whose search server answers from the index it was started for, so
a test sees at once when one project got another's answers."""

from __future__ import annotations

import contextlib
import os
import signal
import sys
from pathlib import Path

from tests.engine.fakes import FakeBin

_SERVER = """
import json, os, socketserver, sys
from http.server import BaseHTTPRequestHandler
folder, socket = sys.argv[1], sys.argv[-1]
index = os.path.basename(sys.argv[-3]).removesuffix(".sqlite")
class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        asked = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        with open(f"{folder}/asked", "a") as log: log.write(json.dumps(asked) + "\\n")
        try: results = json.load(open(f"{folder}/{index}.json"))
        except OSError: results = []
        body = json.dumps({"results": results[: asked["limit"]]}).encode()
        self.send_response(200); self.end_headers(); self.wfile.write(body)
    def log_message(self, *a): pass
with open(f"{folder}/pids", "a") as pids: pids.write(f"{os.getpid()}\\n")
if os.path.exists(socket): os.unlink(socket)
print(f"serving {os.getpid()}", flush=True)
socketserver.UnixStreamServer(socket, Handler).serve_forever()
"""


def install(bin_: FakeBin, folder: Path) -> Path:
    """Put it on PATH. ``<folder>/<index>.json`` holds an index's results and
    ``<folder>/asked`` the queries; ``<folder>/embed`` replaces what ``embed`` does."""
    folder.mkdir(exist_ok=True)
    (folder / "server.py").write_text(_SERVER)
    bin_.add(
        "qmd",
        f'case "$3" in\n'
        f'  embed) if [ -f "{folder}/embed" ]; then . "{folder}/embed"; else echo "Done!"; fi;;\n'
        f"esac",
    )
    bin_.add("node", f'exec {sys.executable} "{folder}/server.py" "{folder}" "$@"')
    return folder


def stop(folder: Path) -> None:
    """End every server that was started."""
    pids = folder / "pids"
    for pid in pids.read_text().split() if pids.exists() else []:
        with contextlib.suppress(ProcessLookupError):
            os.kill(int(pid), signal.SIGKILL)
