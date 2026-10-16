"""Cross-owner Account/AuthZ journeys assembled by the composition root."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import fields, is_dataclass

from oc_app.modules.account.api import AccountAPI
from oc_app.modules.authorization.api import AuthorizationAPI
from oc_app.modules.authorization.domain.capabilities import ACCOUNT_MANAGE, catalog_projection
from oc_app.modules.authorization.domain.errors import AuthorizationNotFound
from oc_app.modules.authorization.domain.model import AccessRequest, ResourceScope
from oc_app.platform.invocation.permissions import require_permission
from oc_app.platform.invocation.principal import Caller


def _transport(value: object) -> object:
    """Project immutable authority values into stable JSON transport data."""

    if is_dataclass(value) and not isinstance(value, type):
        return {
            field.name: _transport(getattr(value, field.name))
            for field in fields(value)
        }
    if isinstance(value, dict):
        return {str(key): _transport(item) for key, item in value.items()}
    if isinstance(value, (tuple, list, set, frozenset)):
        return [_transport(item) for item in value]
    return value


class TenantAccessAdministration:
    """Idempotent, fail-closed orchestration for the System permission UI.

    Account remains the identity lifecycle authority. Authorization is updated
    from Account's public result; partial completion never grants more access
    and is safe to retry.
    """

    def __init__(self, *, tenant_id: str, accounts: AccountAPI,
                 authorization: AuthorizationAPI, caller: Callable[[], Caller],
                 clock: Callable[[], str]):
        self.tenant_id = tenant_id
        self.accounts = accounts
        self.authorization = authorization
        self.caller = caller
        self.clock = clock

    def _manager(self) -> Caller:
        actor = self.caller()
        require_permission(actor.permissions, ACCOUNT_MANAGE)
        return actor

    def permission_catalog(self) -> dict:
        return {"ok": True, "catalog": catalog_projection()}

    def list_members(self) -> dict:
        self._manager()
        accounts = self.accounts.list_accounts()
        users = []
        for account in accounts.get("users", []):
            try:
                authorization = self.authorization.principal_projection(
                    self.tenant_id, str(account["id"]),
                )
            except AuthorizationNotFound:
                # A partial migration must be visible but must never inherit
                # legacy Account permissions as an authorization fallback.
                authorization = {
                    "tenant_id": self.tenant_id,
                    "principal_id": str(account.get("id") or ""),
                    "tenant_role": None,
                    "membership_status": "unprovisioned",
                    "membership_revision": 0,
                    "permission_profile": None,
                    "permission_overrides": {},
                    "permission_revision": 0,
                    "effective_permissions": [],
                }
            users.append({
                "id": account.get("id"),
                "display_name": account.get("display_name"),
                "status": account.get("status"),
                "account_role": account.get("role"),
                **authorization,
            })
        return {
            "ok": True,
            "tenant_id": self.tenant_id,
            "users": users,
            "catalog": catalog_projection(),
            "password_reset_requests": accounts.get("password_reset_requests", []),
        }

    def my_access(self) -> dict:
        actor = self.caller()
        context = self.authorization.access_context(actor.principal_id, self.tenant_id)
        memberships = self.authorization.list_effective_memberships(
            actor.principal_id, self.tenant_id,
        )
        return {
            "ok": True,
            "tenant_id": self.tenant_id,
            "principal_id": actor.principal_id,
            "tenant_role": context.tenant_role,
            "capabilities": sorted(context.capabilities),
            "access_revision": context.membership_revision,
            "permission_revision": context.permission_revision,
            "memberships": [{
                "scope_kind": row.scope_kind,
                "scope_ref": row.scope_ref,
                "role": row.role,
                "revision": row.revision,
            } for row in memberships],
        }

    def get_member(self, user_id: str) -> dict:
        self._manager()
        account = self.accounts.get_account(user_id)
        if account is None:
            return {"ok": False, "error": "not_found"}
        return {"ok": True, "user": self._member_projection(account)}

    def invite_account(self, user_id: str, display_name: str = "",
                       role: str = "member", ttl_days: int = 7) -> dict:
        self._manager()
        result = self.accounts.invite_account(user_id, display_name, role, ttl_days)
        if result.get("ok") is not True:
            return result
        projection = self._project_account(result["user"])
        return {
            **result,
            "authorization": _transport(projection),
            "user": self._member_projection(result["user"]),
        }

    def activate_account(self, code: str, password: str) -> dict:
        result = self.accounts.activate_account(code, password)
        user = result.get("user") or result.get("account")
        if result.get("ok") is not True or not isinstance(user, dict):
            return result
        projection = self._project_account(user)
        return {**result, "authorization": _transport(projection)}

    def reconcile_account(self, account: dict) -> dict:
        """Provision an already completed Account lifecycle step."""

        return _transport(self._project_account(account))

    def set_account_status(self, user_id: str, status: str) -> dict:
        self._manager()
        current = self.accounts.get_account(user_id)
        if current is None:
            return {"ok": False, "error": "not_found"}
        if status == "suspended":
            # Revoke data access before the AuthN state transition. If Account
            # fails, the subject remains safely denied and a retry reconciles.
            self.authorization.provision_account_principal(
                self.tenant_id, user_id,
                account_role=str(current.get("role") or "member"),
                account_status="suspended",
                now=self.clock(),
            )
            result = self.accounts.set_account_status(user_id, status)
            if result.get("ok") is True:
                result = {**result, "user": self._member_projection(result["user"])}
            return result
        result = self.accounts.set_account_status(user_id, status)
        if result.get("ok") is True:
            self._project_account(result["user"])
            result = {**result, "user": self._member_projection(result["user"])}
        return result

    def set_tenant_role(
        self, user_id: str, role: str, *, expected_revision: int,
    ) -> dict:
        actor = self._manager()
        if actor.access_context is None or actor.access_context.tenant_role != "owner":
            raise PermissionError("tenant_owner_required")
        selected = str(role or "").strip()
        if selected not in {"owner", "admin", "member", "auditor"}:
            raise ValueError("invalid_tenant_role")
        current = self.authorization.principal_projection(self.tenant_id, user_id)
        if current["tenant_role"] == "owner" and selected != "owner":
            owners = [
                row for row in self.authorization.tenant_members(self.tenant_id)
                if row.status == "active" and row.role == "owner"
            ]
            if len(owners) <= 1:
                raise ValueError("last_tenant_owner_cannot_be_demoted")
        membership = self.authorization.assign_scope_role(
            tenant_id=self.tenant_id,
            scope_ref=f"tenant://{self.tenant_id}",
            principal_id=user_id,
            role=selected,
            expected_revision=expected_revision,
            now=self.clock(),
        )
        return {"ok": True, "membership": _transport(membership),
                "user": self._member_projection(self.accounts.get_account(user_id) or {})}

    def set_account_permissions(
        self,
        user_id: str,
        permission_profile: str,
        permission_overrides: dict[str, bool] | None,
        expected_revision: int,
    ) -> dict:
        self._manager()
        assignment = self.authorization.set_capabilities(
            tenant_id=self.tenant_id,
            principal_id=user_id,
            profile_id=permission_profile,
            overrides=permission_overrides,
            expected_revision=expected_revision,
            now=self.clock(),
        )
        return {
            "ok": True,
            "changed": True,
            "assignment": _transport(assignment),
            "user": self._member_projection(self.accounts.get_account(user_id) or {}),
        }

    def _member_projection(self, account: dict) -> dict:
        if not account:
            return {}
        return {
            "id": account.get("id"),
            "display_name": account.get("display_name"),
            "status": account.get("status"),
            "account_role": account.get("role"),
            **self.authorization.principal_projection(
                self.tenant_id, str(account["id"]),
            ),
        }

    def _project_account(self, account: dict) -> dict:
        facts = {
            "account_role": str(account.get("role") or "member"),
            "account_status": str(account.get("status") or "invited"),
            "profile_id": str(account.get("permission_profile") or "full-collaborator"),
            "overrides": dict(account.get("permission_overrides") or {}),
            "now": self.clock(),
        }
        if facts["account_role"] == "owner" and facts["account_status"] == "active":
            return self.authorization.bootstrap_owner_tenant(
                self.tenant_id, str(account["id"]), now=self.clock(),
            )
        try:
            return self.authorization.provision_account_principal(
                self.tenant_id, str(account["id"]), **facts,
            )
        except AuthorizationNotFound as error:
            if (str(error) != "tenant_not_found"
                    or facts["account_role"] != "owner"
                    or facts["account_status"] != "active"):
                raise
            return self.authorization.create_tenant(
                self.tenant_id, str(account["id"]), now=self.clock(),
            )


class ProjectAccessAdministration:
    """Project membership commands over the same Authorization authority."""

    def __init__(self, *, tenant_id: str, authorization: AuthorizationAPI,
                 caller: Callable[[], Caller], clock: Callable[[], str]):
        self.tenant_id = tenant_id
        self.authorization = authorization
        self.caller = caller
        self.clock = clock

    def list_members(self, project_id: str) -> dict:
        self._require(project_id, "read")
        rows = self.authorization.project_members(self.tenant_id, project_id)
        return {"ok": True, "project": project_id, "members": [{
            "principal_id": row.principal_id,
            "role": row.role,
            "status": row.status,
            "revision": row.revision,
        } for row in rows]}

    def set_member(self, project_id: str, principal_id: str, role: str,
                   *, expected_revision: int | None = None) -> dict:
        self._require(project_id, "administer")
        membership = self.authorization.assign_scope_role(
            tenant_id=self.tenant_id,
            scope_ref=f"project://{project_id}",
            principal_id=principal_id,
            role=role,
            expected_revision=expected_revision,
            now=self.clock(),
        )
        return {"ok": True, "membership": _transport(membership)}

    def remove_member(self, project_id: str, principal_id: str,
                      *, expected_revision: int) -> dict:
        self._require(project_id, "administer")
        membership = self.authorization.set_membership_status(
            tenant_id=self.tenant_id,
            scope_ref=f"project://{project_id}",
            principal_id=principal_id,
            status="removed",
            expected_revision=expected_revision,
            now=self.clock(),
        )
        return {"ok": True, "membership": _transport(membership)}

    def _require(self, project_id: str, action: str) -> Caller:
        actor = self.caller()
        decision = self.authorization.decide(
            actor.principal_id,
            self.tenant_id,
            AccessRequest(
                ResourceScope.project(self.tenant_id, project_id),
                action,
                "authorization.project-membership",
            ),
        )
        if not decision.allowed:
            raise PermissionError("project_not_found")
        return actor


__all__ = ["ProjectAccessAdministration", "TenantAccessAdministration"]
