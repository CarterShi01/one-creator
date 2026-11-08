"""The single declaration of what the public machine edge may forward.

The public edge is an exposed boundary: it forwards only an exact allowlist to
the private OC App.  That allowlist used to be a hand-kept copy of App routes,
so a new Client call (Project Binding) shipped while the edge still answered
404 for it.  Now the copy is generated:

* App routes opt in with ``ApiRoute(public=True)``;
* entrances owned by non-route applications (MCP, installers, account
  enrollment, distribution) are declared below;
* ``tools/gateway/generate_public_surface.py`` renders
  ``deployment/personal/public-surface.generated.ts``;
* ``oc_app/tests/check_public_surface.py`` fails when the generated module
  drifts, when a Client call site uses a path declared neither public nor
  direct-only, or when a public entry has no App handler behind it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Literal

from .routes import HANDS_CONTROL_ROUTES, HUMAN_ROUTES


@dataclass(frozen=True, slots=True)
class PublicPath:
    path: str
    reason: str
    match: Literal["exact", "prefix"] = "exact"
    #: ``anonymous`` paths are forwarded without gateway admission. Only
    #: installers and the first-contact device authorization may be anonymous.
    auth: Literal["bearer", "anonymous"] = "bearer"

    def covers(self, path: str) -> bool:
        bare = path.split("?", 1)[0]
        return bare.startswith(self.path) if self.match == "prefix" else bare == self.path


_INSTALLER = "unauthenticated installer download before any credential exists"

#: Entrances served by applications other than the ApiRoute tables.
NON_ROUTE_PUBLIC_PATHS: tuple[PublicPath, ...] = (
    PublicPath("/mcp", "Contexture MCP endpoint for every connected Agent"),
    PublicPath("/.well-known/oauth-protected-resource",
               "RFC 9728 root protected-resource discovery", auth="anonymous"),
    PublicPath("/.well-known/oauth-protected-resource/mcp",
               "RFC 9728 MCP protected-resource discovery", auth="anonymous"),
    PublicPath("/.well-known/oauth-authorization-server",
               "RFC 8414 OAuth authorization-server discovery", auth="anonymous"),
    PublicPath("/oauth/register", "OAuth dynamic client registration", auth="anonymous"),
    PublicPath("/oauth/authorize", "OAuth browser authorization and consent", auth="anonymous"),
    PublicPath("/oauth/token", "OAuth PKCE and refresh token exchange", auth="anonymous"),
    PublicPath("/oauth/revoke", "OAuth token revocation", auth="anonymous"),
    PublicPath("/oc", _INSTALLER, auth="anonymous"),
    PublicPath("/oc.ps1", _INSTALLER, auth="anonymous"),
    PublicPath("/oc-codex.ps1", _INSTALLER, auth="anonymous"),
    PublicPath("/oc-mcp.ps1", _INSTALLER, auth="anonymous"),
    PublicPath("/setup", "Agent-readable onboarding page", auth="anonymous"),
    PublicPath("/api/setup", "bounded public Agent-led installation contract", auth="anonymous"),
    PublicPath("/setup-redirect.js", "browser onboarding redirect", auth="anonymous"),
    PublicPath("/v1/bootstrap/oc", _INSTALLER, auth="anonymous"),
    PublicPath("/v1/bootstrap/oc.ps1", _INSTALLER, auth="anonymous"),
    PublicPath("/v1/bootstrap/oc-codex.ps1", _INSTALLER, auth="anonymous"),
    PublicPath("/v1/bootstrap/oc-mcp.ps1", _INSTALLER, auth="anonymous"),
    PublicPath("/v1/bootstrap/sessions", "bootstrap session for an admitted installer"),
    PublicPath("/bundle/", "Client and hand adapter bundles", match="prefix"),
    PublicPath("/v1/distribution/", "Distribution manifests for installed targets",
               match="prefix"),
    PublicPath("/v1/account/device-authorizations",
               "first-contact device authorization before any credential exists",
               auth="anonymous"),
    PublicPath("/v1/account/device-authorizations/exchange",
               "one-time device code exchange", auth="anonymous"),
    PublicPath("/v1/account/hands", "register a local Agent hand credential"),
    PublicPath("/v1/account/enrollment-metadata", "this admitted Client's machine and execution-provider coordinates"),
    PublicPath("/v1/account/credentials/",
               "`oc leave` revokes this machine's own credentials", match="prefix"),
)

#: Paths a Client calls only when it talks to the OC App directly (tailnet or
#: the core host), never through the public gateway.  Each needs a reason so a
#: reviewer can tell an intended boundary from a forgotten route.
DIRECT_ONLY_CLIENT_PATHS: dict[str, str] = {
    "/v1/account/self": "operator-supplied WorkOS account session introspection",
    "/v1/account/client-credentials": "operator-supplied WorkOS account session enrollment",
    "/v1/hosts/": "OC Client resident sessions query the private Omnigent Provider directly",
    "/v1/sessions": "OC Client resident sessions create against the private Omnigent Provider directly",
    "/v1/sessions/": "OC Client resident sessions control the private Omnigent Provider directly",
}


def public_surface() -> tuple[PublicPath, ...]:
    """Every public entry, App routes first in declaration order."""

    seen: set[str] = set()
    rows: list[PublicPath] = []
    for route in (*HANDS_CONTROL_ROUTES, *HUMAN_ROUTES):
        if route.public and route.path not in seen:
            seen.add(route.path)
            rows.append(PublicPath(route.path, f"{route.channel}.{route.operation}"))
    for row in NON_ROUTE_PUBLIC_PATHS:
        if row.path in seen:
            raise ValueError(f"public path declared twice: {row.path}")
        seen.add(row.path)
        rows.append(row)
    for row in rows:
        if not row.path.startswith("/") or ".." in row.path:
            raise ValueError(f"unsafe public path: {row.path}")
        if row.match == "prefix" and not row.path.endswith("/"):
            raise ValueError(f"a public prefix must end with '/': {row.path}")
    return tuple(rows)


def render_gateway_module() -> str:
    entries = ",\n".join(
        "  " + json.dumps({"path": row.path, "match": row.match, "auth": row.auth},
                          ensure_ascii=False)
        for row in public_surface()
    )
    return (
        "// Generated by tools/gateway/generate_public_surface.py from\n"
        "// oc_app/http_api/public_surface.py. Do not edit; regenerate instead.\n\n"
        "export interface PublicPath {\n"
        "  readonly path: string;\n"
        '  readonly match: "exact" | "prefix";\n'
        '  readonly auth: "bearer" | "anonymous";\n'
        "}\n\n"
        f"export const PUBLIC_SURFACE: readonly PublicPath[] = [\n{entries},\n];\n"
    )


__all__ = [
    "DIRECT_ONLY_CLIENT_PATHS", "NON_ROUTE_PUBLIC_PATHS", "PublicPath",
    "public_surface", "render_gateway_module",
]
