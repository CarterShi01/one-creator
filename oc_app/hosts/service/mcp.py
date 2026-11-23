"""Build the MCP wire surface from an already compiled Contexture app."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from contexture import Principal
from contexture.core.graph.errors import GraphError
from contexture.core.model import SurfaceSelection
from contexture.core.model.root_selection import SurfaceSelectionError
from contexture.server import ContextureOptions, HeaderSurfaceSelector

from oc_app.bootstrap.graph_selection import alias_selectors


@dataclass(frozen=True, slots=True)
class McpSurface:
    server: Any
    application: Any
    transport: dict[str, Any]


def _principal_surface_ceiling(principal: Principal | None) -> SurfaceSelection:
    """Bind an optional token claim to the maximum Contexture surface.

    Most existing Hands omit the claim and retain the compatibility-wide
    surface. Dedicated agents can be issued a ``contexture_select`` claim;
    their request header may then only attenuate that server-verified ceiling.
    """
    if principal is None:
        return SurfaceSelection.all()
    selectors = principal.claims.get("contexture_select")
    if selectors is None:
        return SurfaceSelection.all()
    if not isinstance(selectors, (list, tuple)) or not all(
        isinstance(selector, str) for selector in selectors
    ):
        raise SurfaceSelectionError(
            "contexture_select claim must be a non-empty list of selectors"
        )
    try:
        return SurfaceSelection.only(alias_selectors(selectors))
    except GraphError:
        raise SurfaceSelectionError("Unknown or empty Contexture selector") from None


_SELECT_HEADERS = frozenset({"contexture-select", "contexture-roots"})


@dataclass(frozen=True, slots=True)
class AliasedHeaderSurfaceSelector:
    """``HeaderSurfaceSelector`` after rewriting pre-consolidation selector names."""

    inner: HeaderSurfaceSelector

    def select(self, index, headers, principal) -> SurfaceSelection:
        if headers is not None:
            rewritten = dict(headers.items())
            for name, value in headers.items():
                if name.lower() in _SELECT_HEADERS:
                    try:
                        rewritten[name] = ",".join(alias_selectors(
                            part.strip() for part in value.split(",")))
                    except GraphError:
                        raise SurfaceSelectionError(
                            "Unknown or empty Contexture selector") from None
            headers = rewritten
        return self.inner.select(index, headers, principal)


def build_mcp_surface(
    compiled: Any,
    options: ContextureOptions,
    *,
    locale: str | None = None,
) -> McpSurface:
    # One canonical OC Index serves all authorized Agents. Each client may
    # attenuate the exact capability surfaces it can see through
    # Contexture-Select, including individually promoted deep profiles.
    server = compiled.server(
        locale=locale,
        surface_selector=AliasedHeaderSurfaceSelector(
            HeaderSurfaceSelector(ceiling=_principal_surface_ceiling)),
    )
    wire = server.build(auth=options.auth)
    transport = options.transport_kwargs()
    transport.pop("port", None)  # The outer ASGI server owns the listener.
    return McpSurface(
        server=server,
        application=wire.streamable_http_app(**transport),
        transport=transport,
    )


__all__ = ["AliasedHeaderSurfaceSelector", "McpSurface", "_principal_surface_ceiling",
           "build_mcp_surface"]
