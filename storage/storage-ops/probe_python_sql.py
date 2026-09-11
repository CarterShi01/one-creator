#!/usr/bin/env python3
"""Actual interpreter compatibility probe, isolated data, no provider imports."""
import argparse
from pathlib import Path
import sqlite3
import sys
import tempfile

from storage import Migration, StorageRuntime
from storage.relational import _open, SQLitePolicy, SqlStorageError


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expect", choices=("3.11", "3.12"), required=True)
    args = parser.parse_args()
    assert "%d.%d" % sys.version_info[:2] == args.expect, sys.version
    with tempfile.TemporaryDirectory(prefix="oc-python-sql-", dir="/tmp") as tmp:
        path = Path(tmp) / "probe.db"
        if args.expect == "3.11":
            try:
                _open(path, SQLitePolicy(), mode="rwc")
            except SqlStorageError as exc:
                assert "Python >=3.12" in str(exc)
            else:
                raise AssertionError("3.11 must fail before DB open/create")
            assert list(Path(tmp).iterdir()) == []
        else:
            runtime = StorageRuntime(path=path, migrations=(Migration("probe.v1", "probe", 1,
                "CREATE TABLE probe(id INTEGER PRIMARY KEY, revoked INTEGER NOT NULL);"),))
            runtime.initialize()
            with runtime.relational.transaction() as c:
                c.execute("INSERT INTO probe VALUES(1,0)")
            assert all(Path(str(path) + s).is_file() for s in ("-wal", "-shm"))
            with runtime.relational.read() as c:
                assert c.execute("SELECT revoked FROM probe").fetchone()[0] == 0
            with runtime.relational.transaction() as c:
                c.execute("UPDATE probe SET revoked=1")
            assert runtime.relational.checkpoint(restart=True)["busy"] == 0
            # Real UID readonly permissions after ALL managed writers closed.
            for p in Path(tmp).iterdir():
                p.chmod(0o444)
            Path(tmp).chmod(0o555)
            try:
                with runtime.relational.read() as c:
                    assert c.execute("SELECT revoked FROM probe").fetchone()[0] == 1
                runtime.check()
            finally:
                Path(tmp).chmod(0o700)
                for p in Path(tmp).iterdir():
                    p.chmod(0o600)
    print(f"PASS Python {sys.version.split()[0]} SQLite {sqlite3.sqlite_version}: {args.expect} lifecycle contract")


if __name__ == "__main__":
    main()