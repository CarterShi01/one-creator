"""Account/AuthZ lifecycle composition is retryable and fail closed."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile

from oc_app.bootstrap.storage import storage_runtime
from oc_app.modules.authorization.adapters import SqlAuthorizationRepository
from oc_app.modules.authorization.application import AuthorizationService
from oc_app.modules.authorization.domain.model import AccessRequest, ResourceScope
from oc_app.bootstrap.access_administration import TenantAccessAdministration
from oc_app.platform.invocation.principal import Caller, caller_from_access_context


NOW = "2026-10-15T08:00:00+00:00"


class Accounts:
    def __init__(self):
        self.users = {"alice": {
            "id": "alice", "role": "owner", "status": "active",
            "permission_profile": "full-collaborator", "permission_overrides": {},
            "permission_revision": 1,
        }}

    def get_account(self, user_id):
        value = self.users.get(user_id)
        return None if value is None else dict(value)

    def invite_identity_account(self, user_id, email, display_name="", role="member", ttl_days=7):
        user = {
            "id": user_id, "display_name": display_name, "role": role,
            "status": "invited", "permission_profile": "full-collaborator",
            "permission_overrides": {}, "permission_revision": 1,
        }
        self.users[user_id] = user
        return {"ok": True, "email": email, "user": dict(user)}

    def activate_identity(self, user_id):
        self.users[user_id]["status"] = "active"
        return {"ok": True, "user": dict(self.users[user_id])}

    def set_account_status(self, user_id, status):
        self.users[user_id]["status"] = status
        return {"ok": True, "user": dict(self.users[user_id])}

    def set_account_permissions(self, user_id, profile, overrides, expected_revision):
        user = self.users[user_id]
        assert user["permission_revision"] == expected_revision
        user["permission_profile"] = profile
        user["permission_overrides"] = dict(overrides or {})
        user["permission_revision"] += 1
        return {"ok": True, "changed": True, "user": dict(user)}


class Directory:
    def __init__(self, accounts):
        self.accounts = accounts

    def principal_status(self, principal_id):
        account = self.accounts.get_account(principal_id)
        return None if account is None else account["status"]


def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-access-admin-") as directory:
        runtime = storage_runtime(Path(directory) / "object.db")
        runtime.initialize()
        repository = SqlAuthorizationRepository(factory=runtime.relational)
        repository.activate_empty(source_digest="fresh", activated_at=NOW)
        accounts = Accounts()
        authorization = AuthorizationService(
            repository=repository, principals=Directory(accounts),
        )
        authorization.create_tenant("acme", "alice", now=NOW)
        manager = caller_from_access_context(authorization.access_context("alice", "acme"))
        admin = TenantAccessAdministration(
            tenant_id="acme", accounts=accounts, authorization=authorization,
            caller=lambda: manager, clock=lambda: NOW,
        )

        invited = accounts.invite_identity_account("bob", "bob@example.test", "Bob")
        invited_projection = admin.reconcile_account(invited["user"])
        assert invited_projection["tenant_membership"]["status"] == "pending"
        json.dumps(invited_projection)
        activated = accounts.activate_identity("bob")
        activated_projection = admin.reconcile_account(activated["user"])
        assert activated_projection["tenant_membership"]["status"] == "active"
        json.dumps(activated_projection)
        membership = repository.membership("acme", "tenant://acme", "bob")
        assert membership.status == "active"

        changed_role = admin.set_tenant_role(
            "bob", "admin", expected_revision=membership.revision,
        )
        assert changed_role["membership"]["role"] == "admin"
        json.dumps(changed_role)
        restored_role = admin.set_tenant_role(
            "bob", "member", expected_revision=changed_role["membership"]["revision"],
        )
        assert restored_role["membership"]["role"] == "member"

        changed = admin.set_account_permissions(
            "bob", "full-collaborator", {"automation.manage": False}, 1,
        )
        assert changed["user"]["permission_revision"] == 2
        assert changed["assignment"]["revision"] == 2
        json.dumps(changed)
        assert accounts.users["bob"]["permission_revision"] == 1
        assert repository.assignment("acme", "bob").revision == 2
        assert "automation.manage" not in authorization.access_context("bob", "acme").capabilities

        suspended = admin.set_account_status("bob", "suspended")
        assert suspended["ok"]
        assert repository.membership("acme", "tenant://acme", "bob").status == "suspended"
        assert not authorization.decide(
            "bob", "acme",
            AccessRequest(
                ResourceScope.principal("acme", "bob"),
                "read", "memory.entry",
            ),
        ).allowed

        denied = TenantAccessAdministration(
            tenant_id="acme", accounts=accounts, authorization=authorization,
            caller=lambda: Caller("bob"), clock=lambda: NOW,
        )
        try:
            denied.set_account_status("bob", "active")
        except PermissionError:
            pass
        else:
            raise AssertionError("a non-manager invited an Account")


def main() -> int:
    check()
    print("OC tenant access administration: identity invite, activation, capabilities, suspend, and deny pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
