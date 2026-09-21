"""Composition-only catalog of every Team external-MCP binding."""

from __future__ import annotations

from functools import cache

from .binding import McpBinding, validate_bindings
from .curated import CURATED_BINDINGS


@cache
def declared_bindings() -> tuple[McpBinding, ...]:
    """Collect shared and Role-owned bindings once from the native Team roster."""

    # Import lazily so Profile subclasses can import McpBinding without a
    # package-initialization cycle.
    from ..profiles import ROSTER

    rows = list(CURATED_BINDINGS)
    for factory in ROSTER:
        rows.extend(getattr(factory, "mcp_bindings", ()))
    return validate_bindings(rows)


__all__ = ["declared_bindings"]
