"""Authorization orchestration and mandatory scope-constraint contracts."""

from __future__ import annotations

from pathlib import Path
import tempfile

from oc_app.bootstrap.storage import storage_runtime
from oc_app.modules.authorization.adapters import SqlAuthorizationRepository
from oc_app.modules.authorization.application.service import AuthorizationService
from oc_app.modules.authorization.domain.errors import AuthorizationConflict
from oc_app.modules.authorization.domain.model import AccessRequest, ResourceScope


NOW = "2026-10-15T08:00:00+00:00"


class Principals:
    def __init__(self):
        self.statuses = {"alice": "active", "bob": "active", "mallory": "suspended"}

    def principal_status(self, principal_id: str) -> str | None:
        return self.statuses.get(principal_id)


def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-authorization-app-") as directory:
        runtime = storage_runtime(Path(directory) / "object.db")
        runtime.initialize()
        repository = SqlAuthorizationRepository(factory=runtime.relational)
        repository.activate_empty(source_digest="explicit-empty-v1", activated_at=NOW)
        service = AuthorizationService(repository=repository, principals=Principals())

        service.create_tenant("acme", "alice", now=NOW)
        service.onboard_principal("acme", "bob", now=NOW)
        project = repository.save_scope(ResourceScope.project("acme", "apollo", now=NOW))
        service.assign_scope_role(
            tenant_id="acme",
            scope_ref=project.scope_ref,
            principal_id="bob",
            role="viewer",
            now=NOW,
        )
        read = service.decide("bob", "acme", AccessRequest(
            project, "read", "project.document",
        ))
        assert read.allowed and read.reason == "allowed"
        update = service.decide("bob", "acme", AccessRequest(
            project, "update", "project.document",
        ))
        assert not update.allowed and update.reason == "action_not_allowed"
        foreign = service.decide("bob", "acme", AccessRequest(
            ResourceScope.project("other", "apollo"), "read", "project.document",
        ))
        assert not foreign.allowed and foreign.reason == "tenant_mismatch"
        unassigned = service.decide("alice", "acme", AccessRequest(
            project, "read", "project.document",
        ))
        assert not unassigned.allowed and unassigned.reason == "scope_membership_required"
        inactive = service.decide("mallory", "acme", AccessRequest(
            ResourceScope.principal("acme", "mallory"), "read", "memory.entry",
        ))
        assert not inactive.allowed and inactive.reason == "active_principal_required"

        constraint = service.scope_constraint("bob", "acme")
        assert constraint.allows("acme", "principal://bob")
        assert constraint.allows("acme", "project://apollo")
        assert not constraint.allows("other", "project://apollo")
        assert not constraint.allows("acme", "project://secret")

        owned = service.create_project_scope("acme", "owned", "alice", now=NOW)
        owner_membership = owned["owner_membership"]
        try:
            service.set_membership_status(
                tenant_id="acme", scope_ref="project://owned",
                principal_id="alice", status="removed",
                expected_revision=owner_membership.revision, now=NOW,
            )
        except AuthorizationConflict as error:
            assert "last_scope_owner_required" in str(error)
        else:
            raise AssertionError("the last Project owner was removed")
        try:
            service.provision_account_principal(
                "acme", "alice", account_role="owner",
                account_status="suspended", now=NOW,
            )
        except AuthorizationConflict as error:
            assert "last_scope_owner_required" in str(error)
        else:
            raise AssertionError("the last Tenant owner was suspended")


def main() -> int:
    check()
    print("oc_app Authorization application: access decisions and query constraints pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
