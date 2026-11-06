"""Authorization SQLite authority, CAS, and tenant-key contracts."""

from __future__ import annotations

from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile

from storage.relational import SqlStorageError
from oc_app.bootstrap.storage import storage_runtime
from oc_app.modules.authorization.adapters import SqlAuthorizationRepository
from oc_app.modules.authorization.application.service import membership_id
from oc_app.modules.authorization.domain.errors import AuthorizationConflict
from oc_app.modules.authorization.domain.model import (
    CapabilityAssignment,
    ResourceScope,
    ScopeMembership,
    Tenant,
)


NOW = "2026-10-15T08:00:00+00:00"


def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-authorization-sql-") as directory:
        runtime = storage_runtime(Path(directory) / "object.db")
        runtime.initialize()
        repository = SqlAuthorizationRepository(factory=runtime.relational)
        try:
            repository.get_tenant("acme")
        except SqlStorageError as error:
            assert "not explicitly activated" in str(error)
        else:
            raise AssertionError("inactive authorization authority admitted a read")
        assert repository.activate_empty(source_digest="explicit-empty-v1", activated_at=NOW)["status"] == "active"
        assert repository.activate_empty(source_digest="explicit-empty-v1", activated_at=NOW)["status"] == "active"
        try:
            repository.activate_empty(source_digest="different", activated_at=NOW)
        except AuthorizationConflict:
            pass
        else:
            raise AssertionError("authority digest changed")

        tenant = Tenant("acme", created_at=NOW, updated_at=NOW)
        tenant_scope = ResourceScope.tenant("acme", now=NOW)
        owner_scope = ResourceScope.principal("acme", "alice", now=NOW)
        owner = ScopeMembership(
            membership_id("acme", tenant_scope.scope_ref, "alice"),
            "acme", "tenant", tenant_scope.scope_ref, "alice", "owner",
            created_at=NOW, updated_at=NOW,
        )
        assignment = CapabilityAssignment("acme", "alice", created_at=NOW, updated_at=NOW)
        result = repository.provision_tenant(
            tenant, tenant_scope, owner_scope, owner, assignment,
        )
        assert result["tenant"].tenant_id == "acme"
        assert repository.get_scope("acme", "principal://alice") == owner_scope
        assert repository.access_revision("acme") == 2
        assert repository.membership("acme", "tenant://acme", "alice") == owner

        project = repository.save_scope(ResourceScope.project("acme", "apollo", now=NOW))
        viewer = ScopeMembership(
            membership_id("acme", project.scope_ref, "alice"),
            "acme", "project", project.scope_ref, "alice", "viewer",
            created_at=NOW, updated_at=NOW,
        )
        repository.save_membership(viewer)
        changed = replace(viewer, role="editor", revision=2, updated_at="2026-10-15T08:01:00+00:00")
        assert repository.save_membership(changed, expected_revision=1).role == "editor"
        try:
            repository.save_membership(replace(changed, role="owner", revision=3), expected_revision=1)
        except AuthorizationConflict:
            pass
        else:
            raise AssertionError("stale membership revision overwrote current state")
        stored = repository.memberships_for_principal("acme", "alice")
        assert [item.scope_kind for item in stored] == ["project", "tenant"]

        candidates = (
            replace(changed, role="owner", revision=3, updated_at="2026-10-15T08:01:01+00:00"),
            replace(changed, role="contributor", revision=3, updated_at="2026-10-15T08:01:02+00:00"),
        )

        def race(candidate):
            try:
                repository.save_membership(candidate, expected_revision=2)
                return "saved"
            except AuthorizationConflict:
                return "conflict"

        with ThreadPoolExecutor(max_workers=2) as executor:
            outcomes = list(executor.map(race, candidates))
        assert sorted(outcomes) == ["conflict", "saved"]

        updated_assignment = replace(
            assignment,
            overrides=(("automation.manage", False),),
            revision=2,
            updated_at="2026-10-15T08:02:00+00:00",
        )
        repository.save_assignment(updated_assignment, expected_revision=1)
        assert "automation.manage" not in repository.assignment("acme", "alice").effective()
        assert repository.access_revision("acme") == 7
        runtime.upgrade()
        assert runtime.check()["status"] == "ready"


def main() -> int:
    check()
    print("oc_app Authorization repository: activation, tenant keys, and CAS contracts pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
