"""HTTP for release installs: one request without following redirects, and downloads."""

from __future__ import annotations

import shutil
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urljoin

_AGENT = {"User-Agent": "dot-cli"}


@dataclass(frozen=True)
class Response:
    code: int
    location: str
    """The absolute redirect target; empty when it did not redirect."""
    body: str


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


def probe(url: str, timeout: float = 30) -> Response:
    """GET ``url`` once. Raises OSError when it cannot be reached."""
    opener = urllib.request.build_opener(_NoRedirect)
    request = urllib.request.Request(url, headers=_AGENT)
    try:
        with opener.open(request, timeout=timeout) as answer:
            return Response(answer.status, "", answer.read(65536).decode(errors="replace"))
    except urllib.error.HTTPError as err:
        location = err.headers.get("Location") or ""
        return Response(err.code, urljoin(url, location) if location else "", "")


def download(url: str, dest: Path, *, retries: int = 2, timeout: float = 120) -> None:
    """Save ``url`` to ``dest``, following redirects. Raises OSError on failure."""
    last: OSError | None = None
    for _ in range(retries + 1):
        try:
            request = urllib.request.Request(url, headers=_AGENT)
            with urllib.request.urlopen(request, timeout=timeout) as answer, dest.open("wb") as out:
                shutil.copyfileobj(answer, out)
            return
        except OSError as err:
            last = err
    assert last is not None
    raise last
