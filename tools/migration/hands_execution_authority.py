#!/usr/bin/env python3
"""Auditable W4 migration from legacy runtime tables to Hands/Execution tables."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import sys


TABLES = {
    "runtime_session_binding": ("hand_session_binding", ("owner_ref", "binding_id")),
    "runtime_session_intent": ("hand_session_intent", ("owner_ref", "idempotency_key")),
    "runtime_host_link": (
        "hand_host_link", ("owner_ref", "provider", "provider_host_ref"),
    ),
    "runtime_session_orchestration": (
        "execution_orchestration", ("owner_ref", "orchestration_id"),
    ),
}


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _exists(db: sqlite3.Connection, table: str) -> bool:
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,),
    ).fetchone() is not None


def _rows(db: sqlite3.Connection, table: str, keys: tuple[str, ...]) -> dict[tuple, str]:
    if not _exists(db, table):
        return {}
    selected = ",".join((*keys, "doc"))
    result = {}
    for row in db.execute(f"SELECT {selected} FROM {table}").fetchall():
        document = json.loads(row[-1])
        canonical = json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        result[tuple(row[:-1])] = hashlib.sha256(canonical.encode()).hexdigest()
    return result


def _receipt(db_path: Path, action: str, payload: dict) -> Path:
    directory = db_path.parent / "migration-receipts" / "w4-hands-execution"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{_stamp()}-{action}.json"
    document = {
        "schema": "oc.vertical-migration-receipt/1", "wave": "W4",
        "action": action, "database": str(db_path),
        "observed_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        **payload,
    }
    path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def _inventory(db: sqlite3.Connection) -> list[dict]:
    values = []
    for source, (target, keys) in TABLES.items():
        before, after = _rows(db, source, keys), _rows(db, target, keys)
        values.append({
            "source": source, "target": target,
            "source_exists": _exists(db, source), "target_exists": _exists(db, target),
            "source_rows": len(before), "target_rows": len(after),
            "matching_documents": sum(before.get(key) == digest for key, digest in after.items()),
        })
    return values


def plan(db_path: Path) -> dict:
    with sqlite3.connect(db_path) as db:
        tables = _inventory(db)
    return {"safe_to_copy": all(row["target_exists"] for row in tables), "tables": tables}


def backup(db_path: Path) -> dict:
    destination = db_path.with_name(f"{db_path.name}.vertical-w4-{_stamp()}.bak")
    shutil.copy2(db_path, destination)
    digest = hashlib.sha256(destination.read_bytes()).hexdigest()
    return {"backup_id": destination.name, "backup_path": str(destination), "sha256": digest}


def copy(db_path: Path) -> dict:
    copied = []
    with sqlite3.connect(db_path) as db:
        db.execute("BEGIN IMMEDIATE")
        try:
            for source, (target, _keys) in TABLES.items():
                if not _exists(db, source):
                    copied.append({"source": source, "target": target, "rows": 0, "status": "absent"})
                    continue
                if not _exists(db, target):
                    raise RuntimeError(f"target table is missing: {target}")
                source_columns = [row[1] for row in db.execute(f"PRAGMA table_info({source})")]
                target_columns = {row[1] for row in db.execute(f"PRAGMA table_info({target})")}
                columns = [name for name in source_columns if name in target_columns]
                names = ",".join(columns)
                before = db.total_changes
                db.execute(f"INSERT OR IGNORE INTO {target} ({names}) SELECT {names} FROM {source}")
                copied.append({
                    "source": source, "target": target,
                    "rows": db.total_changes - before, "status": "copied",
                })
            db.commit()
        except Exception:
            db.rollback()
            raise
    return {"tables": copied}


def verify(db_path: Path) -> dict:
    checks, ok = [], True
    with sqlite3.connect(db_path) as db:
        for source, (target, keys) in TABLES.items():
            before, after = _rows(db, source, keys), _rows(db, target, keys)
            absent = not _exists(db, source)
            valid = absent or before == after
            ok = ok and valid
            checks.append({
                "source": source, "target": target, "source_absent": absent,
                "row_count_equal": len(before) == len(after),
                "primary_keys_equal": set(before) == set(after),
                "canonical_hashes_equal": before == after, "ok": valid,
            })
    return {"ok": ok, "checks": checks}


def cutover(db_path: Path) -> dict:
    result = verify(db_path)
    if not result["ok"]:
        raise RuntimeError("verification failed; refusing cutover")
    with sqlite3.connect(db_path) as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS architecture_migration ("
            "migration_id TEXT PRIMARY KEY, state TEXT NOT NULL, updated_at TEXT NOT NULL)"
        )
        existing = db.execute(
            "SELECT state FROM architecture_migration WHERE migration_id='W4-hands-execution'"
        ).fetchone()
        if existing and existing[0] == "cutover":
            raise RuntimeError("W4 cutover has already been recorded")
        for source in TABLES:
            if _exists(db, source):
                db.execute(
                    f"CREATE TRIGGER IF NOT EXISTS ro_{source}_insert BEFORE INSERT ON {source} "
                    "BEGIN SELECT RAISE(ABORT, 'legacy W4 table is read-only'); END"
                )
                db.execute(
                    f"CREATE TRIGGER IF NOT EXISTS ro_{source}_update BEFORE UPDATE ON {source} "
                    "BEGIN SELECT RAISE(ABORT, 'legacy W4 table is read-only'); END"
                )
                db.execute(
                    f"CREATE TRIGGER IF NOT EXISTS ro_{source}_delete BEFORE DELETE ON {source} "
                    "BEGIN SELECT RAISE(ABORT, 'legacy W4 table is read-only'); END"
                )
        db.execute(
            "INSERT OR REPLACE INTO architecture_migration VALUES(?,?,?)",
            ("W4-hands-execution", "cutover", _stamp()),
        )
        db.commit()
    return {"state": "cutover", "legacy_tables": "read-only"}


def rollback(db_path: Path) -> dict:
    result = verify(db_path)
    if not result["ok"]:
        raise RuntimeError("target has diverged; automatic rollback is unsafe")
    with sqlite3.connect(db_path) as db:
        for source in TABLES:
            for action in ("insert", "update", "delete"):
                db.execute(f"DROP TRIGGER IF EXISTS ro_{source}_{action}")
        db.execute(
            "UPDATE architecture_migration SET state='rolled-back',updated_at=? "
            "WHERE migration_id='W4-hands-execution'", (_stamp(),),
        )
        db.commit()
    return {"state": "rolled-back", "code_rollback_required": True}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("database", type=Path)
    action = parser.add_mutually_exclusive_group(required=True)
    for name in ("plan", "backup", "copy", "verify", "cutover", "rollback"):
        action.add_argument(f"--{name}", action="store_true")
    args = parser.parse_args()
    db_path = args.database.expanduser().resolve()
    selected = next(name for name in ("plan", "backup", "copy", "verify", "cutover", "rollback") if getattr(args, name))
    value = globals()[selected](db_path)
    receipt = _receipt(db_path, selected, value)
    print(json.dumps({**value, "receipt": str(receipt)}, ensure_ascii=False, indent=2))
    return 0 if value.get("ok", True) else 1


if __name__ == "__main__":
    sys.exit(main())
