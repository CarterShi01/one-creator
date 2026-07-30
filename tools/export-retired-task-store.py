#!/usr/bin/env python3
"""Export metadata-only evidence from the retiring Brain Task Store.

The source database is opened with SQLite ``mode=ro`` and is never migrated,
renamed, or modified. Message/history bodies, event payloads, Artifact inline
parts, lease hashes, and Task metadata prose are deliberately excluded.
"""

import argparse
import collections
import datetime
import hashlib
import json
import os
import re
import sqlite3
import sys
import tempfile
from pathlib import Path


REF = re.compile(r"^[a-z][a-z0-9+.-]*://")
TABLES = (
    "tasks",
    "task_messages",
    "task_artifacts",
    "task_events",
    "task_attempts",
    "task_dependencies",
    "task_bindings",
)


class ExportError(RuntimeError):
    pass


def default_database():
    override = os.environ.get("OC_TASK_DB")
    if override:
        return os.path.abspath(os.path.expanduser(override))
    home = os.environ.get("HERMES_HOME")
    if not home:
        home = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hermes-home")
    return os.path.join(os.path.abspath(os.path.expanduser(home)), "tasks", "tasks.db")


def default_output(database):
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return os.path.join(os.path.dirname(database), "retired", stamp)


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_only_connection(path):
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only=ON")
    return connection


def parse_json(value, fallback):
    try:
        return json.loads(value) if value not in (None, "") else fallback
    except (TypeError, ValueError):
        return fallback


def collect_refs(value):
    refs = set()

    def visit(item):
        if isinstance(item, str):
            if REF.match(item):
                refs.add(item)
        elif isinstance(item, dict):
            for child in item.values():
                visit(child)
        elif isinstance(item, (list, tuple)):
            for child in item:
                visit(child)

    visit(value)
    return sorted(refs)


def table_names(connection):
    return {row[0] for row in connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()}


def write_jsonl(path, rows):
    with open(path, "w", encoding="utf-8", newline="\n") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
            stream.write("\n")


