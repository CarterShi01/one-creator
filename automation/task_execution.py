"""One Task's execution projection across Kanboard, Prefect and Omnigent."""

from __future__ import annotations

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


__all__ = ["TaskExecutionApplication"]
