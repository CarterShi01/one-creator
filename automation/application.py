"""Framework-neutral orchestration of one automatic Kanboard Task attempt."""

from __future__ import annotations

import hashlib
import secrets
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol

from hands.control.domain import runtime_mapping
from hands.task_sessions import TaskSessionApplication
from hands.task_sessions.version_admission import (
    VerifiedWorkerCapability,
    WorkerSelection,
    admitted_execution,
    freeze_admission,
    is_managed_execution,
    require_supported_execution,
)
from oc_app.modules.work.api import WorkAPI
from oc_app.modules.work.policies import completion_decision as decide_task_completion

from .domain import AutomationAttemptBinding
from .policies import (
    AUTOMATION_EXECUTION_POLICY,
    dispatch_decision,
    placement_identity,
    recovery_message,
    require_dispatchable,
    session_signal,
)
from .repository import AutomationAttemptRepository


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class AutomationOutcomeReporter(Protocol):
    def blocked(self, observed: dict, *, reason: str) -> dict | None: ...
    def resolve_blocked(self, observed: dict, *, resolved_at: str = "") -> tuple[dict, ...]: ...
    def resolve_stale_waiting(self, active_attempt_ids: set[str],
                              known_attempt_ids: set[str], *, resolved_at: str) -> int: ...
    def completed(self, observed: dict) -> dict: ...


