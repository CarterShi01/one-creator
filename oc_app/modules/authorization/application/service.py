"""Application service that resolves identity facts into access decisions."""

from __future__ import annotations

from dataclasses import replace
import hashlib
from oc_app.platform.change_emission import emit_change
from oc_app.platform.resource_changes import ChangePublisher

from .ports import AuthorizationRepository, PrincipalDirectory
from ..domain.capabilities import FULL_COLLABORATOR
from ..domain.errors import AuthorizationConflict, AuthorizationNotFound, AuthorizationUnavailable
from ..domain.model import (
    AccessContext,
    AccessDecision,
    AccessRequest,
    CapabilityAssignment,
    ResourceScope,
    ScopeConstraint,
    ScopeGrant,
    ScopeMembership,
    Tenant,
)
from ..domain.policies import authorize


def membership_id(tenant_id: str, scope_ref: str, principal_id: str) -> str:
    digest = hashlib.sha256(f"{tenant_id}\0{scope_ref}\0{principal_id}".encode()).hexdigest()
    return "mbr_" + digest[:24]


class AuthorizationService:
    def __init__(self, *, repository: AuthorizationRepository, principals: PrincipalDirectory,
                 changes: ChangePublisher | None = None):
        self.repository = repository
        self.principals = principals
        self.changes = changes

    def _changed_principal(self, principal_id: str) -> None:
        emit_change(self.changes, "account", f"principal://{principal_id}")

    def create_tenant(self, tenant_id: str, owner_id: str, *, now: str) -> dict:
        if self.principals.principal_status(owner_id) != "active":
            raise AuthorizationNotFound("active_principal_required")
        tenant = Tenant(tenant_id, created_at=now, updated_at=now)
        scope = ResourceScope.tenant(tenant.tenant_id, now=now)
        owner_scope = ResourceScope.principal(tenant.tenant_id, owner_id, now=now)
        member = ScopeMembership(
            membership_id(tenant.tenant_id, scope.scope_ref, owner_id),
            tenant.tenant_id,
            scope.kind,
            scope.scope_ref,
            owner_id,
            "owner",
            created_at=now,
            updated_at=now,
        )
        assignment = CapabilityAssignment(
            tenant.tenant_id,
            owner_id,
            FULL_COLLABORATOR,
            created_at=now,
            updated_at=now,
        )
        return self.repository.provision_tenant(
            tenant, scope, owner_scope, member, assignment,
        )

    def bootstrap_owner_tenant(
        self, tenant_id: str, owner_id: str, *, now: str,
    ) -> dict:
        """Activate an empty fresh-install authority and create its first Tenant.

        Legacy/non-empty installations must use the verified importer; this
        path is deliberately usable only while Authorization is empty.
        """

        if self.repository.authority_state() is None:
            digest = hashlib.sha256(
                f"tenant-access-v2:fresh:{tenant_id}:{owner_id}".encode()
            ).hexdigest()
            self.repository.activate_empty(
                source_digest=digest, activated_at=now,
            )
        tenant = self.repository.get_tenant(tenant_id)
        if tenant is None:
            return self.create_tenant(tenant_id, owner_id, now=now)
        return self.provision_account_principal(
            tenant_id, owner_id, account_role="owner",
            account_status="active", now=now,
        )

    def onboard_principal(
        self,
        tenant_id: str,
        principal_id: str,
        *,
        tenant_role: str = "member",
        profile_id: str = FULL_COLLABORATOR,
        now: str,
    ) -> dict:
        if self.principals.principal_status(principal_id) != "active":
            raise AuthorizationNotFound("active_principal_required")
        tenant = self.repository.get_tenant(tenant_id)
        if tenant is None or tenant.status != "active":
            raise AuthorizationNotFound("active_tenant_required")
        principal_scope = ResourceScope.principal(tenant_id, principal_id, now=now)
        tenant_scope = ResourceScope.tenant(tenant_id)
        if self.repository.get_scope(tenant_id, tenant_scope.scope_ref) is None:
            raise AuthorizationNotFound("tenant_scope_required")
        tenant_membership = ScopeMembership(
            membership_id(tenant_id, tenant_scope.scope_ref, principal_id),
            tenant_id,
            "tenant",
            tenant_scope.scope_ref,
            principal_id,
            tenant_role,
            created_at=now,
            updated_at=now,
        )
        assignment = CapabilityAssignment(
            tenant_id,
            principal_id,
            profile_id,
            created_at=now,
            updated_at=now,
        )
        return self.repository.provision_principal(
            principal_scope, tenant_membership, assignment,
        )

    def provision_account_principal(
        self,
        tenant_id: str,
        principal_id: str,
        *,
        account_role: str,
        account_status: str,
        profile_id: str = FULL_COLLABORATOR,
        overrides: dict[str, bool] | None = None,
        now: str,
    ) -> dict:
        """Idempotently project one public Account into Authorization.

        This is a composition/import seam, so invited and suspended identities
        may be represented without granting active access.
        """
        tenant = self.repository.get_tenant(tenant_id)
        if tenant is None:
            raise AuthorizationNotFound("tenant_not_found")
        desired_role = "owner" if account_role == "owner" else "member"
        try:
            desired_status = {
                "active": "active", "invited": "pending", "suspended": "suspended",
            }[account_status]
        except KeyError:
            raise ValueError("unsupported_account_status") from None
        scope = ResourceScope.principal(tenant_id, principal_id, now=now)
        tenant_scope_ref = f"tenant://{tenant_id}"
        existing_membership = self.repository.membership(
            tenant_id, tenant_scope_ref, principal_id,
        )
        existing_assignment = self.repository.assignment(tenant_id, principal_id)
        existing_scope = self.repository.get_scope(tenant_id, scope.scope_ref)
        if existing_scope is None and existing_membership is None and existing_assignment is None:
            membership = ScopeMembership(
                membership_id(tenant_id, tenant_scope_ref, principal_id),
                tenant_id, "tenant", tenant_scope_ref, principal_id, desired_role,
                desired_status, 1, now, now,
            )
            assignment = CapabilityAssignment(
                tenant_id, principal_id, profile_id,
                tuple((overrides or {}).items()), 1, now, now,
            )
            return self.repository.provision_principal(scope, membership, assignment)
        if existing_scope is None or existing_membership is None or existing_assignment is None:
            raise AuthorizationConflict("partial_principal_provisioning")
        membership = existing_membership
        if membership.role != desired_role or membership.status != desired_status:
            self._protect_last_owner(
                membership, role=desired_role, status=desired_status,
            )
            membership = self.repository.save_membership(
                replace(
                    membership,
                    role=desired_role,
                    status=desired_status,
                    revision=membership.revision + 1,
                    updated_at=now,
                ),
                expected_revision=membership.revision,
            )
        return {
            "principal_scope": existing_scope,
            "tenant_membership": membership,
            "assignment": existing_assignment,
        }

    def access_context(self, principal_id: str, tenant_id: str) -> AccessContext:
        if self.repository.authority_state() != "active":
            raise AuthorizationUnavailable("authorization_authority_inactive")
        if self.principals.principal_status(principal_id) != "active":
            raise AuthorizationNotFound("active_principal_required")
        tenant = self.repository.get_tenant(tenant_id)
        if tenant is None:
            raise AuthorizationNotFound("tenant_not_found")
        memberships = self.repository.memberships_for_principal(tenant_id, principal_id)
        tenant_membership = next((
            item for item in memberships
            if item.scope_kind == "tenant" and item.status == "active"
        ), None)
        assignment = self.repository.assignment(tenant_id, principal_id)
        if tenant_membership is None or assignment is None:
            raise AuthorizationNotFound("tenant_membership_required")
        grants = tuple(
            ScopeGrant(item.scope_kind, item.scope_ref, item.role)
            for item in memberships
            if item.status == "active" and item.scope_kind != "tenant"
        )
        revision = self.repository.access_revision(tenant_id)
        return AccessContext(
            principal_id=principal_id,
            tenant_id=tenant_id,
            tenant_status=tenant.status,
            tenant_role=tenant_membership.role,
            capabilities=assignment.effective(tenant_role=tenant_membership.role),
            scope_grants=grants,
            membership_revision=revision,
            permission_revision=assignment.revision,
        )

    def decide(self, principal_id: str, tenant_id: str, request: AccessRequest) -> AccessDecision:
        try:
            context = self.access_context(principal_id, tenant_id)
        except AuthorizationNotFound as error:
            return AccessDecision(
                False,
                str(error),
                request.scope.tenant_id,
                request.scope.scope_ref,
                request.action,
                1,
                1,
            )
        return authorize(context, request)

    def scope_constraint(self, principal_id: str, tenant_id: str) -> ScopeConstraint:
        context = self.access_context(principal_id, tenant_id)
        scope_refs = {
            f"tenant://{tenant_id}",
            f"principal://{principal_id}",
            *(grant.scope_ref for grant in context.scope_grants),
        }
        return ScopeConstraint(
            tenant_id,
            principal_id,
            frozenset(scope_refs),
            context.membership_revision,
        )

    def assign_scope_role(
        self,
        *,
        tenant_id: str,
        scope_ref: str,
        principal_id: str,
        role: str,
        now: str,
        expected_revision: int | None = None,
    ) -> ScopeMembership:
        if self.principals.principal_status(principal_id) != "active":
            raise AuthorizationNotFound("active_principal_required")
        scope = self.repository.get_scope(tenant_id, scope_ref)
        if scope is None:
            raise AuthorizationNotFound("scope_not_found")
        existing = self.repository.membership(tenant_id, scope_ref, principal_id)
        if existing is not None:
            self._protect_last_owner(existing, role=role, status="active")
        membership = ScopeMembership(
            membership_id(tenant_id, scope_ref, principal_id),
            tenant_id,
            scope.kind,
            scope_ref,
            principal_id,
            role,
            revision=1 if existing is None else existing.revision + 1,
            created_at=now if existing is None else existing.created_at,
            updated_at=now,
        )
        saved = self.repository.save_membership(membership, expected_revision=expected_revision)
        self._changed_principal(principal_id)
        return saved

    def set_membership_status(
        self,
        *,
        tenant_id: str,
        scope_ref: str,
        principal_id: str,
        status: str,
        expected_revision: int,
        now: str,
    ) -> ScopeMembership:
        current = self.repository.membership(tenant_id, scope_ref, principal_id)
        if current is None:
            raise AuthorizationNotFound("membership_not_found")
        self._protect_last_owner(current, role=current.role, status=status)
        updated = replace(
            current,
            status=status,
            revision=current.revision + 1,
            updated_at=now,
        )
        saved = self.repository.save_membership(updated, expected_revision=expected_revision)
        self._changed_principal(principal_id)
        return saved

    def _protect_last_owner(
        self, current: ScopeMembership, *, role: str, status: str,
    ) -> None:
        if (current.scope_kind not in {"tenant", "project"}
                or current.role != "owner" or current.status != "active"
                or (role == "owner" and status == "active")):
            return
        owners = [
            row for row in self.repository.memberships_for_scope(
                current.tenant_id, current.scope_ref,
            )
            if row.role == "owner" and row.status == "active"
        ]
        if len(owners) <= 1:
            raise AuthorizationConflict("last_scope_owner_required")

    def set_capabilities(
        self,
        *,
        tenant_id: str,
        principal_id: str,
        profile_id: str,
        overrides: dict[str, bool] | None,
        expected_revision: int,
        now: str,
    ) -> CapabilityAssignment:
        current = self.repository.assignment(tenant_id, principal_id)
        if current is None:
            raise AuthorizationNotFound("capability_assignment_not_found")
        updated = CapabilityAssignment(
            tenant_id,
            principal_id,
            profile_id,
            tuple((overrides or {}).items()),
            current.revision + 1,
            current.created_at,
            now,
        )
        saved = self.repository.save_assignment(updated, expected_revision=expected_revision)
        self._changed_principal(principal_id)
        return saved

    def register_scope(self, scope: ResourceScope) -> ResourceScope:
        return self.repository.save_scope(scope)

    def create_project_scope(self, tenant_id: str, project_id: str,
                             owner_id: str, *, now: str) -> dict:
        context = self.access_context(owner_id, tenant_id)
        if context.tenant_role is None:
            raise AuthorizationNotFound("tenant_membership_required")
        scope = ResourceScope.project(tenant_id, project_id, now=now)
        owner = ScopeMembership(
            membership_id(tenant_id, scope.scope_ref, owner_id),
            tenant_id, "project", scope.scope_ref, owner_id, "owner",
            "active", 1, now, now,
        )
        result = self.repository.provision_project(scope, owner)
        self._changed_principal(owner_id)
        return result

    def visible_project_ids(self, principal_id: str, tenant_id: str) -> tuple[str, ...]:
        self.access_context(principal_id, tenant_id)
        return tuple(sorted(
            membership.scope_ref.removeprefix("project://")
            for membership in self.repository.memberships_for_principal(tenant_id, principal_id)
            if membership.scope_kind == "project" and membership.status == "active"
        ))

    def project_members(self, tenant_id: str, project_id: str) -> tuple[ScopeMembership, ...]:
        scope = self.repository.get_scope(tenant_id, f"project://{project_id}")
        if scope is None or scope.kind != "project":
            raise AuthorizationNotFound("project_scope_not_found")
        return tuple(
            membership for membership in self.repository.memberships_for_scope(
                tenant_id, scope.scope_ref,
            ) if membership.status == "active"
        )

    def tenant_members(self, tenant_id: str) -> tuple[ScopeMembership, ...]:
        scope = self.repository.get_scope(tenant_id, f"tenant://{tenant_id}")
        if scope is None or scope.kind != "tenant":
            raise AuthorizationNotFound("tenant_scope_not_found")
        return tuple(
            membership for membership in self.repository.memberships_for_scope(
                tenant_id, scope.scope_ref,
            ) if membership.status != "removed"
        )

    def principal_projection(self, tenant_id: str, principal_id: str) -> dict:
        membership = self.repository.membership(
            tenant_id, f"tenant://{tenant_id}", principal_id,
        )
        assignment = self.repository.assignment(tenant_id, principal_id)
        if membership is None or assignment is None:
            raise AuthorizationNotFound("principal_authorization_not_found")
        memberships = self.repository.memberships_for_principal(tenant_id, principal_id)
        return {
            "tenant_id": tenant_id,
            "principal_id": principal_id,
            "tenant_role": membership.role,
            "membership_status": membership.status,
            "membership_revision": membership.revision,
            "permission_profile": assignment.profile_id,
            "permission_overrides": dict(assignment.overrides),
            "permission_revision": assignment.revision,
            "effective_permissions": sorted(
                assignment.effective(tenant_role=membership.role)
            ),
            "project_memberships": [{
                "project_id": row.scope_ref.removeprefix("project://"),
                "role": row.role,
                "status": row.status,
                "revision": row.revision,
            } for row in memberships if row.scope_kind == "project"],
        }

    def list_effective_memberships(self, principal_id: str, tenant_id: str) -> tuple[ScopeMembership, ...]:
        self.access_context(principal_id, tenant_id)
        return tuple(
            membership for membership in self.repository.memberships_for_principal(
                tenant_id, principal_id,
            ) if membership.status == "active"
        )


__all__ = ["AuthorizationService", "membership_id"]
