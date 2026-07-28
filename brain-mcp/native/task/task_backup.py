"""Consistent backup, restore, and doctor checks for the neutral Task Store."""

import argparse
import datetime
import os
import sqlite3
import sys
import tempfile

from task_errors import StoreCorrupt, ValidationError
from task_store import SCHEMA_VERSION, default_db_path


def validate_database(path):
    if not os.path.isfile(path):
        raise StoreCorrupt("Task Store database does not exist")
    connection = sqlite3.connect(path, timeout=30)
    try:
        result = connection.execute("PRAGMA quick_check").fetchone()[0]
        if result != "ok":
            raise StoreCorrupt("Task Store quick_check failed: %s" % result)
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version != SCHEMA_VERSION:
            raise StoreCorrupt("Task Store schema version is %s, expected %s" % (version, SCHEMA_VERSION))
        tables = {row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()}
        required = {
            "tasks", "task_messages", "task_artifacts", "task_events",
            "task_attempts", "task_dependencies", "task_bindings",
        }
        if not required <= tables:
            raise StoreCorrupt("Task Store is missing tables: %s" % sorted(required - tables))
        cycle = connection.execute(
            "WITH RECURSIVE reach(start,node) AS ("
            " SELECT task_id,depends_on_task_id FROM task_dependencies"
            " UNION SELECT reach.start,d.depends_on_task_id FROM reach"
            " JOIN task_dependencies d ON d.task_id=reach.node"
            ") SELECT start FROM reach WHERE start=node LIMIT 1"
        ).fetchone()
        if cycle is not None:
            raise StoreCorrupt("Task dependency graph contains a cycle")
        return {"ok": True, "schemaVersion": version, "tables": sorted(required)}
    finally:
        connection.close()


def default_backup_path(source=None, now=None):
    source = os.path.abspath(source or default_db_path())
    timestamp = now or datetime.datetime.now(datetime.timezone.utc)
    stamp = timestamp.strftime("%Y%m%dT%H%M%SZ")
    return os.path.join(os.path.dirname(source), "backups", "tasks-%s.db" % stamp)


def backup_database(source=None, destination=None):
    source = os.path.abspath(source or default_db_path())
    validate_database(source)
    destination = os.path.abspath(destination or default_backup_path(source))
    if source == destination:
        raise ValidationError("Task Store backup destination must differ from source")
    os.makedirs(os.path.dirname(destination), exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".tasks-backup-", suffix=".db",
                                               dir=os.path.dirname(destination))
    os.close(descriptor)
    try:
        source_connection = sqlite3.connect(source, timeout=30)
        destination_connection = sqlite3.connect(temporary, timeout=30)
        try:
            source_connection.backup(destination_connection)
            destination_connection.commit()
        finally:
            destination_connection.close()
            source_connection.close()
        validate_database(temporary)
        os.replace(temporary, destination)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return destination


def restore_database(source, destination=None, overwrite=False):
    source = os.path.abspath(source)
    validate_database(source)
    destination = os.path.abspath(destination or default_db_path())
    if os.path.exists(destination) and not overwrite:
        raise ValidationError("Task Store restore destination already exists")
    if source == destination:
        raise ValidationError("Task Store restore source and destination must differ")
    os.makedirs(os.path.dirname(destination), exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".tasks-restore-", suffix=".db",
                                               dir=os.path.dirname(destination))
    os.close(descriptor)
    try:
        source_connection = sqlite3.connect(source, timeout=30)
        destination_connection = sqlite3.connect(temporary, timeout=30)
        try:
            source_connection.backup(destination_connection)
            destination_connection.commit()
        finally:
            destination_connection.close()
            source_connection.close()
        validate_database(temporary)
        os.replace(temporary, destination)
        for suffix in ("-wal", "-shm"):
            sidecar = destination + suffix
            if os.path.exists(sidecar):
                os.unlink(sidecar)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return destination


def doctor(path=None):
    target = os.path.abspath(path or default_db_path())
    try:
        result = validate_database(target)
    except (StoreCorrupt, OSError, sqlite3.Error) as error:
        return {"ok": False, "path": target, "detail": str(error)}
    stale_after = int(os.environ.get("OC_TASK_BINDING_STALE_SEC", "300"))
    now = datetime.datetime.now(datetime.timezone.utc)
    connection = sqlite3.connect(target, timeout=30)
    connection.row_factory = sqlite3.Row
    try:
        rows = connection.execute(
            "SELECT state,updated_at FROM task_bindings "
            "WHERE state IN ('pending','unknown','failed')"
        ).fetchall()
    finally:
        connection.close()
    stale = 0
    failed = 0
    for row in rows:
        if row["state"] == "failed":
            failed += 1
            continue
        try:
            updated = datetime.datetime.fromisoformat(
                row["updated_at"][:-1] + "+00:00" if row["updated_at"].endswith("Z")
                else row["updated_at"])
            if (now - updated).total_seconds() > stale_after:
                stale += 1
        except (TypeError, ValueError):
            stale += 1
    ok = stale == 0 and failed == 0
    detail = "quick_check=ok; binding stale=%d failed=%d" % (stale, failed)
    return {"ok": ok, "path": target, "detail": detail,
            "schemaVersion": result["schemaVersion"],
            "staleBindings": stale, "failedBindings": failed}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--doctor", action="store_true")
    parser.add_argument("--backup", action="store_true")
    parser.add_argument("--restore")
    parser.add_argument("--database")
    parser.add_argument("--destination")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    if args.doctor:
        result = doctor(args.database)
        print(("PASS " if result["ok"] else "ERROR ") + result["detail"])
        return 0 if result["ok"] else 1
    if args.backup:
        print(backup_database(args.database, args.destination))
        return 0
    if args.restore:
        print(restore_database(args.restore, args.destination or args.database, args.overwrite))
        return 0
    parser.error("choose --doctor, --backup, or --restore")


if __name__ == "__main__":
    sys.exit(main())
