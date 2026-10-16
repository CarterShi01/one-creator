"""Stable structural views exposed by Authorization's public boundary."""

from __future__ import annotations

from typing import Any, Protocol


class AccessContext(Protocol):
    principal_id: str
    tenant_id: str
    tenant_role: str | None
    capabilities: frozenset[str]
    scope_grants: tuple[Any, ...]
    membership_revision: int
    permission_revision: int


class AccessDecision(Protocol):
    allowed: bool
    reason: str


class AccessRequest(Protocol):
    action: str
    resource_type: str


class ResourceScope(Protocol):
    kind: str
    scope_ref: str
    tenant_id: str | None


class ScopeConstraint(Protocol):
    tenant_id: str
    principal_id: str
    allowed_scope_refs: frozenset[str]

__all__ = [
    "AccessContext",
    "AccessDecision",
    "AccessRequest",
    "ResourceScope",
    "ScopeConstraint",
]
