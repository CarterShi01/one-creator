"""Shared-team Project visibility becomes explicit Project memberships."""

from __future__ import annotations

from pathlib import Path
import tempfile

from oc_app.bootstrap.storage import storage_runtime
from oc_app.modules.authorization.adapters import (
    LegacyAccountImporter,
    LegacyProjectMembershipImporter,
    SqlAuthorizationRepository,
)


NOW = "2026-10-15T08:00:00+00:00"


def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-project-membership-import-") as directory:
        runtime = storage_runtime(Path(directory) / "object.db")
        runtime.initialize()
        repository = SqlAuthorizationRepository(factory=runtime.relational)
        accounts = [
            {"id": "alice", "role": "owner", "status": "active"},
            {"id": "bob", "role": "member", "status": "active"},
            {"id": "carol", "role": "member", "status": "suspended"},
        ]
        account_importer = LegacyAccountImporter(repository)
        account_plan = account_importer.plan(tenant_id="acme", accounts=accounts, now=NOW)
        account_importer.apply(
            account_plan, approved_digest=account_plan.source_digest, activated_at=NOW,
        )
        projects = [
            {
                "slug": "apollo", "status": "active", "owner_ref": "principal://alice",
                "members": ["alice", "carol", "missing"],
            },
            {
                "slug": "history", "status": "archived", "owner_ref": "principal://alice",
                "members": [],
            },
        ]
        importer = LegacyProjectMembershipImporter(repository)
        plan = importer.plan(
            tenant_id="acme", accounts=accounts, projects=projects, now=NOW,
        )
        assert not plan.blockers
        assert plan.unknown_declared_members == (("apollo", "carol"), ("apollo", "missing"))
        assert plan.counts == {"scopes": 2, "memberships": 4}
        receipt = importer.apply(plan, approved_digest=plan.source_digest, applied_at=NOW)
        assert receipt["counts"] == plan.counts
        assert importer.apply(plan, approved_digest=plan.source_digest, applied_at=NOW) == receipt
        apollo = repository.memberships_for_scope("acme", "project://apollo")
        assert [(item.principal_id, item.role) for item in apollo] == [
            ("alice", "owner"), ("bob", "editor"),
        ]
        assert {item.scope_ref for item in repository.memberships_for_principal("acme", "bob")} >= {
            "project://apollo", "project://history",
        }

        legacy = importer.plan(
            tenant_id="acme", accounts=accounts, projects=[{
                "slug": "legacy", "status": "active",
                "owner_ref": "principal://founder", "members": [],
            }], now=NOW,
        )
        assert not legacy.blockers
        assert [(item.principal_id, item.role) for item in legacy.memberships] == [
            ("alice", "owner"), ("bob", "editor"),
        ]

    with tempfile.TemporaryDirectory(prefix="oc-empty-project-import-") as directory:
        runtime = storage_runtime(Path(directory) / "object.db")
        runtime.initialize()
        repository = SqlAuthorizationRepository(factory=runtime.relational)
        accounts = [{"id": "alice", "role": "owner", "status": "active"}]
        account_importer = LegacyAccountImporter(repository)
        account_plan = account_importer.plan(tenant_id="empty", accounts=accounts, now=NOW)
        account_importer.apply(
            account_plan, approved_digest=account_plan.source_digest, activated_at=NOW,
        )
        importer = LegacyProjectMembershipImporter(repository)
        plan = importer.plan(tenant_id="empty", accounts=accounts, projects=[], now=NOW)
        assert plan.counts == {"scopes": 0, "memberships": 0}
        receipt = importer.apply(plan, approved_digest=plan.source_digest, applied_at=NOW)
        assert receipt["import_id"].endswith(":empty") and receipt["counts"] == plan.counts
        assert importer.apply(plan, approved_digest=plan.source_digest, applied_at=NOW) == receipt


def main() -> int:
    check()
    print("Authorization Project import: shared visibility, roles, reports, and idempotence pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
