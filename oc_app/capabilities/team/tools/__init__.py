"""External capability a profile can reach, one hand-written Tool per operation.

Everything here goes out through one gateway held open by Channels, so the
credential for a third-party service is custodied in one place instead of being
distributed to every hand.

**Only the operations a profile actually uses are written.** Upstream servers
expose thirty-odd tools apiece; writing three is what narrows the surface to
three, and no separate allow-list is needed to say so. The wrapper is written by
hand rather than generated from an upstream catalog because the description and
the parameter names are what the model reads to choose — and those should be
ours, in our words, not whatever the upstream author wrote for a different
audience.

One kind of external capability deliberately does **not** appear here:

* what has to run on the same machine as the working tree — `serena` and
  `codebase-memory` bite the checkout, so they stay registered on the hand and
  the host owns the grant;

The remote Windows MCPs are no longer exceptions: their native contracts live
under the dedicated `windows-vps-operation` Team Role.
"""


#: Compatibility view for callers that still inspect the old route catalog.
#: Deployment truth lives in gateway/targets.yaml; Team code does not consume
#: endpoint literals.
ROUTES = {
    "context7": "https://mcp.context7.com/mcp",
    "github-mcp": "http://github-mcp:8082/mcp",
    "playwright": "http://playwright-mcp:8931/mcp",
}


def allow_lists() -> dict[str, dict[str, list[str]]]:
    """profile -> connector -> the upstream operation names it may call.

    Derived from the Tools each profile holds, so the gateway's rule and the
    tree's shape are one fact stated twice rather than two facts kept in step.
    """
    from ..profiles import ROSTER

    out: dict[str, dict[str, list[str]]] = {}
    for factory in ROSTER:
        profile = factory()
        per_connector: dict[str, list[str]] = {}
        for tool in profile.tools:
            route = getattr(tool, "route", None) or _route_of(tool)
            wire = getattr(type(tool), "_wire", None) or _wire_of(tool)
            if route and wire:
                per_connector.setdefault(route, []).append(wire)
        if per_connector:
            out[profile.name] = {k: sorted(v) for k, v in per_connector.items()}
    return out


def _route_of(tool) -> str | None:
    module = type(tool).__module__.rsplit(".", 1)[-1]
    return {"docs": "context7", "github": "github-mcp", "browser": "playwright"}.get(module)


def _wire_of(tool) -> str | None:
    # The two docs tools call their upstream name directly.
    return {"resolve-library-id": "resolve-library-id",
            "look-up-library-docs": "query-docs"}.get(tool.name)


__all__ = ["ROUTES", "allow_lists"]
