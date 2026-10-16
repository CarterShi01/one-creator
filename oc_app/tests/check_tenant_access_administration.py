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

    def invite_account(self, user_id, display_name="", role="member", ttl_days=7):
        user = {
            "id": user_id, "display_name": display_name, "role": role,
            "status": "invited", "permission_profile": "full-collaborator",
            "permission_overrides": {}, "permission_revision": 1,
        }
        self.users[user_id] = user
        return {"ok": True, "code": "invite-bob", "user": dict(user)}

    def activate_account(self, code, password):
        if code != "invite-bob":
            return {"ok": False, "error": "invalid_invite"}
        self.users["bob"]["status"] = "active"
        return {"ok": True, "user": dict(self.users["bob"])}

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

        invited = admin.invite_account("bob", "Bob")
        assert invited["ok"] and invited["authorization"]["tenant_membership"]["status"] == "pending"
        json.dumps(invited)
        activated = admin.activate_account("invite-bob", "correct horse battery staple")
        assert activated["ok"]
        json.dumps(activated)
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
            "bob", "full-collaborator", {"assistant.use": False}, 1,
        )
        assert changed["user"]["permission_revision"] == 2
        assert changed["assignment"]["revision"] == 2
        json.dumps(changed)
        assert accounts.users["bob"]["permission_revision"] == 1
        assert repository.assignment("acme", "bob").revision == 2
        assert "assistant.use" not in authorization.access_context("bob", "acme").capabilities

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
            denied.invite_account("carol")
        except PermissionError:
            pass
        else:
            raise AssertionError("a non-manager invited an Account")


def main() -> int:
    check()
    print("OC tenant access administration: invite, activate, capabilities, suspend, and deny pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
