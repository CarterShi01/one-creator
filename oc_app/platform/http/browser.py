"""Browser-facing transport rules shared by every OC App HTTP surface."""

from __future__ import annotations

from collections.abc import Iterable
from urllib.parse import urlsplit

from .asgi import headers
from .authentication import SESSION_COOKIE, cookie_value

_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def normalize_origin(value: str) -> str:
    return str(value or "").strip().rstrip("/")


def cross_site_rejection(scope: dict, allowed_origins: Iterable[str]) -> str | None:
    """Reject a cookie-authenticated state change that a foreign site could forge.

    Only requests that would be authenticated by the ambient ``oc_session``
    cookie are checked: an explicit ``Authorization`` header is never sent
    automatically by a browser.  A same-origin request proves itself with an
    allowed ``Origin`` or ``Sec-Fetch-Site: same-origin``.
    """

    method = str(scope.get("method") or "GET").upper()
    if method in _SAFE_METHODS:
        return None
    request = headers(scope)
    if request.get("authorization"):
        return None
    if cookie_value(request.get("cookie"), SESSION_COOKIE) is None:
        return None
    if request.get("sec-fetch-site", "").lower() == "same-origin":
        return None
    origin = normalize_origin(request.get("origin", ""))
    allowed = {normalize_origin(item) for item in allowed_origins if normalize_origin(item)}
    if origin and origin in allowed:
        return None
    # Same-origin by construction: the page's Origin names the very host the
    # browser sent this request to. Neither header can be set by page script.
    host = request.get("host", "").strip().lower()
    if origin and host and urlsplit(origin).netloc.lower() == host:
        return None
    return "cross_site_request"


__all__ = ["cross_site_rejection", "normalize_origin"]