def export_database(database, output):
    database = os.path.abspath(database)
    output = os.path.abspath(output)
    if not os.path.isfile(database):
        raise FileNotFoundError(database)
    before_hash = sha256_file(database)
    connection = read_only_connection(database)
    try:
        quick_check = connection.execute("PRAGMA quick_check").fetchone()[0]
        if quick_check != "ok":
            raise ExportError("Task Store quick_check failed: %s" % quick_check)
        available = table_names(connection)
        missing = set(TABLES) - available
        if missing:
            raise ExportError("Task Store missing tables: %s" % sorted(missing))
        counts = {
            table: int(connection.execute("SELECT COUNT(*) FROM %s" % table).fetchone()[0])
            for table in TABLES
        }

        dependencies = collections.defaultdict(list)
        for row in connection.execute(
                "SELECT task_id,depends_on_task_id FROM task_dependencies "
                "ORDER BY task_id,depends_on_task_id"):
            dependencies[row["task_id"]].append("task://%s" % row["depends_on_task_id"])

        message_counts = collections.Counter(
            {row["task_id"]: int(row["n"]) for row in connection.execute(
                "SELECT task_id,COUNT(*) AS n FROM task_messages GROUP BY task_id")}
        )
        event_counts = collections.Counter()
        event_kinds = collections.defaultdict(set)
        for row in connection.execute(
                "SELECT task_id,kind,COUNT(*) AS n FROM task_events GROUP BY task_id,kind"):
            event_counts[row["task_id"]] += int(row["n"])
            event_kinds[row["task_id"]].add(row["kind"])

        attempts = collections.defaultdict(list)
        for row in connection.execute(
                "SELECT id,task_id,executor_ref,hand_ref,state,revision,started_at,heartbeat_at,"
                "ended_at,outcome FROM task_attempts ORDER BY task_id,started_at,id"):
            attempts[row["task_id"]].append({
                "id": row["id"],
                "executor_ref": row["executor_ref"],
                "hand_ref": row["hand_ref"],
                "state": row["state"],
                "revision": row["revision"],
                "started_at": row["started_at"],
                "heartbeat_at": row["heartbeat_at"],
                "ended_at": row["ended_at"],
                "outcome": row["outcome"],
            })

        task_rows = []
        for row in connection.execute(
                "SELECT id,context_id,state,status_timestamp,metadata,project_ref,assigned_agent_ref,"
                "coordinator_ref,backend_ref,revision,created_at,updated_at,terminal_at "
                "FROM tasks ORDER BY created_at,id"):
            task_rows.append({
                "id": row["id"],
                "context_id": row["context_id"],
                "state": row["state"],
                "status_timestamp": row["status_timestamp"],
                "project_ref": row["project_ref"],
                "assigned_agent_ref": row["assigned_agent_ref"],
                "coordinator_ref": row["coordinator_ref"],
                "backend_ref": row["backend_ref"],
                "revision": row["revision"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "terminal_at": row["terminal_at"],
                "dependency_refs": dependencies[row["id"]],
                "metadata_refs": collect_refs(parse_json(row["metadata"], {})),
                "message_count": message_counts[row["id"]],
                "event_count": event_counts[row["id"]],
                "event_kinds": sorted(event_kinds[row["id"]]),
                "attempts": attempts[row["id"]],
            })

        artifact_rows = []
        for row in connection.execute(
                "SELECT task_id,artifact_id,name,parts_or_refs,metadata,created_at "
                "FROM task_artifacts ORDER BY task_id,created_at,artifact_id"):
            refs = set(collect_refs(parse_json(row["parts_or_refs"], [])))
            refs.update(collect_refs(parse_json(row["metadata"], {})))
            artifact_rows.append({
                "task_ref": "task://%s" % row["task_id"],
                "artifact_id": row["artifact_id"],
                "name": row["name"],
                "refs": sorted(refs),
                "created_at": row["created_at"],
            })

        binding_rows = [dict(row) for row in connection.execute(
            "SELECT task_id,backend_ref,native_ref,cursor,state,revision,updated_at "
            "FROM task_bindings ORDER BY task_id,backend_ref"
        )]
        schema_version = int(connection.execute("PRAGMA user_version").fetchone()[0])
    finally:
        connection.close()

    after_hash = sha256_file(database)
    if before_hash != after_hash:
        raise ExportError("source Task Store changed during read-only export")

    os.makedirs(output, exist_ok=False)
    write_jsonl(os.path.join(output, "tasks.jsonl"), task_rows)
    write_jsonl(os.path.join(output, "artifacts.jsonl"), artifact_rows)
    write_jsonl(os.path.join(output, "bindings.jsonl"), binding_rows)
    report = {
        "status": "exported",
        "source": database,
        "source_sha256": before_hash,
        "source_unchanged": True,
        "schema_version": schema_version,
        "quick_check": "ok",
        "table_counts": counts,
        "export_counts": {
            "tasks": len(task_rows),
            "artifacts": len(artifact_rows),
            "bindings": len(binding_rows),
        },
        "excluded": [
            "task_messages.parts",
            "task_messages.metadata",
            "task_events.payload",
            "task_artifacts inline text/raw/data",
            "task_attempts.lease_hash",
            "tasks.status_message",
            "tasks.metadata prose",
        ],
    }
    with open(os.path.join(output, "REPORT.txt"), "w", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2))
        stream.write("\n")
    return report


