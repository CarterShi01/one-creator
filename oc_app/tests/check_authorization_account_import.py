"""Dry-run, approval, atomicity, and idempotence of the Account import."""

from __future__ import annotations

from pathlib import Path
import tempfile

from oc_app.bootstrap.storage import storage_runtime
from oc_app.modules.authorization.adapters import LegacyAccountImporter, SqlAuthorizationRepository


NOW = "2026-10-15T08:00:00+00:00"


def accounts() -> list[dict]:
    return [
        {
            "id": "alice", "role": "owner", "status": "active",
            "permission_profile": "full-collaborator", "permission_overrides": {},
            "permission_revision": 2,
        },
        {
            "id": "bob", "role": "member", "status": "active",
            "permission_profile": "full-collaborator",
            "permission_overrides": {"automation.manage": False},
            "permission_revision": 3,
        },
        {
            "id": "carol", "role": "member", "status": "invited",
            "permission_profile": "full-collaborator", "permission_overrides": {},
            "permission_revision": 1,
        },
        {
            "id": "legacy@accounts.one-creator.local", "role": "owner", "status": "active",
            "permission_profile": "full-collaborator", "permission_overrides": {},
            "permission_revision": 1,
        },
    ]


def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-authorization-import-") as directory:
        runtime = storage_runtime(Path(directory) / "object.db")
        runtime.initialize()
        repository = SqlAuthorizationRepository(factory=runtime.relational)
        importer = LegacyAccountImporter(repository)
        plan = importer.plan(tenant_id="acme", accounts=accounts(), now=NOW)
        assert plan.counts == {"tenants": 1, "scopes": 5, "memberships": 4, "assignments": 4}
        assert len(plan.source_digest) == 64
        try:
            importer.apply(plan, approved_digest="wrong", activated_at=NOW)
        except ValueError as error:
            assert "approved" in str(error)
        else:
            raise AssertionError("unapproved import was applied")
        assert repository.authority_state() is None

        receipt = importer.apply(plan, approved_digest=plan.source_digest, activated_at=NOW)
        assert receipt["status"] == "active" and receipt["counts"] == plan.counts
        repeated = importer.apply(plan, approved_digest=plan.source_digest, activated_at=NOW)
        assert repeated == receipt
        assert repository.membership("acme", "tenant://acme", "alice").role == "owner"
        assert repository.membership("acme", "tenant://acme", "carol").status == "pending"
        assert repository.membership(
            "acme", "tenant://acme", "legacy@accounts.one-creator.local",
        ).role == "owner"
        bob = repository.assignment("acme", "bob")
        assert bob.revision == 3 and "automation.manage" not in bob.effective()
        assert repository.access_revision("acme") == 1

        reordered = importer.plan(tenant_id="acme", accounts=list(reversed(accounts())), now=NOW)
        assert reordered.source_digest == plan.source_digest and reordered == plan

    with tempfile.TemporaryDirectory(prefix="oc-authorization-multi-owner-") as directory:
        runtime = storage_runtime(Path(directory) / "object.db")
        runtime.initialize()
        repository = SqlAuthorizationRepository(factory=runtime.relational)
        importer = LegacyAccountImporter(repository)
        source = accounts() + [
            {
                "id": "dana", "role": "owner", "status": "active",
                "permission_profile": "full-collaborator", "permission_overrides": {},
                "permission_revision": 1,
            },
            {
                "id": "erin", "role": "owner", "status": "suspended",
                "permission_profile": "full-collaborator", "permission_overrides": {},
                "permission_revision": 1,
            },
        ]
        plan = importer.plan(tenant_id="acme", accounts=source, now=NOW)
        importer.apply(plan, approved_digest=plan.source_digest, activated_at=NOW)
        assert repository.membership("acme", "tenant://acme", "dana").role == "owner"
        assert repository.membership("acme", "tenant://acme", "erin").status == "suspended"


def main() -> int:
    check()
    print("oc_app Authorization Account import: plan, approval, atomic apply, and idempotence pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
