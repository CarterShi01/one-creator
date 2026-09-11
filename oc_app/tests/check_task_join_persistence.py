"""SQLite checks for the two new reference-only join repositories."""

from __future__ import annotations

import tempfile
from pathlib import Path

from automation.domain import AutomationAttemptBinding
from automation.repository import AutomationAttemptRepository
from hands.task_sessions.domain import TaskSessionBinding
from hands.task_sessions.repository import TaskSessionRepository
from oc_app.bootstrap.storage import storage_runtime


NOW = "2026-08-30T00:00:00Z"


def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-task-joins-") as directory:
        path = Path(directory) / "object.db"
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(path).initialize()
        with storage_runtime(path).relational.transaction() as connection:
            connection.execute(
                "INSERT INTO project(slug,owner_ref,status,exposure,revision,created_at,updated_at,doc) "
                "VALUES(?,?,?,?,?,?,?,?)",
                ("demo", "principal://founder", "active", "private", 1, NOW, NOW, "{}"),
            )

        sessions = TaskSessionRepository(path)
        binding = TaskSessionBinding(
            binding_id="tsb_00000000000000000000000000000001", project="demo", task_id="2", provider="omnigent",
            provider_session_ref="session-test", provider_agent_ref="agent-test",
            idempotency_key="task-start", created_by="automation://prefect", created_at=NOW,
        )
        sessions.put(binding)
        assert sessions.by_key("demo", "2", "task-start") == binding
        assert sessions.by_session("omnigent", "session-test") == binding
        assert sessions.list("demo", "2") == [binding]

        attempts = AutomationAttemptRepository(path)
        attempt = AutomationAttemptBinding(
            attempt_id="pat_00000000000000000000000000000001", project="demo", task_id="2", task_revision="7",
            prefect_flow_run_ref="flow-test", idempotency_key="attempt-test",
            created_at=NOW, updated_at=NOW,
        )
        assert attempts.reserve(attempt) == attempt
        assert attempts.reserve(attempt) == attempt
        joined = attempts.bind_session(attempt, binding.binding_id, NOW)
        assert joined.task_session_binding_id == binding.binding_id
        assert attempts.by_flow_run("flow-test") == joined
        assert attempts.list("demo", "2") == [joined]
        takeover = attempts.update_control(
            joined, mode="takeover_requested", expected_revision=1, updated_at=NOW,
        )
        assert takeover.control_revision == 2
        human = attempts.update_control(
            takeover, mode="human_control", expected_revision=2, updated_at=NOW,
        )
        assert human.control_mode == "human_control"
        blocked = attempts.update_outcome(
            human.attempt_id, outcome="blocked", reason="needs evidence",
            updated_at=NOW,
        )
        assert blocked.outcome == "blocked" and blocked.control_mode == "human_control"
        assert attempts.get(blocked.attempt_id).outcome_reason == "needs evidence"

        legacy = AutomationAttemptBinding.model_validate({
            **attempt.model_dump(),
            "schema_version": "oc.automation-attempt-binding/4",
        })
        assert legacy.outcome == "active"

        released = sessions.release(binding, "2026-08-30T01:00:00Z")
        assert released.released_at is not None
        assert sessions.list("demo", "2") == []
        assert sessions.list("demo", "2", include_released=True) == [released]

        rebound = binding.model_copy(update={
            "binding_id": "tsb_00000000000000000000000000000002",
            "task_id": "3", "idempotency_key": "reattach",
            "origin": "manual_attached",
        })
        sessions.put(rebound)
        assert sessions.by_session("omnigent", "session-test") == rebound


def main() -> int:
    check()
    print("Task joins: Session and Prefect reference persistence pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
