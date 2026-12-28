"""Open web addresses over HTTPS only, redirects included.

``urllib.request.urlopen`` also accepts ``file:`` and ``http:`` addresses and follows a
redirect from HTTPS to plain HTTP, where anyone on the network path can change the data.
It also forwards every header, API keys included, to the host it is redirected to.
The errors are ``URLError``, so that callers handle them as any other network error.
"""
from __future__ import annotations

from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


def _require_https(url: str) -> None:
    if urlsplit(url).scheme.lower() != "https":
        raise URLError(f"indirizzo non HTTPS rifiutato: {url}")


class _HttpsRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _require_https(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise URLError("reindirizzamento rifiutato: la chiave non viene inviata ad altri indirizzi")


def _open(handler: HTTPRedirectHandler, request: str | Request, timeout: float):
    _require_https(request.full_url if isinstance(request, Request) else request)
    return build_opener(handler).open(request, timeout=timeout)


def urlopen(request: str | Request, timeout: float = 120):
    """Drop-in for ``urllib.request.urlopen`` for public sources."""
    return _open(_HttpsRedirects(), request, timeout)


def urlopen_with_key(request: Request, timeout: float = 120):
    """For requests that carry a key: no redirect is followed."""
    return _open(_NoRedirects(), request, timeout)
