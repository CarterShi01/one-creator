#!/usr/bin/env python3
"""Inventory legacy WorkItem state before the destructive fresh cut.

This tool is deliberately read-only. It produces the immutable deletion manifest
required by P13; deletion is a separate, explicitly confirmed operation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import stat
import tempfile
from datetime import datetime, timezone
from pathlib import Path


SCHEMA = 1
RUNTIME_TABLES = ("work_lease", "run_event", "runner_execution")


class InventoryError(RuntimeError):
    pass


def _sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _tables(connection):
    return {row[0] for row in connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}


def _columns(connection, table):
    return {row[1] for row in connection.execute("PRAGMA table_info(%s)" % table)}


def _count(connection, table, where="", params=()):
    if table not in _tables(connection):
        return 0
    sql = "SELECT COUNT(*) FROM %s" % table
    if where:
        sql += " WHERE " + where
    return int(connection.execute(sql, params).fetchone()[0])


def _work_unit_ref(document):
    context = document.get("context") or {}
    rows = [row for row in context.get("sources") or []
            if isinstance(row, dict) and row.get("id") == "work-unit"
            and row.get("kind") == "work-unit" and row.get("required") is True
            and not row.get("disabled") and row.get("ref")]
    return str(rows[0]["ref"]) if len(rows) == 1 else None


def _matching_paths(root, unit_ref):
    if not root or not unit_ref:
        return []
    unit = unit_ref.rsplit("/", 1)[-1]
    matches = []
    for current, directories, _files in os.walk(root):
        if os.path.basename(current) == unit:
            matches.append(os.path.realpath(current))
            directories[:] = []
    return sorted(set(matches))


def inventory_database(database, storage_root=None):
    database = Path(database).expanduser().resolve()
    if not database.is_file() or database.is_symlink():
        raise InventoryError("legacy database is missing or unsafe: %s" % database)
    uri = "file:%s?mode=ro" % database.as_posix()
    with sqlite3.connect(uri, uri=True) as connection:
        connection.row_factory = sqlite3.Row
        if str(connection.execute("PRAGMA integrity_check").fetchone()[0]) != "ok":
            raise InventoryError("legacy database integrity check failed")
        tables = _tables(connection)
        if "workitem" not in tables:
            raise InventoryError("legacy database has no workitem table")
        rows = connection.execute(
            "SELECT ref, revision, doc FROM workitem ORDER BY ref").fetchall()
        items = []
        for row in rows:
            try:
                document = json.loads(row["doc"])
            except (TypeError, json.JSONDecodeError) as error:
                raise InventoryError("invalid WorkItem document: %s" % row["ref"]) from error
            runtime = document.get("runtime") or {}
            board_ref = str(runtime.get("board_ref") or "")
            board = board_ref.removeprefix("kanban://") if board_ref else ""
            ref = str(row["ref"])
            unit_ref = _work_unit_ref(document)
            related = {}
            for table in RUNTIME_TABLES:
                columns = _columns(connection, table) if table in tables else set()
                related[table] = (_count(connection, table, "board=?", (board,))
                                  if board and "board" in columns else 0)
            related["sessions"] = (_count(connection, "session", "doc LIKE ?", ("%%%s%%" % ref,))
                                   if "session" in tables else 0)
            record_columns = _columns(connection, "record") if "record" in tables else set()
            related["records"] = (_count(connection, "record", "target_ref=?", (ref,))
                                  if "target_ref" in record_columns else 0)
            export_columns = _columns(connection, "export_state") if "export_state" in tables else set()
            related["exports"] = (_count(connection, "export_state", "ref=?", (ref,))
                                  if "ref" in export_columns else 0)
            items.append({
                "ref": ref,
                "revision": int(row["revision"]),
                "work_unit_ref": unit_ref,
                "work_unit_paths": _matching_paths(storage_root, unit_ref),
                "board_ref": board_ref or None,
                "root_card_ref": runtime.get("root_card_ref"),
                "related": related,
            })
        return {
            "path": str(database),
            "bytes": database.stat().st_size,
            "sha256": _sha256(database),
            "sqlite_user_version": int(connection.execute("PRAGMA user_version").fetchone()[0]),
            "table_counts": {table: _count(connection, table) for table in sorted(tables)
                             if not table.startswith("sqlite_")},
            "workitems": items,
        }


def build_manifest(databases, storage_root=None):
    sources = [inventory_database(path, storage_root) for path in databases]
    return {
        "schema": SCHEMA,
        "kind": "workitem-destructive-fresh-cut-deletion-manifest",
        "created_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "mode": "dry-run",
        "requires_human_confirmation": True,
        "sources": sources,
        "summary": {
            "databases": len(sources),
            "workitems": sum(len(source["workitems"]) for source in sources),
            "unresolved_work_units": sum(
                1 for source in sources for item in source["workitems"]
                if item["work_unit_ref"] and not item["work_unit_paths"]),
        },
    }


def write_manifest(document, output):
    output = Path(output).expanduser().resolve()
    if output.exists():
        raise InventoryError("manifest destination already exists")
    output.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    output.write_text(payload, encoding="utf-8")
    output.chmod(stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
    return {"path": str(output), "sha256": _sha256(output)}


def _selftest():
    with tempfile.TemporaryDirectory() as temporary:
        database = Path(temporary, "legacy.db")
        with sqlite3.connect(database) as connection:
            connection.executescript("""
                CREATE TABLE workitem(ref TEXT PRIMARY KEY, revision INTEGER, doc TEXT);
                CREATE TABLE work_lease(board TEXT, card_id TEXT);
                CREATE TABLE run_event(board TEXT, card_id TEXT);
                CREATE TABLE runner_execution(board TEXT, card_id TEXT);
                CREATE TABLE session(id TEXT, doc TEXT);
                CREATE TABLE record(id TEXT, target_ref TEXT);
                CREATE TABLE export_state(entity TEXT, ref TEXT);
            """)
            document = {"context": {"sources": [{"id": "work-unit", "kind": "work-unit",
                        "ref": "work://demo/wi_demo-cut", "required": True}]},
                        "runtime": {"board_ref": "kanban://demo/wi_demo-cut",
                                    "root_card_ref": "kanban://demo/wi_demo-cut/t_root"}}
            connection.execute("INSERT INTO workitem VALUES(?,?,?)",
                               ("workitem://demo/wi_demo", 4, json.dumps(document)))
            connection.execute("INSERT INTO work_lease VALUES(?,?)", ("demo/wi_demo-cut", "t_root"))
        unit = Path(temporary, "work", "demo", "wi_demo-cut")
        unit.mkdir(parents=True)
        manifest = build_manifest([database], Path(temporary, "work"))
        item = manifest["sources"][0]["workitems"][0]
        assert item["revision"] == 4 and item["related"]["work_lease"] == 1
        assert item["work_unit_paths"] == [str(unit.resolve())]
        output = Path(temporary, "manifest.json")
        write_manifest(manifest, output)
        assert output.exists() and not os.access(output, os.W_OK)
    print("PASS WorkItem fresh-cut inventory is complete, immutable, and read-only")


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", action="append", default=[])
    parser.add_argument("--storage-root")
    parser.add_argument("--output")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv)
    if args.selftest:
        _selftest()
        return 0
    if not args.db or not args.output:
        parser.error("--db and --output are required")
    result = write_manifest(build_manifest(args.db, args.storage_root), args.output)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
