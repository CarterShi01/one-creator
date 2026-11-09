"""Translate Contexture request identity into transport-neutral OC application facts.

The server binds ``contexture.current_principal()`` for exactly one tool call.
This module converts that protocol identity into the small set of application
facts that existing repositories need.  It deliberately has no environment
fallback: a public request without an authenticated principal is not founder.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Mapping, Protocol

from contexture import Principal, current_principal


ACCOUNT_MANAGE = "account.manage"
AUTOMATION_TEAM_READER_SUBJECT = "automation://prefect"
AUTOMATION_TEAM_READER_SERVICE = "automation-team-read"


class AccessContextView(Protocol):
    """Inward-facing shape; Authorization remains an outer implementation."""

    principal_id: str
    tenant_id: str
    tenant_role: str | None
    capabilities: frozenset[str]
    scope_grants: tuple[Any, ...]
    membership_revision: int
    permission_revision: int


def _strings(value: Any) -> tuple[str, ...]:
    if isinstance(value, str):
        return tuple(item for item in value.replace(",", " ").split() if item)
    if isinstance(value, (list, tuple, set, frozenset)):
        return tuple(str(item).strip() for item in value if str(item).strip())
    return ()


@dataclass(frozen=True, slots=True)
class Caller:
    """The request-scoped application view of a Contexture ``Principal``."""

    principal_id: str
    allowed_projects: tuple[str, ...] = ()
    founder: bool = False
    permissions: frozenset[str] = frozenset()
    permission_revision: int = 0
    tenant_id: str | None = None
    access_revision: int = 0
    scope_refs: frozenset[str] = frozenset()
    access_context: AccessContextView | None = None

    @property
    def ref(self) -> str:
        return self.principal_id if self.principal_id.startswith("principal://") else f"principal://{self.principal_id}"


def is_automation_team_reader(principal: Principal | None) -> bool:
    """Recognize the installer-owned, non-Account Team reader exactly.

    This workload is authenticated by ``AutomationTeamTokenVerifier``.  The
    strict shape prevents a normal Account, Hand, or OAuth credential from
    entering the product-internal exception used for the managed Team feed.
    """

    if principal is None:
        return False
    return (
        principal.subject == AUTOMATION_TEAM_READER_SUBJECT
        and principal.client_id is None
        and not principal.scopes
        and principal.claims.get("credential_kind") == "internal_service"
        and principal.claims.get("service") == AUTOMATION_TEAM_READER_SERVICE
        and principal.claims.get("contexture_select") == ["team"]
    )


def caller_from_access_context(context: AccessContextView) -> Caller:
    """Compatibility projection from the live Authorization decision context."""
    projects = tuple(sorted(
        grant.scope_ref.removeprefix("project://")
        for grant in context.scope_grants
        if grant.scope_kind == "project"
    ))
    scope_refs = frozenset({
        f"tenant://{context.tenant_id}",
        f"principal://{context.principal_id}",
        *(grant.scope_ref for grant in context.scope_grants),
    })
    return Caller(
        principal_id=context.principal_id,
        allowed_projects=projects,
        founder=context.tenant_role in {"owner", "admin"},
        permissions=context.capabilities,
        permission_revision=context.permission_revision,
        tenant_id=context.tenant_id,
        access_revision=context.membership_revision,
        scope_refs=scope_refs,
        access_context=context,
    )


def caller_from_principal(
    principal: Principal,
    *,
    access_resolver: Callable[[str, Principal], AccessContextView] | None = None,
) -> Caller:
    """Build a fail-closed caller view from an authenticated principal."""

    principal_id = str(principal.subject or principal.client_id or "").strip()
    if not principal_id:
        raise PermissionError("authenticated principal needs a subject or client_id")
    if is_automation_team_reader(principal):
        # Product workload, not a second human Account.  It receives no OC
        # domain permission; the sole read exception is enforced at the Team
        # tenant-resource boundary and graph routing remains Team-capped.
        return Caller(
            principal_id=principal_id,
            founder=False,
            permissions=frozenset(),
            permission_revision=1,
            tenant_id="personal",
        )
    if access_resolver is not None:
        # Tenant, roles, projects, and capabilities come only from server-side
        # live authority. Client claims remain authentication metadata.
        return caller_from_access_context(access_resolver(principal_id, principal))
    claims: Mapping[str, Any] = principal.claims
    allowed_projects = _strings(claims.get("allowed_projects") or claims.get("projects"))
    roles = set(_strings(claims.get("roles") or claims.get("role")))
    founder = (
        "founder" in principal.scopes
        or "oc:founder" in principal.scopes
        or bool(claims.get("founder"))
        or bool({"owner", "founder"} & roles)
    )
    raw_permissions = frozenset(_strings(claims.get("permissions")))
    # Account-issued principals always carry this claim.  A legacy or custom
    # principal stays fail-closed, except that the historic founder identity
    # retains its fixed account-administration boundary during migration.
    permissions = frozenset(
        permission_id for permission_id in raw_permissions if permission_id
    )
    if founder:
        permissions = permissions | {ACCOUNT_MANAGE}
    else:
        permissions = permissions - {ACCOUNT_MANAGE}
    revision = claims.get("permission_revision", 0)
    permission_revision = revision if type(revision) is int and revision >= 0 else 0
    return Caller(principal_id=principal_id, allowed_projects=allowed_projects,
                  founder=founder,
                  permissions=permissions, permission_revision=permission_revision)


def caller_from_current_principal(*, test_principal: str | None = None,
                                  test_allowed_projects: tuple[str, ...] = (),
                                  test_founder: bool = False,
                                  test_permissions: frozenset[str] | None = None,
                                  access_resolver: Callable[[str, Principal], AccessContextView] | None = None) -> Caller:
    """Return the caller for this invocation, with explicit test-only injection.

    ``test_*`` values are intentionally accepted only as constructor injection
    from isolated tests.  They are never read from deployment environment
    variables, so a missing HTTP token cannot become an implicit founder.
    """

    principal = current_principal()
    if principal is not None:
        return caller_from_principal(principal, access_resolver=access_resolver)
    value = str(test_principal or "").strip()
    if value:
        permissions = frozenset(test_permissions or ())
        if test_founder:
            permissions = permissions | {ACCOUNT_MANAGE}
        return Caller(principal_id=value, allowed_projects=tuple(test_allowed_projects),
                      founder=bool(test_founder),
                      permissions=permissions, permission_revision=1)
    raise PermissionError("authenticated principal is required")


__all__ = [
    "Caller", "caller_from_access_context", "caller_from_current_principal",
    "caller_from_principal", "is_automation_team_reader",
]
