"""Pure default-deny access policy."""

from __future__ import annotations

from .model import AccessContext, AccessDecision, AccessRequest
from .roles import role_allows


def authorize(context: AccessContext, request: AccessRequest) -> AccessDecision:
    """Return an explainable decision without performing I/O.

    Tenant admission, scope admission, role action, and product capability are
    separate gates. Every missing or inconsistent fact denies access.
    """
    scope = request.scope

    def decision(allowed: bool, reason: str) -> AccessDecision:
        return AccessDecision(
            allowed=allowed,
            reason=reason,
            tenant_id=scope.tenant_id,
            scope_ref=scope.scope_ref,
            action=request.action,
            membership_revision=context.membership_revision,
            permission_revision=context.permission_revision,
        )

    if scope.kind != "system":
        if context.tenant_status != "active":
            return decision(False, "tenant_inactive")
        if scope.tenant_id != context.tenant_id:
            return decision(False, "tenant_mismatch")
        if context.tenant_role is None:
            return decision(False, "tenant_membership_required")
    if scope.status != "active":
        return decision(False, "scope_inactive")
    role = context.role_for(scope)
    if role is None:
        return decision(False, "scope_membership_required")
    if not role_allows(scope.kind, role, request.action):
        return decision(False, "action_not_allowed")
    if request.required_capability not in (None, "") and request.required_capability not in context.capabilities:
        return decision(False, "capability_required")
    return decision(True, "allowed")


__all__ = ["authorize"]
