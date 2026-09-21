"""One Task's execution projection across Kanboard, Prefect and Omnigent."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from hands.control.domain import RuntimeProviderError
from hands.task_sessions import TaskSessionApplication
from oc_app.modules.work.api import WorkAPI
from oc_app.platform.invocation.permissions import require_permission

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
    runtime_center: object | None = None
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
        takeover = self._require_manual_control(execution, expected_control_revision)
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
        answered = self._hands().answer_elicitation(
            str(binding["provider_session_ref"]), elicitation_ref,
            action=action, content=content,
        )
        return {"schema_version": "oc.execution-command/1",
                "execution": self._execution_context(execution, binding),
                "takeover": None, "command": answered,
                "next": "re-read execution state; automatic recovery may still be pending"}

    def stop_execution(self, project: str, task_id: str, *, binding_id: str | None = None,
                       expected_control_revision: int | None = None,
                       reason: str = "Stopped by operator") -> dict:
        execution = self.task_execution(project, task_id)
        binding = self._execution_binding(execution, binding_id)
        attempts = execution.get("attempts") or []
        attempt = attempts[0] if attempts else None
        if isinstance(attempt, dict):
            if expected_control_revision is None:
                raise ValueError("automatic execution stop requires expected_control_revision")
            stopped = self.automation.stop(
                str(attempt["attempt_id"]), int(expected_control_revision), reason=reason,
            )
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

    def _require_manual_control(self, execution: dict,
                                expected_control_revision: int | None) -> dict | None:
        attempts = execution.get("attempts") or []
        attempt = attempts[0] if attempts else None
        if not isinstance(attempt, dict):
            return None
        mode = attempt.get("control_mode")
        if mode == "human_control":
            if (expected_control_revision is not None
                    and int(expected_control_revision) != int(attempt.get("control_revision") or 0)):
                raise RuntimeError("automation control revision conflict")
            return {"changed": False, "attempt": attempt}
        if mode == "automation_control":
            raise RuntimeError("take over automatic execution before sending a manual command")
        if mode != "human_control":
            raise RuntimeError("execution control transition is in progress")
        return None

    def _runtime(self):
        if self.runtime_center is None:
            raise RuntimeError("unified execution control is unavailable")
        return self.runtime_center

    def _automation_manager(self) -> None:
        actor = self.task_sessions.actor()
        require_permission(actor.permissions, "automation.manage")

    @staticmethod
    def _attempt_id(site: dict) -> str | None:
        attempt_ref = str((site.get("context") or {}).get("attempt_ref") or "")
        return attempt_ref.removeprefix("automation://attempt/") if attempt_ref else None

    def _receipt(self, site: dict, action: str, state: str, *,
                 source_results: dict, next_step: str = "",
                 command_key: str | None = None) -> dict:
        command_id = None
        if command_key is not None:
            command_id = "ecmd_" + hashlib.sha256(
                f"oc.execution-command/1:{site['site_ref']}:{action}:{command_key}".encode()
            ).hexdigest()[:32]
        return {
            "schema_version": "oc.execution-command-receipt/1",
            **({"command_id": command_id} if command_id else {}),
            "command": action,
            "site_ref": site["site_ref"],
            "state": state,
            "source_results": source_results,
            "next": next_step,
            "occurred_at": self.clock(),
        }

    @staticmethod
    def _command_key(idempotency_key: str) -> str:
        key = str(idempotency_key or "").strip()
        if not key or len(key) > 256:
            raise ValueError("idempotency_key is required and must be at most 256 characters")
        return key

    @staticmethod
    def _reason(value: str, *, default: str) -> str:
        reason = str(value or "").strip()
        if not reason:
            reason = default
        if len(reason) > 500:
            raise ValueError("execution command reason must be at most 500 characters")
        return reason

    @staticmethod
    def _require_supported(site: dict, action: str) -> None:
        supported = set((site.get("control") or {}).get("supported_actions") or ())
        if action not in supported:
            raise RuntimeError(f"execution site does not currently support {action}")

    @staticmethod
    def _site_delivery_key(site_ref: str, idempotency_key: str) -> str:
        key = str(idempotency_key or "").strip()
        if not key or len(key) > 256:
            raise ValueError("idempotency_key is required")
        return hashlib.sha256(
            f"execution-site-command/1:{site_ref}:{key}".encode()
        ).hexdigest()

    def send_site_command(self, site_ref: str, message: str, *, idempotency_key: str,
                          expected_control_revision: int | None = None,
                          interrupt: bool = False) -> dict:
        site = self._runtime().get_execution_site(site_ref)
        self._require_supported(site, "send")
        command_key = self._command_key(idempotency_key)
        if interrupt:
            self._require_supported(site, "interrupt")
        mode = str((site.get("control") or {}).get("mode") or "")
        if site.get("kind") == "task_automatic":
            self._automation_manager()
            if mode == "automation_control":
                raise RuntimeError(
                    "take over automatic execution before sending a manual command"
                )
            if mode != "human_control":
                raise RuntimeError("execution control transition is in progress")
            current_revision = int((site.get("control") or {}).get("revision") or 0)
            if expected_control_revision is None or int(expected_control_revision) != current_revision:
                raise RuntimeError("automation control revision conflict")
        session_ref = self._runtime().session_ref(site_ref)
        result = self._hands().send_session_message(
            session_ref, message,
            idempotency_key=self._site_delivery_key(site_ref, command_key),
            interrupt=interrupt,
        )
        return self._receipt(
            site, "send", "accepted",
            source_results={"omnigent": {"state": "accepted", "result": result}},
            next_step="re-read execution progress and owner truth",
            command_key=command_key,
        )

    def answer_site_question(self, site_ref: str, elicitation_ref: str, *,
                             action: str, idempotency_key: str,
                             content: dict | None = None) -> dict:
        site = self._runtime().get_execution_site(site_ref)
        self._require_supported(site, "answer")
        command_key = self._command_key(idempotency_key)
        session_ref = self._runtime().session_ref(site_ref)
        result = self._hands().answer_elicitation(
            session_ref, elicitation_ref, action=action, content=content,
        )
        automatic = site.get("kind") == "task_automatic"
        return self._receipt(
            site, "answer", "accepted" if automatic else "applied",
            source_results={
                "omnigent": {"state": "accepted", "result": result},
                "prefect": {"state": "pending_reconcile" if automatic else "not_applicable"},
                "kanboard": {"state": "unchanged"},
            },
            next_step=(
                "wait for reconciler to resume Prefect and Task, then re-read owner truth"
                if automatic else "re-read execution progress"
            ),
            command_key=command_key,
        )

    def set_site_collaboration_mode(self, site_ref: str, mode: str, *,
                                    idempotency_key: str) -> dict:
        site = self._runtime().get_execution_site(site_ref)
        self._require_supported(site, "set_mode")
        command_key = self._command_key(idempotency_key)
        if site.get("kind") == "task_automatic":
            raise RuntimeError("collaboration mode cannot change automatic execution")
        selected = str(mode or "").strip().lower()
        if selected not in {"default", "plan"}:
            raise ValueError("collaboration mode must be default or plan")
        result = self._hands().set_session_collaboration_mode(
            self._runtime().session_ref(site_ref), selected,
        )
        return self._receipt(
            site, "set_mode", "applied",
            source_results={"omnigent": {"state": "applied", "result": result}},
            next_step="re-read the site before sending the next command",
            command_key=command_key,
        )

    def interrupt_site(self, site_ref: str, *, idempotency_key: str,
                       expected_control_revision: int | None = None) -> dict:
        site = self._runtime().get_execution_site(site_ref)
        self._require_supported(site, "interrupt")
        command_key = self._command_key(idempotency_key)
        if site.get("kind") == "task_automatic":
            self._automation_manager()
            mode = str((site.get("control") or {}).get("mode") or "")
            revision = int((site.get("control") or {}).get("revision") or 0)
            if mode != "human_control":
                raise RuntimeError("take over automatic execution before interrupting it")
            if expected_control_revision is None or int(expected_control_revision) != revision:
                raise RuntimeError("automation control revision conflict")
        result = self._hands().interrupt_session(self._runtime().session_ref(site_ref))
        return self._receipt(
            site, "interrupt", "accepted",
            source_results={"omnigent": {"state": "accepted", "result": result}},
            next_step="re-read execution progress",
            command_key=command_key,
        )

    def stop_site(self, site_ref: str, *, idempotency_key: str,
                  expected_control_revision: int | None = None,
                  expected_task_revision: str | None = None,
                  reason: str = "Stopped by operator") -> dict:
        site = self._runtime().get_execution_site(site_ref)
        command_key = self._command_key(idempotency_key)
        stop_reason = self._reason(reason, default="Stopped by operator")
        if "stop" not in set((site.get("control") or {}).get("supported_actions") or ()):
            if site.get("category") in {"completed", "failed"}:
                return self._receipt(
                    site, "stop", "applied",
                    source_results={
                        "automation": {"state": "unchanged"},
                        "omnigent": {"state": "terminal"},
                    },
                    next_step="execution site is already terminal",
                    command_key=command_key,
                )
            self._require_supported(site, "stop")
        attempt_id = self._attempt_id(site)
        automation_result = None
        if attempt_id:
            self._automation_manager()
            if expected_control_revision is None:
                raise ValueError("automatic execution stop requires expected_control_revision")
            if expected_task_revision is None:
                raise ValueError("automatic execution stop requires expected_task_revision")
            automation_result = self.automation.stop(
                attempt_id, int(expected_control_revision),
                expected_task_revision=str(expected_task_revision),
                reason=stop_reason,
            )
        try:
            session_result = self._hands().stop_session(
                self._runtime().session_ref(site_ref)
            )
        except Exception as error:
            if automation_result is None:
                raise
            automation_partial = bool(
                isinstance(automation_result, dict) and automation_result.get("partial")
            )
            return self._receipt(
                site, "stop", "partial",
                source_results={
                    "automation": {
                        "state": "partial" if automation_partial else "applied",
                        "result": automation_result,
                    },
                    "omnigent": {"state": "rejected", "error": type(error).__name__},
                },
                next_step="keep human control and reconcile the Session stop",
                command_key=command_key,
            )
        automation_partial = bool(
            isinstance(automation_result, dict) and automation_result.get("partial")
        )
        return self._receipt(
            site, "stop", "partial" if automation_partial else "applied",
            source_results={
                "automation": {
                    "state": (
                        "partial" if automation_partial else
                        "applied" if automation_result else "not_applicable"
                    ),
                    "result": automation_result,
                },
                "omnigent": {"state": "accepted", "result": session_result},
            },
            next_step=(
                "reconciler will repair the Task leg; re-read owner truth"
                if automation_partial else
                "re-read execution, Task, and Attempt state"
            ),
            command_key=command_key,
        )

    def archive_site(self, site_ref: str, *, idempotency_key: str,
                     archived: bool = True) -> dict:
        site = self._runtime().get_execution_site(site_ref)
        command_key = self._command_key(idempotency_key)
        action = "archive" if archived else "unarchive"
        supported = set((site.get("control") or {}).get("supported_actions") or ())
        if action not in supported:
            raise RuntimeError(f"execution site does not currently support {action}")
        result = self._hands().set_session_archived(
            self._runtime().session_ref(site_ref), archived,
        )
        return self._receipt(
            site, action, "applied",
            source_results={"omnigent": {"state": "applied", "result": result}},
            next_step="re-read execution site inventory",
            command_key=command_key,
        )

    def take_over_site(self, site_ref: str, *, idempotency_key: str,
                       expected_control_revision: int) -> dict:
        self._automation_manager()
        site = self._runtime().get_execution_site(site_ref)
        self._require_supported(site, "takeover")
        command_key = self._command_key(idempotency_key)
        attempt_id = self._attempt_id(site)
        if not attempt_id:
            raise RuntimeError("takeover applies only to automatic execution")
        result = self.automation.request_takeover(attempt_id, expected_control_revision)
        return self._receipt(
            site, "takeover", "applied",
            source_results={"prefect": {"state": "applied", "result": result}},
            next_step="re-read the site before sending a manual command",
            command_key=command_key,
        )

    def return_site(self, site_ref: str, *, idempotency_key: str,
                    expected_control_revision: int) -> dict:
        self._automation_manager()
        site = self._runtime().get_execution_site(site_ref)
        self._require_supported(site, "return")
        command_key = self._command_key(idempotency_key)
        attempt_id = self._attempt_id(site)
        if not attempt_id:
            raise RuntimeError("return applies only to automatic execution")
        result = self.automation.return_control(attempt_id, expected_control_revision)
        return self._receipt(
            site, "return", "applied",
            source_results={"prefect": {"state": "applied", "result": result}},
            next_step="re-read the site and confirm automation control",
            command_key=command_key,
        )

    def retry_site(self, site_ref: str, *, idempotency_key: str,
                   expected_control_revision: int,
                   expected_task_revision: str, reason: str = "Retry requested by operator") -> dict:
        self._automation_manager()
        site = self._runtime().get_execution_site(site_ref)
        self._require_supported(site, "retry")
        command_key = self._command_key(idempotency_key)
        retry_reason = self._reason(reason, default="Retry requested by operator")
        attempt_id = self._attempt_id(site)
        if not attempt_id:
            raise RuntimeError("retry applies only to blocked automatic execution")
        result = self.automation.retry(
            attempt_id, expected_control_revision, expected_task_revision,
            reason=retry_reason,
        )
        return self._receipt(
            site, "retry", "accepted",
            source_results={
                "kanboard": {"state": "applied", "result": result},
                "prefect": {"state": "pending_dispatch"},
                "omnigent": {"state": "unchanged"},
            },
            next_step="wait for dispatcher to create a new Attempt and Session",
            command_key=command_key,
        )


__all__ = ["TaskExecutionApplication"]
