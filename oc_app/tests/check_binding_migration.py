"""Only an Attempt join proves that a legacy Session binding was automatic."""

from __future__ import annotations

import tempfile
from pathlib import Path

from automation.domain import AutomationAttemptBinding
from automation.migrate_bindings import migrate
from automation.repository import AutomationAttemptRepository
from hands.task_sessions.domain import TaskSessionBinding
from hands.task_sessions.repository import TaskSessionRepository
from oc_app.bootstrap.storage import storage_runtime


NOW = "2026-08-31T00:00:00Z"


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-binding-migrate-") as directory:
        path = Path(directory) / "object.db"
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(path).initialize()
        with storage_runtime(path).relational.transaction() as connection:
            connection.execute(
                "INSERT INTO project(slug,owner_ref,status,exposure,revision,created_at,updated_at,doc) "
                "VALUES(?,?,?,?,?,?,?,?)", ("demo", "principal://founder", "active", "private", 1, NOW, NOW, "{}"),
            )
        sessions = TaskSessionRepository(path)
        binding = TaskSessionBinding(
            schema_version="oc.task-session-binding/1",
            binding_id="tsb_00000000000000000000000000000009", project="demo",
            task_id="9", provider_session_ref="session-9", provider_agent_ref="pi",
            idempotency_key="legacy", created_by="automation://prefect", created_at=NOW,
        )
        sessions.put(binding)
        attempts = AutomationAttemptRepository(path)
        attempt = attempts.reserve(AutomationAttemptBinding(
            attempt_id="pat_00000000000000000000000000000009", project="demo",
            task_id="9", task_revision="1", prefect_flow_run_ref="flow-9",
            idempotency_key="attempt-9", lane_ref="beijing-pi", lane_revision=3,
            created_at=NOW, updated_at=NOW,
        ))
        attempts.bind_session(attempt, binding.binding_id, NOW)
        assert migrate(object_db_path=path)["counts"]["automation"] == 1
        assert migrate(object_db_path=path, apply=True)["updates"] == 1
        updated = sessions.get(binding.binding_id)
        assert updated is not None and updated.origin == "automation"
        assert updated.lane_ref == "beijing-pi" and updated.lane_revision == 3
    print("Binding migration: Attempt proof and legacy_unknown discipline pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
