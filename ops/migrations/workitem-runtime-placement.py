#!/usr/bin/env python3
"""Report/apply the one-time WorkItem Runtime placement migration."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

import yaml

from oc_app.modules.workitem.adapters.objectdb_repository import ObjectDbWorkItemRepository
from oc_app.modules.workitem.application.runtime_policy_migration import (
    PlacementTarget,
    migrate_execution_policy,
)


def _write_private(path: Path, value: object) -> None:
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    descriptor, temporary = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent,
    )
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb", closefd=True) as stream:
            descriptor = -1
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        os.chmod(path, 0o600)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        if os.path.exists(temporary):
            os.unlink(temporary)


def _mapping(path: Path) -> tuple[dict[str, PlacementTarget], str]:
    raw_bytes = path.read_bytes()
    raw = yaml.safe_load(raw_bytes) or {}
    if not isinstance(raw, dict) or raw.get("schema") != "oc.runtime-placement-map/1":
        raise ValueError("mapping schema must be oc.runtime-placement-map/1")
    hands = raw.get("hands")
    if not isinstance(hands, dict):
        raise ValueError("mapping hands must be an object")
    result: dict[str, PlacementTarget] = {}
    for ref, value in hands.items():
        if not isinstance(ref, str) or not ref.startswith("hand://") or not isinstance(value, dict):
            raise ValueError("mapping contains an invalid Hand entry")
        executors = value.get("executor_kinds")
        hosts = value.get("runtime_host_refs") or []
        if not isinstance(executors, list) or not all(isinstance(item, str) for item in executors):
            raise ValueError(f"{ref}: executor_kinds must be a list")
        if not isinstance(hosts, list) or not all(isinstance(item, str) for item in hosts):
            raise ValueError(f"{ref}: runtime_host_refs must be a list")
        result[ref] = PlacementTarget(tuple(executors), tuple(hosts))
    return result, hashlib.sha256(raw_bytes).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mapping", type=Path, required=True)
    parser.add_argument("--database", type=Path)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--rollback-output", type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--confirm", default="")
    args = parser.parse_args()
    if args.apply and (
        args.confirm != "MIGRATE-WORKITEM-RUNTIME-PLACEMENT" or args.rollback_output is None
    ):
        parser.error("--apply requires --rollback-output and exact --confirm")

    mapping, mapping_digest = _mapping(args.mapping.resolve())
    repository = ObjectDbWorkItemRepository(args.database.resolve() if args.database else None)
    items = repository.items()
    stamp = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    rows: list[dict] = []
    rollback: list[dict] = []
    candidates = []
    for item in items:
        result = migrate_execution_policy(item.execution_policy, mapping)
        rows.append({
            "workitem_ref": item.ref,
            "revision": item.revision,
            "state": result.state,
            "unmapped_hand_refs": list(result.unmapped_hand_refs),
            "conflicts": list(result.conflicts),
            "before": item.execution_policy.model_dump(mode="json"),
            "after": result.policy.model_dump(mode="json"),
        })
        if result.state == "migratable":
            rollback.append(item.model_dump(mode="json"))
            candidates.append((item, result.policy))

    counts = {state: sum(row["state"] == state for row in rows)
              for state in ("migratable", "already_new", "unmapped", "conflict")}
    report = {
        "schema": "oc.runtime-placement-migration-report/1",
        "generated_at": stamp,
        "mapping_sha256": mapping_digest,
        "database": str(args.database.resolve()) if args.database else "storage://oc.object-db",
        "applied": False,
        "counts": counts,
        "items": rows,
    }
    if args.apply and (counts["unmapped"] or counts["conflict"]):
        _write_private(args.report, report)
        print("ERROR: migration has unmapped/conflicting WorkItems; report written", file=sys.stderr)
        return 1

    if args.apply:
        _write_private(args.rollback_output, {
            "schema": "oc.workitem-runtime-placement-rollback/1",
            "created_at": stamp,
            "mapping_sha256": mapping_digest,
            "items": rollback,
        })
        updates = []
        for item, policy in candidates:
            updates.append((item.model_copy(update={
                "execution_policy": policy,
                "revision": item.revision + 1,
                "updated_at": stamp,
            }), item.revision))
        repository.put_many(updates)
        report["applied"] = True
        report["applied_count"] = len(candidates)
    _write_private(args.report, report)
    print(json.dumps({"counts": counts, "applied": report["applied"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
