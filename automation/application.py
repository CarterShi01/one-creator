"""Framework-neutral orchestration of one automatic Kanboard Task attempt."""

from __future__ import annotations

import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone

from hands.task_sessions import TaskSessionApplication
from oc_app.modules.work.api import WorkAPI

from .domain import AutomationAttemptBinding
from .repository import AutomationAttemptRepository


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass(slots=True)
class TaskAutomationApplication:
    """Coordinates references; Kanboard, Omnigent and Prefect retain state."""

    work: WorkAPI
    task_sessions: TaskSessionApplication
    repository: AutomationAttemptRepository
    clock: Callable[[], str] = _now
    placement: Callable[[dict], dict] | None = None

    def begin(self, project: str, task_id: str, task_revision: str, *,
              flow_run_ref: str, idempotency_key: str) -> dict:
        task = self.work.get_task(project, task_id)
        mode = (task.get("execution") or {}).get("mode")
        if mode != "automatic":
            return {"signal": "skipped", "reason": "task is not automatic", "task": task}
        if task.get("status") in {"done", "archived"}:
            return {"signal": "skipped", "reason": "task is terminal", "task": task}
        existing = self.repository.by_key(str(idempotency_key))
        if existing is not None:
            if existing.prefect_flow_run_ref != str(flow_run_ref):
                return {"signal": "deduped", "reason": "another Prefect run owns this attempt",
                        "attempt": existing.model_dump(mode="json"), "task": task}
            if task.get("status") not in {"running", "blocked"}:
                return {"signal": "stale", "reason": "attempt Task state changed",
                        "attempt": existing.model_dump(mode="json"), "task": task}
            if existing.task_session_binding_id:
                joined = self.task_sessions.get(existing.task_session_binding_id)
                return {
                    "signal": "running", "task": task,
                    "attempt": existing.model_dump(mode="json"),
                    "binding": joined["binding"], "session": joined["session"],
                }
        if existing is None and task.get("status") not in {"ready", "running"}:
            return {"signal": "skipped", "reason": "task is not ready", "task": task}
        if task.get("status") == "ready" and str(task.get("revision")) != str(task_revision):
            return {"signal": "stale", "reason": "task revision changed", "task": task}

        now = self.clock()
        attempt = existing or self.repository.reserve(AutomationAttemptBinding(
            attempt_id=f"pat_{secrets.token_hex(16)}", project=str(project),
            task_id=str(task["id"]), task_revision=str(task_revision),
            prefect_flow_run_ref=str(flow_run_ref), idempotency_key=str(idempotency_key),
            created_at=now, updated_at=now,
        ))
        if attempt.prefect_flow_run_ref != str(flow_run_ref):
            return {"signal": "deduped", "reason": "another Prefect run owns this attempt",
                    "attempt": attempt.model_dump(mode="json"), "task": task}

        if task.get("status") == "ready":
            moved = self.work.move_task(
                project, str(task["id"]), "running", expected_revision=str(task["revision"])
            )
            task = moved["task"]
        placement = self.placement(task) if self.placement is not None else {}
        unknown = set(placement) - {"provider_host_ref", "workspace"}
        if unknown:
            raise ValueError("automation placement returned unknown fields")
        started = self.task_sessions.start(
            project, str(task["id"]), f"automation:{idempotency_key}", **placement,
        )
        binding = started["binding"]
        attempt = self.repository.bind_session(
            attempt, str(binding["binding_id"]), self.clock()
        )
        return {
            "signal": "running", "task": task,
            "attempt": attempt.model_dump(mode="json"),
            "binding": binding, "session": started.get("session"),
        }

    def observe(self, attempt_id: str) -> dict:
        attempt = self._attempt(attempt_id)
        if not attempt.task_session_binding_id:
            raise RuntimeError("automation attempt has no Session binding")
        joined = self.task_sessions.get(attempt.task_session_binding_id)
        session = joined["session"]
        status = str(session.get("status") or "unknown").lower()
        if int(session.get("pending_elicitations") or 0) > 0:
            signal = "waiting_human"
        elif status in {"failed", "cancelled", "canceled", "error"}:
            signal = "failed"
        elif status == "idle":
            # A freshly queued Omnigent turn can briefly still read ``idle``.
            # Require upstream model-usage evidence before treating that state
            # as completion; transcript content deliberately stays upstream.
            usage = joined.get("usage") if isinstance(joined.get("usage"), dict) else {}
            completed_turn = any(
                int(usage.get(field) or 0) > 0
                for field in ("output_tokens", "total_tokens")
            ) or float(usage.get("total_cost_usd") or 0) > 0
            signal = "done" if completed_turn else "running"
        else:
            signal = "running"
        return {
            "signal": signal,
            "attempt": attempt.model_dump(mode="json"),
            "binding": joined["binding"],
            "session": session,
            "usage": joined.get("usage"),
        }

    def block(self, attempt_id: str, reason: str) -> dict:
        attempt = self._attempt(attempt_id)
        task = self.work.get_task(attempt.project, attempt.task_id)
        if task.get("status") not in {"done", "archived", "blocked"}:
            task = self.work.move_task(
                attempt.project, attempt.task_id, "blocked",
                expected_revision=str(task.get("revision")),
            )["task"]
            self.work.add_comment(
                attempt.project, attempt.task_id,
                f"Automation paused: {str(reason)[:500]}\n"
                f"Prefect run: {attempt.prefect_flow_run_ref}\n"
                f"Session binding: {attempt.task_session_binding_id}",
            )
        return {"signal": "blocked", "task": task,
                "attempt": attempt.model_dump(mode="json")}

    def resume(self, attempt_id: str) -> dict:
        attempt = self._attempt(attempt_id)
        observed = self.observe(attempt_id)
        if observed["signal"] == "waiting_human":
            return observed
        task = self.work.get_task(attempt.project, attempt.task_id)
        if task.get("status") == "blocked":
            task = self.work.move_task(
                attempt.project, attempt.task_id, "todo",
                expected_revision=str(task.get("revision")),
            )["task"]
            task = self.work.get_task(attempt.project, attempt.task_id)
            if task.get("status") != "ready":
                return {**observed, "signal": "stale", "reason": "dependencies changed"}
            task = self.work.move_task(
                attempt.project, attempt.task_id, "running",
                expected_revision=str(task.get("revision")),
            )["task"]
        return {**observed, "task": task}

    def complete(self, attempt_id: str) -> dict:
        attempt = self._attempt(attempt_id)
        task = self.work.get_task(attempt.project, attempt.task_id)
        if task.get("status") not in {"done", "archived"}:
            task = self.work.move_task(
                attempt.project, attempt.task_id, "done",
                expected_revision=str(task.get("revision")),
            )["task"]
            self.work.add_comment(
                attempt.project, attempt.task_id,
                f"Automatic Hand turn completed.\n"
                f"Prefect run: {attempt.prefect_flow_run_ref}\n"
                f"Session binding: {attempt.task_session_binding_id}",
            )
        return {"signal": "done", "task": task,
                "attempt": attempt.model_dump(mode="json")}

    def attempts(self, project: str, task_id: str, *, limit: int = 100) -> dict:
        # Authorize and validate against the Kanboard authority first.
        task = self.work.get_task(project, task_id)
        rows = self.repository.list(project, str(task["id"]), limit=limit)
        return {"project": project, "task_id": str(task["id"]), "count": len(rows),
                "attempts": [row.model_dump(mode="json") for row in rows]}

    def _attempt(self, attempt_id: str) -> AutomationAttemptBinding:
        selected = self.repository.get(str(attempt_id))
        if selected is None:
            raise KeyError(attempt_id)
        return selected


__all__ = ["TaskAutomationApplication"]
