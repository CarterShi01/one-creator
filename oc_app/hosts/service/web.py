"""The Edge responsibility, served in-process by OC App.

The containerized release placed an Nginx ``edge`` in front of OC App to serve
the Web Workspace, forward ``/v1``, ``/mcp`` and the machine routes, and apply
the browser-security contract.  A native Instance has no separate edge
process, so this module carries the same contract
(``deployment/server/nginx.conf.template``):

* only ``/v1/``, ``/mcp`` and the canonical public machine routes reach the
  application; machine routes are forwarded without browser cookies except
  the MCP OAuth consent page;
* ``/api/*`` other than ``/api/setup`` and the bare ``/v1`` are 404;
* official-account paths redirect to the official Home;
* everything else is the Web Workspace build: hashed ``/assets`` are
  immutable, documents are never cached, unknown paths fall back to the SPA;
* every response carries the same security headers.

Enabled only when ``OC_WEB_ROOT`` names a build directory.
"""

from __future__ import annotations

import mimetypes
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from oc_app.http_api.public_surface import public_surface

_OFFICIAL_ACCOUNT_PATHS = frozenset({"/account", "/account/", "/console", "/console/",
                                     "/app", "/app/"})
#: Machine routes a person reaches in the browser with the session cookie.
_BROWSER_SESSION_MACHINE_PATHS = frozenset({"/oauth/authorize"})
_NO_CACHE = b"no-cache, no-store, must-revalidate"
_IMMUTABLE = b"public, max-age=31536000, immutable"
_HANDBOOK_CSP = (
    "default-src 'self'; base-uri 'self'; object-src 'none'; frame-ancestors 'self'; "
    "connect-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'none'; "
    "form-action 'self'"
)
_CHUNK = 64 * 1024

mimetypes.add_type("application/manifest+json", ".webmanifest")
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("application/wasm", ".wasm")


def _security_headers(workbench_origin: str) -> list[tuple[bytes, bytes]]:
    frame_src = f" frame-src {workbench_origin};" if workbench_origin else ""
    csp = (
        "default-src 'self'; base-uri 'self'; object-src 'none'; frame-ancestors 'self';"
        f"{frame_src} connect-src 'self'; img-src 'self' data:; font-src 'self'; "
        "style-src 'self' 'unsafe-inline'; script-src 'self'; worker-src 'self'; "
        "manifest-src 'self'; media-src 'self' blob:; form-action 'self'"
    )
    return [
        (b"content-security-policy", csp.encode()),
        (b"x-content-type-options", b"nosniff"),
        (b"referrer-policy", b"no-referrer"),
        (b"x-frame-options", b"SAMEORIGIN"),
        (b"permissions-policy", b"camera=(), microphone=(self), geolocation=()"),
    ]


