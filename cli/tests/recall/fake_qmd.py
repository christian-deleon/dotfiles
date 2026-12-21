"""A ``qmd`` whose server answers from the index it was started for. Every result carries the
index's name, so a test sees at once when one project got another's answers."""

from __future__ import annotations

import sys
from pathlib import Path

from tests.engine.fakes import FakeBin

_SERVER = """
import json, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
index, port, folder = sys.argv[2], int(sys.argv[-2]), sys.argv[-1]
class Handler(BaseHTTPRequestHandler):
    def reply(self, body):
        self.send_response(200); self.end_headers(); self.wfile.write(json.dumps(body).encode())
    def do_GET(self): self.reply({"status": "ok"})
    def do_POST(self):
        asked = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        with open(f"{folder}/asked", "a") as log: log.write(json.dumps(asked) + "\\n")
        try: results = json.load(open(f"{folder}/{index}.json"))
        except OSError: results = []
        self.reply({"results": results})
    def log_message(self, *a): pass
HTTPServer(("127.0.0.1", port), Handler).serve_forever()
"""


def install(bin_: FakeBin, folder: Path) -> Path:
    """Put it on PATH. ``<folder>/<index>.json`` holds an index's results and
    ``<folder>/asked`` the queries; ``<folder>/embed`` replaces what ``embed`` does."""
    folder.mkdir(exist_ok=True)
    (folder / "server.py").write_text(_SERVER)
    bin_.add(
        "qmd",
        f'case "$3" in\n'
        f'  mcp) exec {sys.executable} "{folder}/server.py" "$@" "{folder}";;\n'
        f'  embed) if [ -f "{folder}/embed" ]; then . "{folder}/embed"; else echo "Done!"; fi;;\n'
        f"esac",
    )
    return folder
