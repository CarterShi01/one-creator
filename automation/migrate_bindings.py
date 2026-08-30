"""Deterministic TaskSessionBinding v1→v2 origin migration."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from hands.task_sessions.domain import TaskSessionBinding
from oc_app.platform.persistence.object_db import connect, immediate_transaction

from .domain import AutomationAttemptBinding


def migrate(*, object_db_path: str | Path | None = None, apply: bool = False) -> dict:
    with connect(object_db_path) as connection:
        binding_rows = connection.execute(
            "SELECT binding_id,doc FROM task_session_binding ORDER BY binding_id"
        ).fetchall()
        attempt_rows = connection.execute(
            "SELECT task_session_binding_id,doc FROM automation_attempt_binding "
            "WHERE task_session_binding_id IS NOT NULL"
        ).fetchall()
    attempts = {
        str(row["task_session_binding_id"]): AutomationAttemptBinding.model_validate_json(row["doc"])
        for row in attempt_rows
    }
    updates: list[tuple[TaskSessionBinding, str]] = []
    counts = {"automation": 0, "legacy_unknown": 0, "already_v2": 0}
    for row in binding_rows:
        binding = TaskSessionBinding.model_validate_json(row["doc"])
        if binding.schema_version == "oc.task-session-binding/2":
            counts["already_v2"] += 1
            continue
        attempt = attempts.get(binding.binding_id)
        origin = "automation" if attempt else "legacy_unknown"
        updated = TaskSessionBinding.model_validate(binding.model_copy(update={
            "schema_version": "oc.task-session-binding/2", "origin": origin,
            "lane_ref": attempt.lane_ref if attempt else None,
            "lane_revision": attempt.lane_revision if attempt else None,
            "revision": binding.revision + 1,
        }).model_dump())
        counts[origin] += 1
        updates.append((updated, binding.binding_id))
    if apply and updates:
        with connect(object_db_path) as connection, immediate_transaction(connection):
            for binding, binding_id in updates:
                connection.execute(
                    "UPDATE task_session_binding SET doc=? WHERE binding_id=?",
                    (binding.model_dump_json(exclude_none=True), binding_id),
                )
    return {"schema_version": "oc.task-session-binding-migration/1",
            "mode": "apply" if apply else "dry-run", "counts": counts,
            "updates": len(updates)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Migrate Task Session binding origins")
    parser.add_argument("--apply", action="store_true")
    arguments = parser.parse_args(argv)
    print(json.dumps(migrate(apply=arguments.apply), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["main", "migrate"]
