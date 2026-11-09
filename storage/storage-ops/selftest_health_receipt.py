#!/usr/bin/env python3
"""Storage Health receipts are safe, explicit about absence, and freshness-aware."""
from __future__ import annotations

import json
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from storage.api import StorageCatalog  # noqa: E402
from storage.health import read_receipt, safe_receipt, write_receipt  # noqa: E402


def main():
    checks = []

    def check(name, condition):
        checks.append(bool(condition))
        print(("PASS " if condition else "FAIL ") + name)

    dirty = {
        "ok": False,
        "checks": {
            "object_database": {"ok": True, "present": True, "bytes": 42,
                                "user_version": 7, "tables": ["secret_table"],
                                "path": "/home/founder/private.sqlite"},
            "databases": {"ok": True, "principals": {
                "founder": {"bytes": 100, "integrity": "ok"}}},
            "activation": {"ok": True, "scopes": {"private-scope": True}},
            "git_backup": {"ok": False, "head": "secret-sha", "branch": "private",
                           "age_seconds": 10, "remote_verified_age_seconds": 20},
            "snapshots": {"ok": True, "channels": {
                "desk": {"verified": True, "age_seconds": 30,
                         "path": "/backup/founder/desk"},
                "provider": {"verified": True, "age_seconds": 40,
                             "path": "/backup/provider"}}},
        },
        "errors": ["database /home/founder/private.sqlite secret_table failed"],
    }
    safe = safe_receipt(dirty)
    serialized = json.dumps(safe, ensure_ascii=False)
    check("safe receipt contains no paths, principals, table names, Git identity, or error bodies",
          all(secret not in serialized for secret in
              ("/home/", "/backup/", "founder", "secret_table", "secret-sha",
               "private-scope", "database ")))
    check("unknown canonical signals remain explicitly unavailable",
          safe["items"]["recovery_restore_drill"]["available"] is False
          and safe["items"]["derived_index"]["ok"] is None
          and "notebook_federation" not in safe["items"])

    with tempfile.TemporaryDirectory(prefix="oc-storage-health-") as temporary:
        catalog = StorageCatalog(storage_root=Path(temporary) / "storage")
        missing = read_receipt(catalog=catalog)
        check("missing receipt is unavailable, never empty-green",
              not missing["available"] and missing["ok"] is None)
        written = write_receipt(dirty, catalog=catalog)
        fresh = read_receipt(catalog=catalog, max_age_seconds=60)
        generated = datetime.fromisoformat(written["generated_at"].replace("Z", "+00:00"))
        stale = read_receipt(catalog=catalog, max_age_seconds=60,
                             now=generated + timedelta(seconds=61))
        check("persisted receipt is fresh within its budget",
              fresh["available"] and not fresh["stale"])
        check("receipt age crossing the budget is explicit stale", stale["stale"])

    print("\nStorage Health receipt selftest: %d passed, %d failed" %
          (sum(checks), len(checks) - sum(checks)))
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
