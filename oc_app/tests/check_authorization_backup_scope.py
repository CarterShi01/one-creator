"""Object DB backups bind recovery evidence to Authorization scope state."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile

from oc_app.bootstrap.storage import storage_runtime
from oc_app.modules.authorization.adapters import LegacyAccountImporter, SqlAuthorizationRepository
from storage.sqlite_backup import SQLiteBackupError, create_backup, restore_backup, verify_backup


NOW = "2026-10-15T00:00:00Z"


def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-authz-backup-") as directory:
        root = Path(directory)
        source = root / "source.db"
        runtime = storage_runtime(source)
        runtime.initialize()
        repository = SqlAuthorizationRepository(factory=runtime.relational)
        importer = LegacyAccountImporter(repository)
        plan = importer.plan(tenant_id="acme", accounts=[{
            "id": "alice", "role": "owner", "status": "active",
        }], now=NOW)
        importer.apply(plan, approved_digest=plan.source_digest, activated_at=NOW)

        backup = root / "backup" / "object.db"
        created = create_backup(source, backup)
        assert created["schema"] == 2
        assert created["access_scope"]["authority_state"] == "active"
        assert created["access_scope"]["tenants"] == [{
            "tenant_id": "acme", "status": "active", "revision": 1,
            "access_revision": 1,
        }]
        verified = verify_backup(backup, created["manifest"])
        assert verified["access_scope"] == created["access_scope"]
        restored = root / "restored" / "object.db"
        restore_backup(backup, restored, created["manifest"])
        restored_repository = SqlAuthorizationRepository(
            factory=storage_runtime(restored).relational,
        )
        assert restored_repository.cutover_status()["status"] == "active"

        manifest = Path(created["manifest"])
        forged = json.loads(manifest.read_text())
        forged["access_scope"]["membership_count"] = 0
        manifest.write_text(json.dumps(forged))
        try:
            verify_backup(backup, manifest)
        except SQLiteBackupError as error:
            assert "scope metadata" in str(error)
        else:
            raise AssertionError("forged Authorization backup manifest was accepted")


def main() -> int:
    check()
    print("Authorization backup scope: manifest binding, restore, and tamper denial pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
