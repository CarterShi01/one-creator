#!/usr/bin/env python3
"""Desk request-path metadata never reads or recursively hashes bodies."""

from __future__ import annotations

import tempfile
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from storage.desk import Desk


def main():
    checks = []

    def check(name, condition):
        checks.append(bool(condition))
        print(("PASS " if condition else "FAIL ") + name)

    with tempfile.TemporaryDirectory(prefix="oc-desk-metadata-") as temporary:
        desk = Desk(Path(temporary) / "desk", "carter", quota_bytes=1024 * 1024,
                    max_file_bytes=1024 * 1024, free_reserve_bytes=0)
        desk.write("a.txt", b"secret-a")
        desk.mkdir("folder")
        desk.write("folder/deep.txt", b"secret-b")
        (desk.root / ".oc-context-lock-test").write_bytes(b"")
        original_hash_file = desk._hash_file
        original_hash_dir = desk._hash_dir_fd
        desk._hash_file = lambda *_a, **_kw: (_ for _ in ()).throw(
            AssertionError("metadata opened a file body"))
        desk._hash_dir_fd = lambda *_a, **_kw: (_ for _ in ()).throw(
            AssertionError("metadata recursively hashed a directory"))
        try:
            result = desk.list_metadata("", limit=1)
            check("limit applies before metadata probes", result["count"] == 1
                  and result["truncated"])
            check("metadata carries no strong etag or body", result["entries"][0]["etag"] is None
                  and "data" not in result["entries"][0])
            visible = desk.list_metadata("", limit=20)
            check("Context internal locks stay out of metadata",
                  all(not row["name"].startswith(".oc-context-")
                      for row in visible["entries"]))
        finally:
            desk._hash_file = original_hash_file
            desk._hash_dir_fd = original_hash_dir

    print("\nDesk lightweight metadata selftest: %d passed, %d failed" %
          (sum(checks), len(checks) - sum(checks)))
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
