"""One small HTTP helper: no environment proxies, no redirects, bounded bodies.

Credentials travel only to the configured OC, so neither a proxy variable
nor a redirect may carry them anywhere else.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from urllib.parse import urlsplit

MAX_BODY = 4_000_000


class HttpError(RuntimeError):
    """The request could not be completed; never carries a credential or body."""

    def __init__(self, message: str, *, status: int | None = None, body: bytes = b"") -> None:
        super().__init__(message)
        self.status = status
        self.body = body[:2000]

    def detail(self) -> str:
        try:
            value = json.loads(self.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return ""
        if isinstance(value, dict):
            for key in ("error", "detail", "message"):
                if isinstance(value.get(key), str):
                    return value[key][:300]
        return ""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # noqa: D401 - urllib hook
        return None


_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())


def check_base_url(value: str, *, allow_http_hosts: tuple[str, ...] = ("127.0.0.1", "localhost", "::1")) -> str:
    """An ``https`` origin, or ``http`` to this machine only; returned without a trailing slash."""

    text = str(value or "").strip().rstrip("/")
    parts = urlsplit(text)
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise ValueError("地址必须以 https:// 开头，例如 https://oc.example.com")
    if parts.username or parts.password or parts.query or parts.fragment:
        raise ValueError("地址里不能带用户名、密码、查询参数或片段")
    if parts.scheme == "http" and parts.hostname not in allow_http_hosts:
        raise ValueError("远程 OC 必须使用 https://")
    return text


def request(method: str, url: str, *, headers: dict[str, str] | None = None,
            body: bytes | dict | None = None, timeout: float = 30.0,
            limit: int = MAX_BODY) -> tuple[int, dict[str, str], bytes]:
    """Send one request; a non-2xx answer raises :class:`HttpError` with its status."""

    data = body
    sent = dict(headers or {})
    if isinstance(body, dict):
        data = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        sent.setdefault("Content-Type", "application/json")
    sent.setdefault("User-Agent", "oc-hosting/1")
    prepared = urllib.request.Request(url, data=data, method=method, headers=sent)
    try:
        with _OPENER.open(prepared, timeout=timeout) as response:
            raw = response.read(limit + 1)
            if len(raw) > limit:
                raise HttpError("response too large", status=response.status)
            return response.status, {k.lower(): v for k, v in response.headers.items()}, raw
    except urllib.error.HTTPError as error:
        try:
            raw = error.read(4000)
        except Exception:
            raw = b""
        raise HttpError(f"HTTP {error.code}", status=error.code, body=raw) from None
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        reason = getattr(error, "reason", error)
        raise HttpError(f"unreachable ({type(reason).__name__})") from None


def open_stream(url: str, *, headers: dict[str, str] | None = None, timeout: float = 45.0):
    """Open a long-lived GET (server-sent events); the caller reads lines and closes it.

    *timeout* bounds every read, so a silent connection ends instead of hanging.
    """

    sent = {"Accept": "text/event-stream", "User-Agent": "oc-hosting/1", **(headers or {})}
    prepared = urllib.request.Request(url, method="GET", headers=sent)
    try:
        return _OPENER.open(prepared, timeout=timeout)
    except urllib.error.HTTPError as error:
        try:
            raw = error.read(4000)
        except Exception:
            raw = b""
        raise HttpError(f"HTTP {error.code}", status=error.code, body=raw) from None
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        reason = getattr(error, "reason", error)
        raise HttpError(f"unreachable ({type(reason).__name__})") from None


def json_request(method: str, url: str, *, headers: dict[str, str] | None = None,
                 body: dict | None = None, timeout: float = 30.0) -> object:
    status, _, raw = request(method, url, headers={"Accept": "application/json", **(headers or {})},
                             body=body, timeout=timeout)
    if not raw:
        return {}
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise HttpError("invalid JSON", status=status) from None


__all__ = ["HttpError", "check_base_url", "json_request", "open_stream", "request"]
