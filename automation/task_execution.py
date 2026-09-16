"""One Task's execution projection across Kanboard, Prefect and Omnigent."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from hands.control.domain import RuntimeProviderError
from hands.task_sessions import TaskSessionApplication
from oc_app.modules.work.api import WorkAPI

from .application import TaskAutomationApplication


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass(slots=True)
class TaskExecutionApplication:
    work: WorkAPI
    task_sessions: TaskSessionApplication
    automation: TaskAutomationApplication
    provider: object
    hands: object | None = None
    clock: Callable[[], str] = _now

    def task_execution(self, project: str, task_id: str, *, limit: int = 100) -> dict:
        task = self.work.get_task(project, task_id)
        observed_at = self.clock()
        bindings = self.task_sessions.list_for_authorized_task(task, limit=limit)["bindings"]
        joined = []
        provider_partial = False
        for binding in bindings:
            try:
                live = self.task_sessions.get(binding["binding_id"])
                joined.append(live)
            except RuntimeProviderError as error:
                provider_partial = True
                joined.append({
                    "binding": binding, "session": None, "usage": None,
                    "availability": error.availability,
                    "error": {"code": error.code, "message": str(error)},
                })
        attempts = self.automation.attempts_for_authorized_task(task, limit=limit)
        resources = {"availability": "unsupported", "agents": [], "hosts": []}
        if "runtime.workbench" in self.task_sessions.actor().permissions:
            try:
                resources = {
                    "availability": "available",
                    "agents": [row.as_dict() for row in self.provider.list_agents()],
                    "hosts": [row.as_dict() for row in self.provider.list_hosts()],
                }
            except RuntimeProviderError as error:
                provider_partial = True
                resources = {"availability": error.availability, "agents": [], "hosts": [],
                             "error": {"code": error.code, "message": str(error)}}
        return {
            "schema_version": "oc.task-execution/2", "observed_at": observed_at,
            "partial": provider_partial, "task": task,
            "bindings": joined, "attempts": attempts["attempts"],
            "resources": resources,
        }

    def execution_progress(self, project: str, task_id: str, *, binding_id: str | None = None,
                           after: str | None = None, limit: int = 20) -> dict:
        execution = self.task_execution(project, task_id)
        binding = self._execution_binding(execution, binding_id)
        hands = self._hands()
        return {
            "schema_version": "oc.execution-progress/1",
            "execution": self._execution_context(execution, binding),
            "progress": hands.session_progress(
                str(binding["provider_session_ref"]), after=after, limit=limit,
            ),
        }

    def pending_questions(self, project: str, task_id: str, *, binding_id: str | None = None) -> dict:
        execution = self.task_execution(project, task_id)
        binding = self._execution_binding(execution, binding_id)
        return {
            "schema_version": "oc.execution-questions/1",
            "execution": self._execution_context(execution, binding),
            "questions": self._hands().pending_elicitations(str(binding["provider_session_ref"])),
        }

    def send_execution_command(self, project: str, task_id: str, message: str, *,
                               idempotency_key: str, binding_id: str | None = None,
                               expected_control_revision: int | None = None,
                               interrupt: bool = False) -> dict:
        execution = self.task_execution(project, task_id)
        binding = self._execution_binding(execution, binding_id)
        takeover = self._take_over_if_automatic(execution, expected_control_revision)
        sent = self._hands().send_session_message(
            str(binding["provider_session_ref"]), message,
            idempotency_key=self._delivery_key(project, task_id, idempotency_key),
            interrupt=interrupt,
        )
        return {"schema_version": "oc.execution-command/1",
                "execution": self._execution_context(execution, binding),
                "takeover": takeover, "command": sent}

    def answer_execution_question(self, project: str, task_id: str, elicitation_ref: str, *,
                                  action: str, content: dict | None = None,
                                  binding_id: str | None = None,
                                  expected_control_revision: int | None = None) -> dict:
        execution = self.task_execution(project, task_id)
        binding = self._execution_binding(execution, binding_id)
        takeover = self._take_over_if_automatic(execution, expected_control_revision)
        answered = self._hands().answer_elicitation(
            str(binding["provider_session_ref"]), elicitation_ref,
            action=action, content=content,
        )
        return {"schema_version": "oc.execution-command/1",
                "execution": self._execution_context(execution, binding),
                "takeover": takeover, "command": answered}

    def stop_execution(self, project: str, task_id: str, *, binding_id: str | None = None,
                       expected_control_revision: int | None = None,
                       reason: str = "Stopped by operator") -> dict:
        execution = self.task_execution(project, task_id)
        binding = self._execution_binding(execution, binding_id)
        attempts = execution.get("attempts") or []
        attempt = attempts[0] if attempts else None
        if isinstance(attempt, dict) and attempt.get("control_mode") == "automation_control":
            if expected_control_revision is None:
                raise ValueError("automatic execution stop requires expected_control_revision")
            stopped = self.automation.stop(
                str(attempt["attempt_id"]), int(expected_control_revision), reason=reason,
            )
        elif isinstance(attempt, dict) and attempt.get("control_mode") != "human_control":
            raise RuntimeError("execution control transition is in progress")
        else:
            stopped = None
        session = self._hands().stop_session(str(binding["provider_session_ref"]))
        return {"schema_version": "oc.execution-stop/1",
                "execution": self._execution_context(execution, binding),
                "automation": stopped, "session": session}

    @staticmethod
    def _delivery_key(project: str, task_id: str, idempotency_key: str) -> str:
        key = str(idempotency_key or "").strip()
        if not key or len(key) > 256:
            raise ValueError("idempotency_key is required")
        return hashlib.sha256(f"execution-command/1:{project}:{task_id}:{key}".encode()).hexdigest()

    def _hands(self):
        if self.hands is None:
            raise RuntimeError("execution Session control is unavailable")
        return self.hands

    @staticmethod
    def _execution_binding(execution: dict, requested: str | None) -> dict:
        bindings = [row.get("binding") for row in execution.get("bindings", [])
                    if isinstance(row, dict) and isinstance(row.get("binding"), dict)]
        if requested:
            selected = next((row for row in bindings if row.get("binding_id") == requested), None)
        else:
            selected = next((row for row in bindings if row.get("released_at") is None), None)
        if not isinstance(selected, dict):
            raise KeyError(requested or "active execution binding")
        return selected

    @staticmethod
    def _execution_context(execution: dict, binding: dict) -> dict:
        task = execution.get("task") or {}
        return {"project": task.get("project"), "task_id": task.get("id"),
                "binding_id": binding.get("binding_id"),
                "session_ref": binding.get("provider_session_ref"),
                "origin": binding.get("origin")}

    def _take_over_if_automatic(self, execution: dict,
                                expected_control_revision: int | None) -> dict | None:
        attempts = execution.get("attempts") or []
        attempt = attempts[0] if attempts else None
        if not isinstance(attempt, dict):
            return None
        mode = attempt.get("control_mode")
        if mode == "human_control":
            return {"changed": False, "attempt": attempt}
        if mode != "automation_control":
            raise RuntimeError("execution control transition is in progress")
        if expected_control_revision is None:
            raise ValueError("automatic execution command requires expected_control_revision")
        return {"changed": True, **self.automation.request_takeover(
            str(attempt["attempt_id"]), int(expected_control_revision),
        )}


__all__ = ["TaskExecutionApplication"]
