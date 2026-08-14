#!/usr/bin/env python3
"""Snapshot request paths use receipts and shallow Desk metadata only."""
from __future__ import annotations

import importlib.util
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path


HERE = Path(__file__).resolve().parent
BRAIN = HERE.parent
REPO = BRAIN.parent
sys.path.insert(0, str(BRAIN))
sys.path.insert(0, str(REPO))
import _paths  # noqa: F401,E402
import snapshot  # noqa: E402
from adapters import desk as desk_adapter  # noqa: E402
from adapters import storage_health as health_adapter  # noqa: E402
from kernel import storage_port  # noqa: E402
import storage  # noqa: E402
from storage.api import StorageCatalog  # noqa: E402
from storage.health import write_receipt  # noqa: E402


def main():
    checks = []

    def check(name, condition):
        checks.append(bool(condition))
        print(("PASS " if condition else "FAIL ") + name)

    with tempfile.TemporaryDirectory(prefix="oc-snapshot-storage-") as temporary:
        root = Path(temporary) / "storage"
        old_root = os.environ.get("OC_STORAGE_ROOT")
        os.environ["OC_STORAGE_ROOT"] = str(root)
        catalog = StorageCatalog(storage_root=root)
        write_receipt({"ok": True, "checks": {
            "object_database": {"ok": True, "present": True},
            "databases": {"ok": True, "principals": {}},
            "activation": {"ok": True, "scopes": {}},
            "git_backup": {"ok": True},
        }}, catalog=catalog)

        calls = {"doctor": 0, "subprocess": 0, "sqlite": 0}
        doctor_path = REPO / "storage" / "storage-ops" / "doctor.py"
        spec = importlib.util.spec_from_file_location("snapshot_test_doctor", doctor_path)
        doctor = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(doctor)
        original_doctor = doctor.build_report
        original_run = subprocess.run
        original_connect = sqlite3.connect
        doctor.build_report = lambda *_a, **_kw: calls.__setitem__("doctor", calls["doctor"] + 1)

        def forbidden_run(*_args, **_kwargs):
            calls["subprocess"] += 1
            raise AssertionError("snapshot invoked subprocess")

        def forbidden_connect(*_args, **_kwargs):
            calls["sqlite"] += 1
            raise AssertionError("snapshot invoked SQLite probe")

        original_probe = snapshot.probe

        def isolated_probe(fn, *args, **kwargs):
            if fn is health_adapter.read:
                return fn(*args, **kwargs), {"ok": True, "fetched_at": "test", "error": None}
            return None, {"ok": False, "fetched_at": "test", "error": "isolated"}

        subprocess.run = forbidden_run
        sqlite3.connect = forbidden_connect
        snapshot.probe = isolated_probe
        try:
            projected = snapshot._build(principal="founder")
        finally:
            snapshot.probe = original_probe
            subprocess.run = original_run
            sqlite3.connect = original_connect
            doctor.build_report = original_doctor
        check("snapshot build reads a health receipt without Doctor/Git/SQLite probes",
              projected["storage"]["available"] and calls == {
                  "doctor": 0, "subprocess": 0, "sqlite": 0})

        desk = storage.Desk(catalog.location("desk.files", principal="founder").path,
                            "founder", quota_bytes=1024 * 1024,
                            max_file_bytes=1024 * 1024, free_reserve_bytes=0)
        desk.write("one.txt", b"private body")
        desk.mkdir("folder")
        desk.write("folder/deep.txt", b"private descendant")
        desk.read = lambda *_a, **_kw: (_ for _ in ()).throw(
            AssertionError("Desk snapshot read a body"))
        desk._hash_file = lambda *_a, **_kw: (_ for _ in ()).throw(
            AssertionError("Desk snapshot hashed a body"))
        desk._hash_dir_fd = lambda *_a, **_kw: (_ for _ in ()).throw(
            AssertionError("Desk snapshot recursively hashed a directory"))
        storage_port.configure(storage, desk_factory=lambda _owner, audit=None: desk)
        desk_projection = desk_adapter.index(principal="founder", limit=1)
        check("Desk snapshot is bounded before stat and never reads/hashes content",
              desk_projection["truncated"] and len(desk_projection["entries"]) == 1
              and "etag" not in desk_projection["entries"][0])

        if old_root is None:
            os.environ.pop("OC_STORAGE_ROOT", None)
        else:
            os.environ["OC_STORAGE_ROOT"] = old_root

    print("\nStorage snapshot behavior selftest: %d passed, %d failed" %
          (sum(checks), len(checks) - sum(checks)))
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