@dataclass(frozen=True, slots=True)
class WebEdge:
    root: Path
    official_origin: str = ""
    workbench_origin: str = ""

    @classmethod
    def from_environment(cls, environ: dict[str, str] | None = None) -> "WebEdge | None":
        env = os.environ if environ is None else environ
        value = str(env.get("OC_WEB_ROOT", "") or "").strip()
        if not value:
            return None
        root = Path(value).resolve()
        if not (root / "index.html").is_file():
            raise RuntimeError("OC_WEB_ROOT must name a Web Workspace build with index.html")
        return cls(
            root=root,
            official_origin=str(env.get("OC_OFFICIAL_HOME_ORIGIN", "") or "").rstrip("/"),
            workbench_origin=str(env.get("OC_WEB_WORKBENCH_ORIGIN", "") or "").rstrip("/"),
        )

    # -------------------------------------------------------------- routing
    @staticmethod
    def application_path(path: str) -> bool:
        """True when OC App (not the Web build) answers *path*."""
        if path.startswith("/v1/") or path == "/mcp" or path.startswith("/mcp/"):
            return True
        if path in {"/health/live"}:
            return True
        return any(row.covers(path) for row in _machine_routes())

    @staticmethod
    def strips_cookies(path: str) -> bool:
        """Machine routes never see browser cookies (nginx parity)."""
        if path.startswith("/v1/") or path in _BROWSER_SESSION_MACHINE_PATHS:
            return False
        return path == "/mcp" or path.startswith("/mcp/") or any(
            row.covers(path) for row in _machine_routes())

    async def try_handle(self, scope: dict, receive: Any, send: Any) -> bool:
        """Answer every non-application path; return False to pass through."""
        path = str(scope.get("path") or "/")
        if self.application_path(path):
            if self.strips_cookies(path):
                scope["headers"] = [(name, value) for name, value in scope.get("headers", [])
                                    if name.lower() != b"cookie"]
            return False
        method = str(scope.get("method") or "GET").upper()
        if path == "/healthz":
            await self._respond(send, 200, b"ok\n", content_type=b"text/plain",
                                method=method, cache=None)
            return True
        if path in _OFFICIAL_ACCOUNT_PATHS and self.official_origin:
            query = scope.get("query_string") or b""
            target = self.official_origin + "/account" + (("?" + query.decode("latin-1")) if query else "")
            await self._redirect(send, 303, target)
            return True
        if path == "/v1" or path.startswith("/api/"):
            await self._respond(send, 404, b'{"error":"not_found"}',
                                content_type=b"application/json", method=method)
            return True
        if method not in {"GET", "HEAD"}:
            await self._respond(send, 405, b'{"error":"method_not_allowed"}',
                                content_type=b"application/json", method=method)
            return True
        if path == "/cockpit/":
            await self._redirect(send, 308, "/cockpit" + _query(scope))
            return True
        if path == "/handbook":
            await self._redirect(send, 308, "/handbook/")
            return True
        if path.startswith("/handbook/"):
            file = self._resolve(path, directory_index=True)
            if file is None:
                await self._respond(send, 404, b"not found\n", content_type=b"text/plain",
                                    method=method)
            else:
                await self._file(send, file, method=method, cache=_NO_CACHE,
                                 extra=[(b"content-security-policy", _HANDBOOK_CSP.encode())],
                                 replace_csp=True)
            return True
        if path.startswith("/assets/"):
            file = self._resolve(path)
            if file is None:
                await self._respond(send, 404, b"not found\n", content_type=b"text/plain",
                                    method=method)
            else:
                await self._file(send, file, method=method, cache=_IMMUTABLE)
            return True
        if path == "/sw.js":
            file = self._resolve(path)
            if file is None:
                await self._respond(send, 404, b"not found\n", content_type=b"text/plain",
                                    method=method)
            else:
                await self._file(send, file, method=method, cache=_NO_CACHE,
                                 extra=[(b"service-worker-allowed", b"/")])
            return True
        if path == "/cockpit":
            await self._file(send, self.root / "index.html", method=method, cache=_NO_CACHE)
            return True
        file = self._resolve(path, directory_index=True) or self.root / "index.html"
        await self._file(send, file, method=method, cache=_NO_CACHE)
        return True

    # ------------------------------------------------------------ responses
    def _resolve(self, path: str, *, directory_index: bool = False) -> Path | None:
        relative = path.lstrip("/")
        if "\x00" in relative or "\\" in relative:
            return None
        parts = [part for part in relative.split("/") if part]
        if any(part in {".", ".."} or part.startswith(".") for part in parts):
            return None
        candidate = self.root.joinpath(*parts) if parts else self.root
        try:
            resolved = candidate.resolve()
        except OSError:
            return None
        if resolved != self.root and self.root not in resolved.parents:
            return None
        if resolved.is_dir():
            if not directory_index:
                return None
            resolved = resolved / "index.html"
        return resolved if resolved.is_file() else None

    def _headers(self, *, content_type: bytes, length: int, cache: bytes | None,
                 extra: list[tuple[bytes, bytes]] | None = None,
                 replace_csp: bool = False) -> list[tuple[bytes, bytes]]:
        headers = [(b"content-type", content_type), (b"content-length", str(length).encode())]
        if cache is not None:
            headers.append((b"cache-control", cache))
        security = _security_headers(self.workbench_origin)
        if replace_csp:
            security = [row for row in security if row[0] != b"content-security-policy"]
        return headers + list(extra or []) + security

    async def _respond(self, send: Any, status: int, body: bytes, *, content_type: bytes,
                       method: str, cache: bytes | None = _NO_CACHE) -> None:
        await send({"type": "http.response.start", "status": status,
                    "headers": self._headers(content_type=content_type, length=len(body),
                                             cache=cache)})
        await send({"type": "http.response.body", "body": b"" if method == "HEAD" else body})

    async def _redirect(self, send: Any, status: int, location: str) -> None:
        headers = self._headers(content_type=b"text/plain", length=0, cache=_NO_CACHE)
        headers.append((b"location", location.encode("latin-1", "strict")))
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": b""})

    async def _file(self, send: Any, file: Path, *, method: str, cache: bytes,
                    extra: list[tuple[bytes, bytes]] | None = None,
                    replace_csp: bool = False) -> None:
        kind, _ = mimetypes.guess_type(file.name)
        content_type = (kind or "application/octet-stream")
        if content_type.startswith("text/") or content_type in {
                "application/json", "application/manifest+json", "image/svg+xml"}:
            content_type += "; charset=utf-8"
        size = file.stat().st_size
        await send({"type": "http.response.start", "status": 200,
                    "headers": self._headers(content_type=content_type.encode(), length=size,
                                             cache=cache, extra=extra,
                                             replace_csp=replace_csp)})
        if method == "HEAD":
            await send({"type": "http.response.body", "body": b""})
            return
        with open(file, "rb") as stream:
            while True:
                chunk = stream.read(_CHUNK)
                more = len(chunk) == _CHUNK
                await send({"type": "http.response.body", "body": chunk, "more_body": more})
                if not more:
                    break


def _query(scope: dict) -> str:
    query = scope.get("query_string") or b""
    return ("?" + query.decode("latin-1")) if query else ""


_MACHINE_ROUTES: tuple | None = None


def _machine_routes():
    global _MACHINE_ROUTES
    if _MACHINE_ROUTES is None:
        _MACHINE_ROUTES = tuple(public_surface())
    return _MACHINE_ROUTES


__all__ = ["WebEdge"]