@dataclass(slots=True)
class TaskAutomationApplication:
    """Coordinates references; Kanboard, Omnigent and Prefect retain state."""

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
    cancel_flow: Callable[[str, str], None] | None = None
    session_stopper: Callable[[str], object] | None = None
    audit: Callable[[dict], object] | None = None
    messages: AutomationOutcomeReporter | None = None

    def plan(self, project: str, task: dict) -> dict:
        """Resolve and live-validate a Task without reserving an Attempt.

        The dispatcher calls this before creating a Prefect run, so an
        unavailable Agent or Host never becomes queued work merely because a
        static Runner row exists.
        """
        require_dispatchable(task)
        descriptor = self.work.task_execution(project, str(task["id"]))
        self._require_execution(descriptor)
        execution = task.get("execution")
        if not isinstance(execution, dict):
            execution = {}
        if self.resource_resolver is None:
            raise RuntimeError("Automation Runner resolver is unavailable")
        selected = self.resource_resolver(
            project, task.get("assignee"), execution.get("hand")
        )
        resource = runtime_mapping(selected)
        _workspace, machine_ref, _workspace_path = placement_identity(resource)
        if self.host_resolver is None:
            raise RuntimeError("Automation Host-link resolver is unavailable")
        host_ref = str(self.host_resolver(machine_ref) or "")
        if not host_ref:
            raise RuntimeError(f"Machine {machine_ref} has no Omnigent Host link")
        if self.agent_resolver is None:
            raise RuntimeError("automation Agent resolver is unavailable")
        resolved_agent = self.agent_resolver(str(resource["agent_ref"]))
        agent = runtime_mapping(resolved_agent)
        if self.host_probe is None:
            raise RuntimeError("Automation Host readiness probe is unavailable")
        selected_host = self.host_probe(host_ref)
        host = runtime_mapping(selected_host)
        decision = dispatch_decision(
            resource=resource, host_ref=host_ref, agent=agent, host=host,
        )
        with self._worker_execution(
            descriptor, str(resource["agent_ref"]), decision["host_ref"],
        ) as capability:
            if capability is not None:
                decision = {**decision, "worker_admission": capability.to_dict()}
        return {
            **resource,
            "resolved_machine_ref": decision["machine_ref"],
            "resolved_host_ref": decision["host_ref"],
            "resolved_agent_harness": decision["agent_harness"],
            "dispatch_policy": decision,
        }

    def begin(self, project: str, task_id: str, task_revision: str, *,
              flow_run_ref: str, idempotency_key: str) -> dict:
        task = self.work.get_task(project, task_id)
        execution = task.get("execution")
        if not isinstance(execution, dict):
            execution = {}
        mode = execution.get("mode")
        if mode != "automatic":
            return {"signal": "skipped", "reason": "task is not automatic", "task": task}
        existing = self.repository.by_key(str(idempotency_key))
        if existing is None and execution.get("materials_committed") is not True:
            return {"signal": "skipped", "reason": "execution materials are not committed",
                    "task": task}
        if task.get("status") in {"done", "archived"}:
            return {"signal": "skipped", "reason": "task is terminal", "task": task}
        descriptor = self.work.task_execution(project, str(task["id"]))
        self._require_execution(descriptor)
        if existing is not None:
            if existing.prefect_flow_run_ref != str(flow_run_ref):
                return {"signal": "deduped", "reason": "another Prefect run owns this attempt",
                        "attempt": existing.model_dump(mode="json"), "task": task}
            if task.get("status") not in {"running", "blocked"}:
                return {"signal": "stale", "reason": "attempt Task state changed",
                        "attempt": existing.model_dump(mode="json"), "task": task}
            if existing.task_session_binding_id:
                with self._attempt_execution(existing, descriptor):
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
            workspace = runtime_mapping(current_workspace)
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

        with self._worker_execution(
            descriptor, str(resource["agent_ref"]), host_ref,
            prior=existing.execution_policy if existing is not None else None,
        ) as capability:
            return self._begin_verified(
                project, task, existing, resource, workspace, placement,
                task_revision, flow_run_ref, idempotency_key, agent_harness,
                descriptor, capability,
            )

    def _begin_verified(
        self, project: str, task: dict, existing: AutomationAttemptBinding | None,
        resource: dict, workspace: dict, placement: dict, task_revision: str,
        flow_run_ref: str, idempotency_key: str, agent_harness: str,
        descriptor: dict, capability: VerifiedWorkerCapability | None,
    ) -> dict:
        machine_ref = str(resource.get("machine_ref") or workspace.get("machine_ref") or "")
        workspace_path = str(workspace.get("workspace") or "")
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
            dispatch_policy=(dict(resource.get("dispatch_policy") or {}) or None),
            execution_policy=freeze_admission(dict(AUTOMATION_EXECUTION_POLICY),
                                              descriptor, capability),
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
        usage = joined.get("usage")
        if not isinstance(usage, dict):
            usage = {}
        delivery = None
        delivery_reader = getattr(self.task_sessions, "automatic_delivery_state", None)
        if callable(delivery_reader):
            delivery = delivery_reader(
                attempt.task_session_binding_id,
                continuation_keys=(self._recovery_delivery_key(attempt.attempt_id),),
            )
        signal = session_signal(
            session, usage,
            delivery_state=(str(delivery.get("state")) if isinstance(delivery, dict) else None),
        )
        return {
            "signal": signal,
            "attempt": attempt.model_dump(mode="json"),
            "binding": joined["binding"],
            "session": session,
            "usage": joined.get("usage"),
            "delivery": delivery,
        }

    def _require_execution(self, execution: dict) -> None:
        require_supported_execution(
            execution, source=getattr(self.task_sessions, "execution_support", None),
        )

    def _worker_execution(self, execution: dict, agent_ref: str, host_ref: str | None,
                          *, prior: dict | None = None):
        worker = None
        if is_managed_execution(execution):
            if not host_ref:
                raise RuntimeError("unsupported: exact managed worker Host required")
            worker = WorkerSelection(
                self.task_sessions.provider.name,
                TaskSessionApplication._agent_ref(agent_ref), host_ref,
            )
        return admitted_execution(
            execution, source=getattr(self.task_sessions, "execution_support", None),
            worker=worker, prior=prior,
        )

    @contextmanager
    def _attempt_execution(self, attempt: AutomationAttemptBinding, execution: dict,
                           *, upgrade: bool = False):
        with self._worker_execution(
            execution, attempt.resolved_agent_ref or "", attempt.resolved_host_ref,
            prior=None if upgrade else attempt.execution_policy,
        ) as capability:
            if capability is not None and attempt.task_session_binding_id and not upgrade:
                joined = self.task_sessions.get(attempt.task_session_binding_id)
                session = joined.get("session")
                if not isinstance(session, dict):
                    raise TypeError("Provider Session view must be a mapping")
                if (session.get("provider"), session.get("agent_ref"), session.get("host_ref")) != (
                    capability.worker.provider, capability.worker.agent_ref, capability.worker.host_ref,
                ):
                    raise RuntimeError("unsupported: Attempt Session differs from admitted worker")
            yield capability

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
        if self.messages is not None:
            self.messages.blocked(result, reason=reason)
        return result

    def resume(self, attempt_id: str) -> dict:
        attempt = self._attempt(attempt_id)
        descriptor = self.work.task_execution(attempt.project, attempt.task_id)
        self._require_execution(descriptor)
        with self._attempt_execution(attempt, descriptor):
            return self._resume_verified(attempt_id, attempt)

    def _resume_verified(self, attempt_id: str, attempt: AutomationAttemptBinding) -> dict:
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
        if self.messages is not None:
            self.messages.resolve_blocked(result)
        return result

    def complete(self, attempt_id: str) -> dict:
        attempt = self._attempt(attempt_id)
        if attempt.control_mode != "automation_control":
            raise RuntimeError("Attempt completion is forbidden under human control")
        descriptor = self.work.task_execution(attempt.project, attempt.task_id)
        self._require_execution(descriptor)
        with self._attempt_execution(attempt, descriptor):
            return self._complete_verified(attempt_id, attempt)

    def _complete_verified(self, attempt_id: str, attempt: AutomationAttemptBinding) -> dict:
        task = self.work.get_task(attempt.project, attempt.task_id)
        evidence = self._task_completion_decision(attempt.project, attempt.task_id)
        missing: list[str] = list(evidence.get("missing") or ())
        if missing:
            joined = self.task_sessions.get(str(attempt.task_session_binding_id))
            binding = joined.get("binding") if isinstance(joined, dict) else {}
            policy = (
                binding.get("collaboration_policy")
                if isinstance(binding, dict) else {}
            )
            frozen = policy.get("execution") if isinstance(policy, dict) else {}
            execution_ref = str(
                (frozen.get("execution_ref") if isinstance(frozen, dict) else "")
                or (policy.get("execution_ref") if isinstance(policy, dict) else "")
            )
            if not execution_ref:
                # Bindings created before collaboration policy v2 have no descriptor.
                execution_ref = str(self.work.task_execution(
                    attempt.project, attempt.task_id,
                )["execution_ref"])
            recovery_key = self._recovery_delivery_key(attempt.attempt_id)
            recovery = self.task_sessions.continue_automatic(
                str(attempt.task_session_binding_id),
                recovery_message(
                    missing, execution_ref=execution_ref,
                ),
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
        if self.messages is not None:
            self.messages.resolve_blocked(result)
            self.messages.completed(result)
        return result

    @staticmethod
    def _recovery_delivery_key(attempt_id: str) -> str:
        return hashlib.sha256(
            f"oc.automation-evidence-recovery/1:{attempt_id}".encode()
        ).hexdigest()

    def _task_completion_decision(self, project: str, task_id: str) -> dict:
        operation = getattr(self.work, "completion_decision", None)
        if callable(operation):
            return runtime_mapping(operation(project, task_id))
        try:
            view = self.work.context_view(project, task_id, byte_budget=262_144)
        except (FileNotFoundError, RuntimeError, ValueError):
            view = {"context_ref": "", "documents": []}
        return decide_task_completion(view)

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
            # Never overwrite a newer CAS when the owning Flow accepted human
            # control just before the Prefect acknowledgement read failed.
            current = self._attempt(attempt_id)
            if current.control_mode == "takeover_requested":
                self.repository.update_control(
                    current, mode="automation_control",
                    expected_revision=current.control_revision, updated_at=self.clock(),
                )
            raise
        current = self._attempt(attempt_id)
        if current.control_mode == "takeover_requested":
            # Alternate adapters may synchronously suspend the Flow. The
            # production adapter returns after confirm_takeover() has landed.
            controlled = self.confirm_takeover(attempt_id)
        elif current.control_mode == "human_control":
            controlled = current
        else:
            raise RuntimeError("Attempt takeover changed while Prefect was suspending")
        return {"ok": True, "attempt": controlled.model_dump(mode="json")}

    def confirm_takeover(self, attempt_id: str) -> AutomationAttemptBinding:
        """Let the owning Flow durably accept a pending takeover before exit."""

        attempt = self._attempt(attempt_id)
        if attempt.control_mode == "human_control":
            return attempt
        if attempt.control_mode != "takeover_requested":
            raise RuntimeError("Attempt has no pending takeover request")
        controlled = self.repository.update_control(
            attempt, mode="human_control", expected_revision=attempt.control_revision,
            updated_at=self.clock(),
        )
        self._audit_control("takeover", controlled)
        return controlled

    def return_control(self, attempt_id: str, expected_revision: int) -> dict:
        attempt = self._authorized_attempt(attempt_id)
        if attempt.control_mode != "human_control":
            raise RuntimeError("Attempt is not under human control")
        descriptor = self.work.task_execution(attempt.project, attempt.task_id)
        self._require_execution(descriptor)
        with self._attempt_execution(attempt, descriptor):
            return self._return_control_verified(attempt, expected_revision)

    def _return_control_verified(self, attempt: AutomationAttemptBinding,
                                 expected_revision: int) -> dict:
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

    def stop(self, attempt_id: str, expected_revision: int, *,
             expected_task_revision: str | None = None,
             reason: str = "Stopped by operator") -> dict:
        """Cancel Prefect before marking the Kanboard Task blocked.

        The caller still stops the live Omnigent Session separately.  These are
        independent authorities, so a failed cancellation never leaves a Task
        looking terminal while Prefect can continue dispatching it.
        """
        attempt = self._authorized_attempt(attempt_id)
        if attempt.control_mode not in {"automation_control", "human_control"}:
            raise RuntimeError("Attempt control transition is already in progress")
        if self.cancel_flow is None:
            raise RuntimeError("Prefect stop control is unavailable")
        if attempt.control_revision != int(expected_revision):
            raise RuntimeError("automation control revision conflict")
        # Check both owner revisions before the irreversible Prefect cancel.
        # The later Work mutation still supplies its own CAS to close the race.
        task = self.work.get_task(attempt.project, attempt.task_id)
        if (expected_task_revision is not None
                and str(task.get("revision")) != str(expected_task_revision)):
            raise RuntimeError("Task revision conflict")
        requested = (
            self.repository.update_control(
                attempt, mode="takeover_requested", expected_revision=expected_revision,
                updated_at=self.clock(),
            )
            if attempt.control_mode == "automation_control" else attempt
        )
        try:
            self.cancel_flow(attempt.prefect_flow_run_ref, attempt.attempt_id)
        except Exception:
            if attempt.control_mode == "automation_control":
                self.repository.update_control(
                    requested, mode="automation_control",
                    expected_revision=requested.control_revision, updated_at=self.clock(),
                )
            raise
        controlled = (
            self.repository.update_control(
                requested, mode="human_control", expected_revision=requested.control_revision,
                updated_at=self.clock(),
            )
            if attempt.control_mode == "automation_control" else attempt
        )
        # Prefect is now terminal.  Persist that coordination fact before
        # touching Kanboard so the reconciler can deterministically finish a
        # partial stop instead of allowing the dispatcher to revive the work.
        updated = self.repository.update_outcome(
            controlled.attempt_id, outcome="blocked", reason=str(reason)[:1000],
            updated_at=self.clock(),
        )
        work_error = None
        try:
            task = self.work.get_task(controlled.project, controlled.task_id)
            if task.get("status") not in {"done", "archived", "blocked"}:
                task = self.work.move_task(
                    controlled.project, controlled.task_id, "blocked",
                    expected_revision=str(task.get("revision")),
                )["task"]
                self.work.add_comment(
                    controlled.project, controlled.task_id,
                    f"Automatic execution stopped by operator: {str(reason)[:500]}\n"
                    f"Prefect run: {controlled.prefect_flow_run_ref}\n"
                    f"Session binding: {controlled.task_session_binding_id}",
                )
        except Exception as error:
            work_error = type(error).__name__
            task = {"id": controlled.task_id, "project": controlled.project,
                    "status": "unknown"}
        result = {"ok": True, "signal": "stopped", "task": task,
                  "attempt": updated.model_dump(mode="json"),
                  "partial": work_error is not None,
                  "work": ({"state": "rejected", "error": work_error}
                           if work_error else {"state": "applied"})}
        if self.messages is not None and task.get("status") == "blocked":
            self.messages.blocked(result, reason=reason)
        self._audit_control("stop", updated)
        return result

    def reconcile_operator_stop(self, attempt_id: str) -> dict:
        """Finish the Task/Session legs of an already-cancelled operator stop."""

        attempt = self._attempt(attempt_id)
        if attempt.outcome != "blocked" or attempt.control_mode != "human_control":
            return {"reconciled": False, "reason": "not_operator_stopped"}
        task = self.work.get_task(attempt.project, attempt.task_id)
        work_changed = False
        if task.get("status") not in {"done", "archived", "blocked"}:
            task = self.work.move_task(
                attempt.project, attempt.task_id, "blocked",
                expected_revision=str(task.get("revision")),
            )["task"]
            self.work.add_comment(
                attempt.project, attempt.task_id,
                f"Automatic execution stop reconciled: {str(attempt.outcome_reason or '')[:500]}\n"
                f"Prefect run: {attempt.prefect_flow_run_ref}\n"
                f"Session binding: {attempt.task_session_binding_id}",
            )
            work_changed = True
        session_state = "not_applicable"
        if attempt.task_session_binding_id:
            joined = self.task_sessions.get(attempt.task_session_binding_id)
            session = joined.get("session") if isinstance(joined, dict) else None
            session_ref = str((session or {}).get("ref") or "")
            status = str((session or {}).get("status") or "unknown").lower()
            if status in {"failed", "cancelled", "canceled", "stopped", "completed", "complete", "succeeded"}:
                session_state = "terminal"
            elif session_ref and self.session_stopper is not None:
                self.session_stopper(session_ref)
                session_state = "stop_accepted"
            else:
                session_state = "pending"
        result = {
            "reconciled": True, "task": task,
            "attempt": attempt.model_dump(mode="json"),
            "work_changed": work_changed, "session_state": session_state,
        }
        if self.messages is not None and task.get("status") == "blocked":
            self.messages.blocked(
                result, reason=str(attempt.outcome_reason or "Stopped by operator"),
            )
        return result

    def retry(self, attempt_id: str, expected_control_revision: int,
              expected_task_revision: str, *, reason: str = "Retry requested by operator") -> dict:
        """Return one latest blocked automatic Task to dispatcher admission.

        Retry never resumes a failed Flow.  It moves the Kanboard authority to
        ``todo``; the normal dispatcher then creates a new Attempt and Session
        while the blocked Attempt remains immutable history.
        """

        attempt = self._attempt(attempt_id)
        if attempt.control_revision != int(expected_control_revision):
            raise RuntimeError("automation control revision conflict")
        if attempt.outcome != "blocked":
            raise RuntimeError("only a blocked automatic Attempt can be retried")
        if attempt.control_mode not in {"automation_control", "human_control"}:
            raise RuntimeError("Attempt control transition is still in progress")
        latest = self.repository.list(attempt.project, attempt.task_id, limit=1)
        if not latest or latest[0].attempt_id != attempt.attempt_id:
            raise RuntimeError("only the latest Attempt can be retried")
        task = self.work.get_task(attempt.project, attempt.task_id)
        if task.get("status") != "blocked":
            raise RuntimeError("retry requires a blocked Task")
        if str(task.get("revision")) != str(expected_task_revision):
            raise RuntimeError("Task revision conflict")
        descriptor = self.work.task_execution(attempt.project, attempt.task_id)
        self._require_execution(descriptor)
        with self._attempt_execution(attempt, descriptor, upgrade=True):
            return self._retry_verified(attempt, task, reason, expected_task_revision)

    def _retry_verified(self, attempt: AutomationAttemptBinding, task: dict, reason: str,
                        expected_task_revision: str) -> dict:
        # A stopped Attempt remains durable history, but it must relinquish
        # human control before the Task becomes dispatchable.  Otherwise the
        # resident stop reconciler can race this move and put the freshly
        # retried Task back into ``blocked`` before its new Flow starts.
        if attempt.control_mode == "human_control":
            attempt = self.repository.update_control(
                attempt, mode="automation_control",
                expected_revision=attempt.control_revision, updated_at=self.clock(),
            )
        task = self.work.move_task(
            attempt.project, attempt.task_id, "todo",
            expected_revision=str(expected_task_revision),
        )["task"]
        self.work.add_comment(
            attempt.project, attempt.task_id,
            f"Automatic execution retry requested: {str(reason)[:500]}\n"
            f"Previous Prefect run: {attempt.prefect_flow_run_ref}\n"
            f"Previous Attempt: {attempt.attempt_id}",
        )
        self._audit_control("retry", attempt)
        return {
            "ok": True, "signal": "retry_requested", "task": task,
            "previous_attempt": attempt.model_dump(mode="json"),
            "next": "dispatcher will create a new Attempt after readiness checks",
        }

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
