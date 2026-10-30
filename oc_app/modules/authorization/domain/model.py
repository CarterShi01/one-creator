"""Immutable tenant, resource-scope, assignment, and decision models."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .capabilities import effective_capabilities, normalize_overrides, normalize_profile
from .errors import AuthorizationError
from .roles import ACTIONS, role_is_valid

_ID = re.compile(r"^[a-z][a-z0-9-]{0,62}$")
_TENANT_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
# Principal identifiers are supplied by the Account authority and by trusted
# machine/service identity providers.  They are opaque identifiers, not tenant
# or project slugs; grandfathered Account subjects may therefore contain the
# conventional ``@``, dot, and underscore separators.  URI delimiters and all
# control/path characters remain impossible.
_PRINCIPAL_ID = re.compile(r"^[a-z][a-z0-9@._-]{0,127}$")
_PROJECT_ID = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")
_MEMBERSHIP_ID = re.compile(r"^mbr_[a-f0-9]{24}$")
SCOPE_KINDS = frozenset({"tenant", "principal", "project", "system"})
TENANT_STATUSES = frozenset({"active", "suspended"})
SCOPE_STATUSES = frozenset({"active", "archived"})
MEMBERSHIP_STATUSES = frozenset({"pending", "active", "suspended", "removed"})


def _identifier(value: object, name: str) -> str:
    normalized = str(value or "").strip().lower()
    if not _ID.fullmatch(normalized):
        raise AuthorizationError(f"invalid_{name}")
    return normalized


def _tenant_identifier(value: object) -> str:
    """Accept opaque Instance IDs as well as human-readable tenant slugs."""
    normalized = str(value or "").strip().lower()
    if not _TENANT_ID.fullmatch(normalized):
        raise AuthorizationError("invalid_tenant_id")
    return normalized


def _principal_identifier(value: object) -> str:
    normalized = str(value or "").strip().lower()
    if not _PRINCIPAL_ID.fullmatch(normalized):
        raise AuthorizationError("invalid_principal_id")
    return normalized


def _project_identifier(value: object) -> str:
    normalized = str(value or "").strip().lower()
    if not _PROJECT_ID.fullmatch(normalized):
        raise AuthorizationError("invalid_project_id")
    return normalized


def _positive_revision(value: object) -> int:
    if type(value) is not int or value < 1:
        raise AuthorizationError("revision_must_be_positive")
    return value


@dataclass(frozen=True, slots=True)
class Tenant:
    tenant_id: str
    status: str = "active"
    revision: int = 1
    created_at: str = ""
    updated_at: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "tenant_id", _tenant_identifier(self.tenant_id))
        if self.status not in TENANT_STATUSES:
            raise AuthorizationError("invalid_tenant_status")
        _positive_revision(self.revision)


@dataclass(frozen=True, slots=True)
class ResourceScope:
    kind: str
    scope_ref: str
    tenant_id: str | None
    status: str = "active"
    revision: int = 1
    created_at: str = ""
    updated_at: str = ""

    def __post_init__(self) -> None:
        if self.kind not in SCOPE_KINDS:
            raise AuthorizationError("invalid_scope_kind")
        expected = f"{self.kind}://"
        if not self.scope_ref.startswith(expected) or len(self.scope_ref) <= len(expected):
            raise AuthorizationError("invalid_scope_ref")
        suffix = self.scope_ref[len(expected):]
        if self.kind == "system":
            if self.tenant_id is not None:
                raise AuthorizationError("system_scope_cannot_have_tenant")
            _identifier(suffix, "system_scope_ref")
        else:
            object.__setattr__(self, "tenant_id", _tenant_identifier(self.tenant_id))
            if self.kind == "principal":
                _principal_identifier(suffix)
            elif self.kind == "project":
                _project_identifier(suffix)
            elif self.kind == "tenant":
                _tenant_identifier(suffix)
            else:
                _identifier(suffix, "scope_ref")
            if self.kind == "tenant" and suffix != self.tenant_id:
                raise AuthorizationError("tenant_scope_ref_mismatch")
        if self.status not in SCOPE_STATUSES:
            raise AuthorizationError("invalid_scope_status")
        _positive_revision(self.revision)

    @classmethod
    def tenant(cls, tenant_id: str, *, now: str = "") -> ResourceScope:
        tenant_id = _tenant_identifier(tenant_id)
        return cls("tenant", f"tenant://{tenant_id}", tenant_id, created_at=now, updated_at=now)

    @classmethod
    def principal(cls, tenant_id: str, principal_id: str, *, now: str = "") -> ResourceScope:
        principal_id = _principal_identifier(principal_id)
        return cls("principal", f"principal://{principal_id}", tenant_id, created_at=now, updated_at=now)

    @classmethod
    def project(cls, tenant_id: str, project_id: str, *, now: str = "") -> ResourceScope:
        project_id = _project_identifier(project_id)
        return cls("project", f"project://{project_id}", tenant_id, created_at=now, updated_at=now)


@dataclass(frozen=True, slots=True)
class ScopeMembership:
    membership_id: str
    tenant_id: str
    scope_kind: str
    scope_ref: str
    principal_id: str
    role: str
    status: str = "active"
    revision: int = 1
    created_at: str = ""
    updated_at: str = ""

    def __post_init__(self) -> None:
        if not _MEMBERSHIP_ID.fullmatch(self.membership_id):
            raise AuthorizationError("invalid_membership_id")
        object.__setattr__(self, "tenant_id", _tenant_identifier(self.tenant_id))
        object.__setattr__(self, "principal_id", _principal_identifier(self.principal_id))
        ResourceScope(self.scope_kind, self.scope_ref, self.tenant_id)
        if not role_is_valid(self.scope_kind, self.role):
            raise AuthorizationError("invalid_scope_role")
        if self.status not in MEMBERSHIP_STATUSES:
            raise AuthorizationError("invalid_membership_status")
        _positive_revision(self.revision)


@dataclass(frozen=True, slots=True)
class CapabilityAssignment:
    tenant_id: str
    principal_id: str
    profile_id: str = "full-collaborator"
    overrides: tuple[tuple[str, bool], ...] = ()
    revision: int = 1
    created_at: str = ""
    updated_at: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "tenant_id", _tenant_identifier(self.tenant_id))
        object.__setattr__(self, "principal_id", _principal_identifier(self.principal_id))
        object.__setattr__(self, "profile_id", normalize_profile(self.profile_id))
        object.__setattr__(self, "overrides", normalize_overrides(dict(self.overrides)))
        _positive_revision(self.revision)

    def effective(self, *, tenant_role: str | None = None) -> frozenset[str]:
        return effective_capabilities(self.profile_id, self.overrides, tenant_role=tenant_role)


@dataclass(frozen=True, slots=True)
class ScopeGrant:
    scope_kind: str
    scope_ref: str
    role: str

    def __post_init__(self) -> None:
        if self.scope_kind not in SCOPE_KINDS or not self.scope_ref.startswith(f"{self.scope_kind}://"):
            raise AuthorizationError("invalid_scope_grant")
        if not role_is_valid(self.scope_kind, self.role):
            raise AuthorizationError("invalid_scope_role")


@dataclass(frozen=True, slots=True)
class AccessContext:
    principal_id: str
    tenant_id: str
    tenant_status: str
    tenant_role: str | None
    capabilities: frozenset[str]
    scope_grants: tuple[ScopeGrant, ...] = ()
    system_role: str | None = None
    membership_revision: int = 1
    permission_revision: int = 1
    account_epoch: int = 1
    credential_id: str | None = None
    credential_kind: str = "account-session"
    request_id: str | None = None
    actor_type: str = "human"
    on_behalf_of: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "principal_id", _principal_identifier(self.principal_id))
        object.__setattr__(self, "tenant_id", _tenant_identifier(self.tenant_id))
        if self.tenant_status not in TENANT_STATUSES:
            raise AuthorizationError("invalid_tenant_status")
        if self.tenant_role is not None and not role_is_valid("tenant", self.tenant_role):
            raise AuthorizationError("invalid_tenant_role")
        if self.system_role is not None and not role_is_valid("system", self.system_role):
            raise AuthorizationError("invalid_system_role")
        _positive_revision(self.membership_revision)
        _positive_revision(self.permission_revision)
        _positive_revision(self.account_epoch)
        if self.actor_type not in {"human", "device", "agent", "service"}:
            raise AuthorizationError("invalid_actor_type")

    def role_for(self, scope: ResourceScope) -> str | None:
        if scope.kind == "tenant":
            return self.tenant_role
        if scope.kind == "principal" and scope.scope_ref == f"principal://{self.principal_id}":
            return "owner"
        if scope.kind == "system":
            return self.system_role
        return next((
            grant.role for grant in self.scope_grants
            if grant.scope_kind == scope.kind and grant.scope_ref == scope.scope_ref
        ), None)


@dataclass(frozen=True, slots=True)
class AccessRequest:
    scope: ResourceScope
    action: str
    resource_type: str
    resource_id: str | None = None
    required_capability: str | None = None

    def __post_init__(self) -> None:
        if self.action not in ACTIONS:
            raise AuthorizationError("invalid_action")
        if not self.resource_type or not re.fullmatch(r"[a-z][a-z0-9_.-]{0,127}", self.resource_type):
            raise AuthorizationError("invalid_resource_type")
        if self.required_capability is not None and not self.required_capability:
            raise AuthorizationError("invalid_required_capability")


@dataclass(frozen=True, slots=True)
class AccessDecision:
    allowed: bool
    reason: str
    tenant_id: str | None
    scope_ref: str
    action: str
    membership_revision: int
    permission_revision: int


@dataclass(frozen=True, slots=True)
class ScopeConstraint:
    """A mandatory repository-query constraint, never a post-filter hint."""

    tenant_id: str
    principal_id: str
    allowed_scope_refs: frozenset[str]
    revision: int

    def __post_init__(self) -> None:
        object.__setattr__(self, "tenant_id", _tenant_identifier(self.tenant_id))
        object.__setattr__(self, "principal_id", _principal_identifier(self.principal_id))
        if not self.allowed_scope_refs:
            raise AuthorizationError("scope_constraint_cannot_be_empty")
        _positive_revision(self.revision)

    def allows(self, tenant_id: str, scope_ref: str) -> bool:
        return tenant_id == self.tenant_id and scope_ref in self.allowed_scope_refs


__all__ = [
    "MEMBERSHIP_STATUSES",
    "SCOPE_KINDS",
    "AccessContext",
    "AccessDecision",
    "AccessRequest",
    "CapabilityAssignment",
    "ResourceScope",
    "ScopeConstraint",
    "ScopeGrant",
    "ScopeMembership",
    "Tenant",
]
