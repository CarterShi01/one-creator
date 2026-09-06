"""Framework-neutral orchestration of one automatic Kanboard Task attempt."""

from __future__ import annotations

import hashlib
import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import ClassVar, Protocol

from hands.task_sessions import TaskSessionApplication
from oc_app.modules.work.api import WorkAPI

from .domain import AutomationAttemptBinding
from .repository import AutomationAttemptRepository


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class AutomationOutcomeReporter(Protocol):
    def blocked(self, observed: dict, *, reason: str) -> dict | None: ...
    def resolve_blocked(self, observed: dict, *, resolved_at: str = "") -> tuple[dict, ...]: ...
    def completed(self, observed: dict) -> dict: ...


@dataclass(slots=True)
class TaskAutomationApplication:
    """Coordinates references; Kanboard, Omnigent and Prefect retain state."""

    _ACCEPTANCE_PASS: ClassVar[re.Pattern[str]] = re.compile(
        r"(?mi)^\s*OC-ACCEPTANCE:\s*PASS\s*$"
    )

    work: WorkAPI
    task_sessions: TaskSessionApplication
    repository: AutomationAttemptRepository
    clock: Callable[[], str] = _now
    resource_resolver: Callable[[str, str | None, str | None], object] | None = None
    workspace_resolver: Callable[[str], object] | None = None
    host_resolver: Callable[[str], str] | None = None
    host_probe: Callable[[str], object] | None = None
    agent_resolver: Callable[[str], object] | None = None
    suspend_flow: Callable[[str, str], None] | None = None
    resume_flow: Callable[[str], None] | None = None
    audit: Callable[[dict], object] | None = None
    founder_signals: AutomationOutcomeReporter | None = None

    def plan(self, project: str, task: dict) -> dict:
        """Resolve and live-validate a Task without reserving an Attempt.

        The dispatcher calls this before creating a Prefect run, so an
        unavailable Agent or Host never becomes queued work merely because a
        static Runner row exists.
        """
        execution = task.get("execution") if isinstance(task.get("execution"), dict) else {}
        if execution.get("mode") != "automatic":
            raise RuntimeError("task is not automatic")
        if execution.get("materials_committed") is not True:
            raise RuntimeError("automatic Task execution materials are not committed")
        if self.resource_resolver is None:
            raise RuntimeError("Automation Runner resolver is unavailable")
        selected = self.resource_resolver(
            project, task.get("assignee"), execution.get("hand")
        )
        resource = (selected.model_dump(mode="json")
                    if callable(getattr(selected, "model_dump", None)) else dict(selected))
        workspace = resource.get("project_workspace")
        if not isinstance(workspace, dict):
            raise RuntimeError("Automation resolution returned no Project workspace")
        machine_ref = str(resource.get("machine_ref") or workspace.get("machine_ref") or "")
        workspace_path = str(workspace.get("workspace") or "")
        if not machine_ref or not workspace_path.startswith("/"):
            raise RuntimeError("Automation resolution returned an incomplete Project workspace")
        if self.host_resolver is None:
            raise RuntimeError("Automation Host-link resolver is unavailable")
        host_ref = str(self.host_resolver(machine_ref) or "")
        if not host_ref:
            raise RuntimeError(f"Machine {machine_ref} has no Omnigent Host link")
        if self.agent_resolver is None:
            raise RuntimeError("automation Agent resolver is unavailable")
        resolved_agent = self.agent_resolver(str(resource["agent_ref"]))
        agent = (resolved_agent.as_dict()
                 if callable(getattr(resolved_agent, "as_dict", None))
                 else dict(resolved_agent))
        agent_harness = str(agent.get("harness") or "")
        compatible = tuple(str(value) for value in resource.get("compatible_harnesses") or ())
        if not agent_harness or agent_harness not in compatible:
            raise RuntimeError(
                f"Automation Runner Agent harness {agent_harness or 'unknown'!r} "
                f"does not match the selected execution slot"
            )
        if self.host_probe is None:
            raise RuntimeError("Automation Host readiness probe is unavailable")
        selected_host = self.host_probe(host_ref)
        host = (selected_host.as_dict()
                if callable(getattr(selected_host, "as_dict", None))
                else dict(selected_host))
        if host.get("online") is not True:
            raise RuntimeError(f"Omnigent Host {host_ref} is not online")
        configured = {
            str(value) for value in host.get("configured_harnesses") or ()
        }
        if agent_harness not in configured:
            readiness = host.get("harness_readiness")
            detail = readiness.get(agent_harness) if isinstance(readiness, dict) else None
            suffix = f": {detail}" if detail not in {None, False} else ""
            raise RuntimeError(
                f"Omnigent Host {host_ref} cannot run harness {agent_harness}{suffix}"
            )
        return {
            **resource,
            "resolved_machine_ref": machine_ref,
            "resolved_host_ref": host_ref,
            "resolved_agent_harness": agent_harness,
        }

    def begin(self, project: str, task_id: str, task_revision: str, *,
              flow_run_ref: str, idempotency_key: str) -> dict:
        task = self.work.get_task(project, task_id)
        execution = task.get("execution") if isinstance(task.get("execution"), dict) else {}
        mode = execution.get("mode")
        if mode != "automatic":
            return {"signal": "skipped", "reason": "task is not automatic", "task": task}
        existing = self.repository.by_key(str(idempotency_key))
        if existing is None and execution.get("materials_committed") is not True:
            return {"signal": "skipped", "reason": "execution materials are not committed",
                    "task": task}
        if task.get("status") in {"done", "archived"}:
            return {"signal": "skipped", "reason": "task is terminal", "task": task}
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

        resource: dict
        if existing is not None and existing.runner_ref and existing.resolved_agent_ref:
            if self.workspace_resolver is None:
                raise RuntimeError("Project workspace resolver is unavailable")
            current_workspace = self.workspace_resolver(project)
            workspace = (current_workspace.model_dump(mode="json")
                         if callable(getattr(current_workspace, "model_dump", None))
                         else dict(current_workspace))
            digest = hashlib.sha256(str(workspace.get("workspace") or "").encode()).hexdigest()
            if (int(workspace.get("revision") or 0) != existing.project_workspace_revision
                    or workspace.get("machine_ref") != existing.resolved_machine_ref
                    or digest != existing.resolved_workspace_digest):
                raise RuntimeError("Project workspace changed during an existing Attempt")
            resource = {
                "runner_ref": existing.runner_ref,
                "revision": existing.runner_revision,
                "machine_ref": existing.resolved_machine_ref,
                "agent_ref": f"agent://{existing.resolved_agent_ref}",
                "resolved_assignee": existing.resolved_assignee,
                "resolved_hand": existing.resolved_hand or existing.resolved_profile_hand,
                "resolved_agent_harness": existing.resolved_agent_harness,
                "project_workspace": workspace,
            }
        else:
            resource = self.plan(project, task)

        workspace = resource.get("project_workspace")
        if not isinstance(workspace, dict):
            raise RuntimeError("Automation resolution returned no Project workspace")
        machine_ref = str(resource.get("machine_ref") or workspace.get("machine_ref") or "")
        workspace_path = str(workspace.get("workspace") or "")
        if not machine_ref or not workspace_path.startswith("/"):
            raise RuntimeError("Automation resolution returned an incomplete Project workspace")
        if self.host_resolver is None:
            raise RuntimeError("Automation Host-link resolver is unavailable")
        host_ref = str((existing.resolved_host_ref if existing is not None
                        else resource.get("resolved_host_ref") or self.host_resolver(machine_ref)) or "")
        if not host_ref:
            raise RuntimeError(f"Machine {machine_ref} has no Omnigent Host link")
        placement = {"provider_host_ref": host_ref, "workspace": workspace_path}

        agent_harness = str(resource.get("resolved_agent_harness") or "")
        if existing is None:
            agent_harness = str(resource.get("resolved_agent_harness") or "")

        now = self.clock()
        attempt = existing or self.repository.reserve(AutomationAttemptBinding(
            attempt_id=f"pat_{secrets.token_hex(16)}", project=str(project),
            task_id=str(task["id"]), task_revision=str(task_revision),
            prefect_flow_run_ref=str(flow_run_ref), idempotency_key=str(idempotency_key),
            runner_ref=str(resource["runner_ref"]),
            runner_revision=int(resource["revision"]),
            project_workspace_revision=int(workspace["revision"]),
            resolved_machine_ref=machine_ref,
            resolved_workspace_digest=hashlib.sha256(workspace_path.encode()).hexdigest(),
            resolved_agent_ref=str(resource["agent_ref"]).removeprefix("agent://"),
            resolved_host_ref=(str(placement.get("provider_host_ref") or "") or None),
            resolved_assignee=(str(resource.get("resolved_assignee") or "") or None),
            resolved_hand=(str(resource.get("resolved_hand") or "") or None),
            resolved_agent_harness=(agent_harness or None),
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
        started = self.task_sessions.start(
            project, str(task["id"]), f"automation:{idempotency_key}",
            provider_agent_ref=str(resource["agent_ref"]),
            origin="automation", runner_ref=str(resource["runner_ref"]),
            runner_revision=int(resource["revision"]),
            attempt_ref=attempt.attempt_id,
            **placement,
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
        if attempt.control_mode != "automation_control":
            return {"signal": "human_control", "attempt": attempt.model_dump(mode="json")}
        if not attempt.task_session_binding_id:
            raise RuntimeError("automation attempt has no Session binding")
        joined = self.task_sessions.get(attempt.task_session_binding_id)
        session = joined["session"]
        status = str(session.get("status") or "unknown").lower()
        if int(session.get("pending_elicitations") or 0) > 0:
            if not tuple(session.get("pending_elicitation_refs") or ()):
                raise RuntimeError(
                    "pending elicitation has no stable opaque reference"
                )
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
            # Idle plus usage proves only that an Agent turn ended. Business
            # completion is decided separately from Task Context evidence.
            signal = "turn_complete" if completed_turn else "running"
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
        if attempt.control_mode != "automation_control":
            return {"signal": "human_control", "reason": "Attempt is under human control",
                    "attempt": attempt.model_dump(mode="json")}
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
        attempt = self.repository.update_outcome(
            attempt.attempt_id, outcome="blocked", reason=str(reason)[:1000],
            updated_at=self.clock(),
        )
        result = {"signal": "blocked", "task": task,
                  "attempt": attempt.model_dump(mode="json")}
        if self.founder_signals is not None:
            self.founder_signals.blocked(result, reason=reason)
        return result

    def resume(self, attempt_id: str) -> dict:
        attempt = self._attempt(attempt_id)
        observed = self.observe(attempt_id)
        if observed["signal"] in {"waiting_human", "human_control"}:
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
        attempt = self.repository.update_outcome(
            attempt.attempt_id, outcome="active", reason=None,
            updated_at=self.clock(),
        )
        result = {**observed, "attempt": attempt.model_dump(mode="json"), "task": task}
        if self.founder_signals is not None:
            self.founder_signals.resolve_blocked(result)
        return result

    def complete(self, attempt_id: str) -> dict:
        attempt = self._attempt(attempt_id)
        if attempt.control_mode != "automation_control":
            raise RuntimeError("Attempt completion is forbidden under human control")
        task = self.work.get_task(attempt.project, attempt.task_id)
        evidence = self._completion_evidence(attempt.project, attempt.task_id)
        missing = [label for name, label in (
            ("findings.md", "执行发现"), ("acceptance.md", "验收通过结论"),
        ) if not evidence.get(name)]
        if missing:
            recovery_key = hashlib.sha256(
                f"oc.automation-evidence-recovery/1:{attempt.attempt_id}".encode()
            ).hexdigest()
            recovery = self.task_sessions.continue_automatic(
                str(attempt.task_session_binding_id),
                "Your previous automatic turn ended before publishing all required Task "
                f"evidence ({', '.join(missing)}). Continue this same Task now. Call "
                "Contexture open directly with ref `work/context`, read the Task mailbox, "
                "perform and verify the requested workspace work, then write findings.md and "
                "acceptance.md. Do not merely describe the next step. If completion is "
                "genuinely impossible or a decision is required, record the blocker and use "
                "Omnigent's native human-interaction flow instead of claiming success.",
                recovery_key,
            )
            if recovery["delivery_state"] in {"posted", "pending"}:
                return {
                    "signal": "continuing", "attempt": attempt.model_dump(mode="json"),
                    "missing": missing, "context": evidence,
                    "recovery": recovery,
                }
            blocked = self.block(
                attempt_id,
                "Agent ended its turn without publishing " + " and ".join(missing),
            )
            if blocked["signal"] == "human_control":
                raise RuntimeError("Attempt changed to human control during completion")
            return {**blocked, "reason": "missing execution evidence",
                    "missing": missing, "context": evidence}
        # Context reads and operator takeover are independent authorities. Read
        # the Attempt again immediately before changing Task state so a racing
        # takeover cannot turn an observed idle Session into Task completion.
        attempt = self._attempt(attempt_id)
        if attempt.control_mode != "automation_control":
            raise RuntimeError("Attempt completion is forbidden under human control")
        if task.get("status") not in {"done", "archived"}:
            task = self.work.move_task(
                attempt.project, attempt.task_id, "done",
                expected_revision=str(task.get("revision")),
            )["task"]
            self.work.add_comment(
                attempt.project, attempt.task_id,
                f"Automatic Agent turn completed with findings and acceptance evidence.\n"
                f"Prefect run: {attempt.prefect_flow_run_ref}\n"
                f"Session binding: {attempt.task_session_binding_id}",
            )
        attempt = self.repository.update_outcome(
            attempt.attempt_id, outcome="succeeded", reason=None,
            updated_at=self.clock(), completed_at=self.clock(),
        )
        result = {"signal": "done", "task": task,
                  "attempt": attempt.model_dump(mode="json"), "context": evidence}
        if self.founder_signals is not None:
            self.founder_signals.resolve_blocked(result)
            self.founder_signals.completed(result)
        return result

    def _completion_evidence(self, project: str, task_id: str) -> dict[str, bool]:
        """Check the existing Task Context tree; do not copy transcript state."""
        try:
            view = self.work.context_view(project, task_id, byte_budget=262_144)
        except (FileNotFoundError, RuntimeError, ValueError):
            return {"findings.md": False, "acceptance.md": False}
        documents = view.get("documents") if isinstance(view, dict) else []
        by_name = {
            str(row.get("name") or ""): str(row.get("content") or "").strip()
            for row in documents if isinstance(row, dict)
        }
        return {
            "findings.md": bool(by_name.get("findings.md")),
            "acceptance.md": bool(self._ACCEPTANCE_PASS.search(
                by_name.get("acceptance.md", "")
            )),
        }

    def attempts(self, project: str, task_id: str, *, limit: int = 100) -> dict:
        # Authorize and validate against the Kanboard authority first.
        task = self.work.get_task(project, task_id)
        return self.attempts_for_authorized_task(task, limit=limit)

    def attempts_for_authorized_task(self, task: dict, *, limit: int = 100) -> dict:
        """Read Attempts after the caller already resolved the Work authority."""

        project = str(task.get("project") or "").strip()
        task_id = str(task.get("id") or "").strip()
        if not project or not task_id:
            raise ValueError("authorized Task project and id are required")
        rows = self.repository.list(project, task_id, limit=limit)
        return {"project": project, "task_id": task_id, "count": len(rows),
                "attempts": [row.model_dump(mode="json") for row in rows]}

    def request_takeover(self, attempt_id: str, expected_revision: int) -> dict:
        attempt = self._authorized_attempt(attempt_id)
        if attempt.control_mode != "automation_control":
            raise RuntimeError("Attempt is not under automation control")
        if self.suspend_flow is None:
            raise RuntimeError("Prefect suspend control is unavailable")
        requested = self.repository.update_control(
            attempt, mode="takeover_requested", expected_revision=expected_revision,
            updated_at=self.clock(),
        )
        try:
            self.suspend_flow(attempt.prefect_flow_run_ref, attempt.attempt_id)
        except Exception:
            self.repository.update_control(
                requested, mode="automation_control",
                expected_revision=requested.control_revision, updated_at=self.clock(),
            )
            raise
        controlled = self.repository.update_control(
            requested, mode="human_control", expected_revision=requested.control_revision,
            updated_at=self.clock(),
        )
        self._audit_control("takeover", controlled)
        return {"ok": True, "attempt": controlled.model_dump(mode="json")}

    def return_control(self, attempt_id: str, expected_revision: int) -> dict:
        attempt = self._authorized_attempt(attempt_id)
        if attempt.control_mode != "human_control":
            raise RuntimeError("Attempt is not under human control")
        if self.resume_flow is None:
            raise RuntimeError("Prefect resume control is unavailable")
        binding_id = attempt.task_session_binding_id
        if binding_id:
            joined = self.task_sessions.get(binding_id)
            if int((joined.get("session") or {}).get("pending_elicitations") or 0) > 0:
                raise RuntimeError("resolve the pending human request before returning control")
        requested = self.repository.update_control(
            attempt, mode="return_requested", expected_revision=expected_revision,
            updated_at=self.clock(),
        )
        try:
            self.resume_flow(attempt.prefect_flow_run_ref)
        except Exception:
            self.repository.update_control(
                requested, mode="human_control",
                expected_revision=requested.control_revision, updated_at=self.clock(),
            )
            raise
        controlled = self.repository.update_control(
            requested, mode="automation_control",
            expected_revision=requested.control_revision, updated_at=self.clock(),
        )
        self._audit_control("return", controlled)
        return {"ok": True, "attempt": controlled.model_dump(mode="json")}

    def _authorized_attempt(self, attempt_id: str) -> AutomationAttemptBinding:
        attempt = self._attempt(attempt_id)
        task = self.work.get_task(attempt.project, attempt.task_id)
        if task.get("status") in {"done", "archived"}:
            raise RuntimeError("a terminal Task cannot change automation control")
        return attempt

    def _audit_control(self, action: str, attempt: AutomationAttemptBinding) -> None:
        if self.audit is not None:
            self.audit({"action": action, "attempt_id": attempt.attempt_id,
                        "revision": attempt.control_revision, "timestamp": self.clock()})

    def _attempt(self, attempt_id: str) -> AutomationAttemptBinding:
        selected = self.repository.get(str(attempt_id))
        if selected is None:
            raise KeyError(attempt_id)
        return selected


__all__ = ["AutomationOutcomeReporter", "TaskAutomationApplication"]
