"""Stable public contract for tenant authorization."""

from .facade import AuthorizationAPI
from .types import AccessContext, AccessDecision, AccessRequest, ResourceScope, ScopeConstraint

__all__ = [
    "AccessContext", "AccessDecision", "AccessRequest", "AuthorizationAPI",
    "ResourceScope", "ScopeConstraint",
]
