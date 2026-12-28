"""One way to receive a source file: complete, within a size limit, or an error.

``response.read(n)`` and ``shutil.copyfileobj`` do not complain when the connection
drops halfway: they just return fewer bytes, and a shortened CSV can still be read
(50 families become 5). Here the bytes received are compared with ``Content-Length``.
When the server does not declare a length, only the errors of the connection are seen.
"""
from __future__ import annotations

import http.client
from collections.abc import Iterator
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request

from .https_open import urlopen

CHUNK = 1024 * 1024


class IncompleteDownload(http.client.HTTPException, OSError):
    """Fewer (or more) bytes than declared, or a connection dropped while reading."""


def _declared(response) -> int | None:
    value = (getattr(response, "headers", None) or {}).get("Content-Length")
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def chunks(response, url: str, max_bytes: int) -> Iterator[bytes]:
    """Pieces of the body; raises after the last one if the body is not complete."""
    declared, size = _declared(response), 0
    too_large = f"{url}: file oltre {max_bytes // CHUNK} MB, scaricamento interrotto"
    if declared is not None and declared > max_bytes:
        raise ValueError(too_large)
    while True:
        try:
            chunk = response.read(CHUNK)
        except http.client.HTTPException as exc:
            raise IncompleteDownload(f"file incompleto da {url}: connessione caduta dopo {size} byte") from exc
        if not chunk:
            break
        size += len(chunk)
        if size > max_bytes:
            raise ValueError(too_large)
        yield chunk
    if declared is not None and size != declared:
        raise IncompleteDownload(f"file incompleto da {url}: ricevuti {size} byte su {declared}")


def read_all(response, url: str, max_bytes: int) -> bytes:
    return b"".join(chunks(response, url, max_bytes))


def save(response, target: Path, url: str, max_bytes: int) -> None:
    """Write the body to ``target``; an incomplete file is not left behind."""
    try:
        with target.open("wb") as stream:
            for chunk in chunks(response, url, max_bytes):
                stream.write(chunk)
    except BaseException:
        target.unlink(missing_ok=True)
        raise


def fetch(url: str, *, source: str, headers: dict[str, str], max_bytes: int,
          timeout: int = 180, opener=urlopen) -> bytes:
    """The whole file in memory, with network errors that name the ``source``."""
    try:
        with opener(Request(url, headers=headers), timeout=timeout) as response:
            data = read_all(response, url, max_bytes)
    except HTTPError as exc:
        raise RuntimeError(f"{source} HTTP {exc.code} per {url}") from exc
    except (URLError, TimeoutError) as exc:
        raise RuntimeError(f"Errore di rete verso {source}: {exc}") from exc
    if len(data) < 100:
        raise RuntimeError(f"Risposta vuota da {url}")
    return data
