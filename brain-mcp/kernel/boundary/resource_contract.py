"""Shared MCP Resource boundary contract.

Resource domains should not import each other just to share the not-found shape
or the principal→visibility rule. Those are boundary concerns, so they live in
kernel and are reused by each domain's thin MCP binding.
"""
from __future__ import annotations


class ResourceNotFound(LookupError):
    """MCP `resources/read` not-found/unauthorized shape."""


class ResourceSurfaceUnavailable(RuntimeError):
    """FastMCP does not provide the Resource primitive."""


def visibility(principal, role, cockpit_principals):
    """principal → {founder, partner}. Unrecognized principals fail closed."""
    return "founder" if str(principal or "").strip().lower() in cockpit_principals else "partner"