def create_fixture(path):
    connection = sqlite3.connect(path)
    try:
        connection.executescript("""
        PRAGMA user_version=3;
        CREATE TABLE tasks(id TEXT,context_id TEXT,state TEXT,status_message TEXT,status_timestamp TEXT,
          metadata TEXT,project_ref TEXT,assigned_agent_ref TEXT,coordinator_ref TEXT,backend_ref TEXT,
          revision INTEGER,created_at TEXT,updated_at TEXT,terminal_at TEXT);
        CREATE TABLE task_messages(message_id TEXT,principal TEXT,task_id TEXT,context_id TEXT,role TEXT,
          parts TEXT,metadata TEXT,extensions TEXT,reference_task_ids TEXT,request_hash TEXT,created_at TEXT);
        CREATE TABLE task_artifacts(task_id TEXT,artifact_id TEXT,name TEXT,description TEXT,
          parts_or_refs TEXT,metadata TEXT,created_at TEXT);
        CREATE TABLE task_events(seq INTEGER,task_id TEXT,kind TEXT,payload TEXT,created_at TEXT);
        CREATE TABLE task_attempts(id TEXT,task_id TEXT,executor_ref TEXT,hand_ref TEXT,state TEXT,
          lease_hash TEXT,revision INTEGER,started_at TEXT,heartbeat_at TEXT,ended_at TEXT,outcome TEXT);
        CREATE TABLE task_dependencies(task_id TEXT,depends_on_task_id TEXT);
        CREATE TABLE task_bindings(task_id TEXT,backend_ref TEXT,native_ref TEXT,cursor TEXT,state TEXT,
          revision INTEGER,updated_at TEXT);
        """)
        secret = "SECRET-BODY-MUST-NOT-EXPORT"
        now = "2026-07-30T00:00:00Z"
        metadata = json.dumps({"extension": {
            "objective": secret,
            "projectRef": "project://one-creator",
            "goalRefs": ["goal://ship"],
        }})
        connection.execute(
            "INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("t1", "c1", "TASK_STATE_COMPLETED", secret, now, metadata,
             "project://one-creator", "agent://dev", None, None, 2, now, now, now))
        connection.execute(
            "INSERT INTO task_messages VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            ("m1", "founder", "t1", "c1", "ROLE_USER", json.dumps([{"text": secret}]),
             None, "[]", "[]", "hash", now))
        connection.execute(
            "INSERT INTO task_artifacts VALUES(?,?,?,?,?,?,?)",
            ("t1", "a1", "report", secret,
             json.dumps([{"text": secret}, {"url": "repo://one-creator/report.md"}]),
             json.dumps({"note": secret}), now))
        connection.execute(
            "INSERT INTO task_events VALUES(?,?,?,?,?)", (1, "t1", "completed", secret, now))
        connection.execute(
            "INSERT INTO task_attempts VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            ("attempt1", "t1", "agent://dev", "hand://cc-core", "closed", secret,
             1, now, now, now, "completed"))
        connection.execute("INSERT INTO task_dependencies VALUES(?,?)", ("t1", "t0"))
        connection.execute(
            "INSERT INTO task_bindings VALUES(?,?,?,?,?,?,?)",
            ("t1", "infra://hermes-kanban", "kanban://one-creator/42", "7", "bound", 1, now))
        connection.commit()
    finally:
        connection.close()


def selftest():
    with tempfile.TemporaryDirectory() as temporary:
        database = os.path.join(temporary, "tasks.db")
        output = os.path.join(temporary, "out")
        create_fixture(database)
        source_hash = sha256_file(database)
        report = export_database(database, output)
        exported = "\n".join(
            open(os.path.join(output, name), encoding="utf-8").read()
            for name in ("tasks.jsonl", "artifacts.jsonl", "bindings.jsonl", "REPORT.txt")
        )
        assert report["source_unchanged"] is True
        assert source_hash == sha256_file(database)
        assert "SECRET-BODY-MUST-NOT-EXPORT" not in exported
        assert "repo://one-creator/report.md" in exported
        assert "kanban://one-creator/42" in exported
        assert report["table_counts"]["task_messages"] == 1
        assert report["export_counts"] == {"tasks": 1, "artifacts": 1, "bindings": 1}
    print("PASS retired Task Store metadata-only read-only export")
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", default=default_database())
    parser.add_argument("--out")
    parser.add_argument("--allow-missing", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    database = os.path.abspath(os.path.expanduser(args.database))
    if not os.path.isfile(database):
        print("ABSENT %s" % database)
        return 0 if args.allow_missing else 2
    output = os.path.abspath(os.path.expanduser(args.out or default_output(database)))
    report = export_database(database, output)
    print("PASS exported %d Tasks to %s (source sha256=%s)" % (
        report["export_counts"]["tasks"], output, report["source_sha256"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())