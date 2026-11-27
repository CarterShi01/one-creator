"""Offline owner tool; never backfill affair identity during a normal request."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..application.boundary_migration import preview_boundaries, validate_boundary_manifest
from .objectdb_store import ObjectDbWorkStore


def apply_boundaries(store: ObjectDbWorkStore, manifest: dict, *, expected_digest: str) -> dict:
    with store._write() as connection:
        if connection.execute("SELECT 1 FROM work_task_lease WHERE is_open=1 LIMIT 1").fetchone():
            raise ValueError("finish or release all open leases before applying affair boundaries")
        tasks = [store._task(connection, row) for row in connection.execute("SELECT * FROM work_task ORDER BY task_id")]
        converted = validate_boundary_manifest(manifest, tasks, expected_digest)
        for task in converted:
            connection.execute(
                "UPDATE work_task SET affair_root_id=? WHERE task_id=? AND affair_root_id IS NULL",
                (int(task["affair_root_id"]), int(task["id"])),
            )
        store._validate_graph(connection)
        violations = connection.execute("PRAGMA foreign_key_check").fetchall()
        if violations:
            raise RuntimeError("foreign key violations after boundary migration")
    return {"ok": True, "tasks": len(converted), "manifest_digest": expected_digest}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--accept-digest")
    args = parser.parse_args()
    if not args.database.is_absolute() or not args.database.is_file():
        parser.error("--database must name an existing absolute database path")
    from oc_app.bootstrap.storage import storage_runtime
    store = ObjectDbWorkStore(factory=storage_runtime(args.database).relational)
    if args.accept_digest:
        if args.manifest is None:
            parser.error("--manifest is required when applying")
        result = apply_boundaries(
            store, json.loads(args.manifest.read_text(encoding="utf-8")),
            expected_digest=args.accept_digest,
        )
    else:
        result = preview_boundaries(store.list_tasks(include_archived=True))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
