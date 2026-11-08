"""Start or attach Omnigent Sessions from a Kanboard-authoritative Task."""

from __future__ import annotations

import hashlib
import json
import secrets
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal, Protocol

from hands.control.domain import (
    RuntimeCreateIntent,
    RuntimeSessionQuery,
    RuntimeSessionUsageView,
    RuntimeSessionView,
    runtime_mapping,
)
from oc_app.modules.work.api import WorkAPI
from oc_app.platform.invocation.permissions import require_permission

from .domain import TaskSessionBinding
from .policies import activation_receipt, task_collaboration_message
from .repository import TaskSessionRepository
from .version_admission import (
    VerifiedWorkerCapability,
    WorkerCapabilitySource,
    WorkerSelection,
    admitted_execution,
    freeze_admission,
    frozen_worker,
    is_managed_execution,
    require_supported_execution,
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class SessionProvider(Protocol):
    name: str
    def find_session_by_intent(self, intent_digest: str) -> RuntimeSessionView | None: ...
    def create_session(self, intent: RuntimeCreateIntent,
                       intent_digest: str) -> RuntimeSessionView: ...
    def ensure_initial_message(self, session_ref: str, message: str,
                               delivery_key: str) -> bool: ...
    def ensure_message(self, session_ref: str, message: str,
                       delivery_key: str, *, reconcile_unmarked: bool = False) -> str: ...
    def message_state(self, session_ref: str, delivery_key: str) -> str: ...
    def message_states(self, session_ref: str,
                       delivery_keys: tuple[str, ...]) -> dict[str, str]: ...
    def latest_turn_state(self, session_ref: str) -> str: ...
    def get_session(self, ref: str) -> RuntimeSessionView: ...
    def set_session_archived(self, ref: str, archived: bool) -> RuntimeSessionView: ...
    def get_session_usage(self, ref: str) -> RuntimeSessionUsageView: ...
    def list_sessions(self, query: RuntimeSessionQuery
                      ) -> tuple[list[RuntimeSessionView], str | None]: ...


@dataclass(frozen=True, slots=True)
class TaskSessionActor:
    principal_id: str
    founder: bool = False
    allowed_projects: tuple[str, ...] = ()
    permissions: frozenset[str] = frozenset()


@dataclass(slots=True)
class TaskSessionApplication:
    work: WorkAPI
    provider: SessionProvider
    repository: TaskSessionRepository
    actor: Callable[[], TaskSessionActor]
    clock: Callable[[], str] = _now
    workspace_resolver: Callable[[str], object] | None = None
    host_resolver: Callable[[str], str] | None = None
    session_owner: Callable[[TaskSessionActor, RuntimeSessionView], bool] | None = None
    access_authorize: Callable[[str, str], None] | None = None
    execution_support: WorkerCapabilitySource | None = None

    _create_lock = threading.Lock()

    def list(self, project: str, task_id: str, *, include_released: bool = False,
             limit: int = 100) -> dict:
        slug = self._authorize(project, "read")
        task = self.work.get_task(slug, task_id)
        return self.list_for_authorized_task(
            {**task, "project": str(task.get("project") or slug)},
            include_released=include_released, limit=limit,
        )

    def list_for_authorized_task(
        self, task: dict, *, include_released: bool = False, limit: int = 100,
    ) -> dict:
        """Read bindings after the caller already resolved the Work authority."""

        slug = self._authorize(str(task.get("project") or ""), "read")
        task_id = str(task.get("id") or "").strip()
        if not task_id:
            raise ValueError("authorized Task id is required")
        rows = self.repository.list(
            slug, task_id, include_released=include_released, limit=limit
        )
        return {"project": slug, "task_id": task_id, "count": len(rows),
                "bindings": [row.model_dump(mode="json") for row in rows]}

    def get(self, binding_id: str) -> dict:
        binding = self.repository.get(str(binding_id))
        if binding is None:
            raise KeyError(binding_id)
        self._authorize(binding.project, "read")
        live = self.provider.get_session(binding.provider_session_ref)
        usage = self.provider.get_session_usage(binding.provider_session_ref)
        return {
            "binding": binding.model_dump(mode="json"),
            "session": live.as_dict(),
            "usage": usage.as_dict(),
        }

    def continue_automatic(self, binding_id: str, message: str,
                           delivery_key: str) -> dict:
        """Idempotently continue one managed automatic Session in place."""

        binding = self.repository.get(str(binding_id))
        if binding is None:
            raise KeyError(binding_id)
        self._authorize(binding.project, "execute")
        if binding.origin != "automation" or binding.released_at is not None:
            raise PermissionError("only an active automatic Session can be continued")
        self.require_execution(
            (binding.collaboration_policy or {}).get("execution") or {},
        )
        execution = self.work.task_execution(binding.project, binding.task_id)
        self.require_execution(execution)
        if not callable(getattr(self.provider, "ensure_message", None)):
            raise RuntimeError("Omnigent Hands provider lacks recoverable message control")
        with self.binding_execution(binding, execution) as capability:
            self.check_worker_session(capability, binding.provider_session_ref)
            state = self.provider.ensure_message(
                binding.provider_session_ref, str(message), str(delivery_key),
                reconcile_unmarked=True,
            )
        if state not in {"posted", "pending", "responded", "failed"}:
            raise RuntimeError("Omnigent message delivery returned an invalid state")
        return {
            "binding": binding.model_dump(mode="json"),
            "delivery_state": state,
        }

    def automatic_delivery_state(
        self, binding_id: str, *, continuation_keys: tuple[str, ...] = (),
    ) -> dict:
        """Read the newest marked automatic turn without copying its content."""

        binding = self.repository.get(str(binding_id))
        if binding is None:
            raise KeyError(binding_id)
        self._authorize(binding.project, "read")
        if binding.origin != "automation" or binding.released_at is not None:
            raise PermissionError("only an active automatic Session has a turn marker")
        reader = getattr(self.provider, "message_state", None)
        reader_many = getattr(self.provider, "message_states", None)
        if not callable(reader) and not callable(reader_many):
            raise RuntimeError("Omnigent Hands provider lacks delivery-state reads")
        initial_key = hashlib.sha256(json.dumps({
            "schema": "oc.task-session-intent/1", "provider": self.provider.name,
            "project": binding.project, "task_id": binding.task_id,
            "idempotency_key": binding.idempotency_key,
        }, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        candidates = [("continuation", str(key)) for key in continuation_keys]
        candidates.append(("initial", initial_key))
        if callable(reader_many):
            states = reader_many(binding.provider_session_ref, tuple(key for _, key in candidates))
        elif callable(reader):
            states = {key: reader(binding.provider_session_ref, key) for _, key in candidates}
        else:
            raise RuntimeError("Omnigent Hands provider lacks delivery-state reads")
        if not isinstance(states, dict):
            raise TypeError("Omnigent delivery-state response must be a mapping")
        for kind, key in candidates:
            state = states.get(key)
            if state not in {"absent", "pending", "responded", "failed"}:
                raise RuntimeError("Omnigent delivery-state read returned an invalid state")
            if state != "absent":
                return {"kind": kind, "delivery_key": key, "state": state}
        fallback = getattr(self.provider, "latest_turn_state", None)
        if callable(fallback):
            state = fallback(binding.provider_session_ref)
            if state not in {"absent", "pending", "responded", "failed"}:
                raise RuntimeError("Omnigent latest-turn read returned an invalid state")
            if state != "absent":
                return {"kind": "transcript", "delivery_key": initial_key, "state": state}
        return {"kind": "initial", "delivery_key": initial_key, "state": "absent"}

    def activate(self, binding_id: str, expected_revision: int | None = None) -> dict:
        """Opt an attached human Session into the server-owned Task contract."""

        binding = self.repository.get(str(binding_id))
        if binding is None:
            raise KeyError(binding_id)
        self._authorize(binding.project, "execute")
        if binding.released_at is not None:
            raise RuntimeError("a released Task Session cannot enter collaboration")
        self.require_execution(
            (binding.collaboration_policy or {}).get("execution") or {},
        )
        execution = self.work.task_execution(binding.project, binding.task_id)
        self.require_execution(execution)
        with self.binding_execution(binding, execution) as capability:
            self.check_worker_session(capability, binding.provider_session_ref)
            if binding.collaboration_state == "active" or (
                binding.collaboration_state == "legacy_unknown" and binding.origin == "automation"
            ):
                return {"deduped": True, "binding": binding.model_dump(mode="json")}
            task = self.work.get_task(binding.project, binding.task_id)
            if task.get("status") in {"done", "archived"}:
                raise ValueError("a terminal Task cannot activate a Session")
            return self._activate_verified(binding, task, execution, capability, expected_revision)

    def _activate_verified(self, binding: TaskSessionBinding, task: dict, execution: dict,
                           capability: VerifiedWorkerCapability | None,
                           expected_revision: int | None) -> dict:
        prepared = self.work.prepare_context(binding.project, binding.task_id)
        receipt = freeze_admission(activation_receipt(
            task=task, context=prepared, execution=execution, automatic=False,
        ), execution, capability)
        previous = (binding.collaboration_policy or {}).get("worker_admission")
        if capability is not None and previous is not None:
            receipt["worker_admission"] = dict(previous)
            receipt["activation_worker_admission"] = capability.to_dict()
        message = task_collaboration_message(
            task, context_ref=str(prepared.get("context_ref") or ""),
            execution=execution, automatic=False,
        )
        delivery_key = hashlib.sha256(
            f"oc.task-session-activation/1:{binding.binding_id}".encode()
        ).hexdigest()
        state = self.provider.ensure_message(
            binding.provider_session_ref, message, delivery_key,
        )
        if state not in {"posted", "pending", "responded"}:
            raise RuntimeError("Omnigent message delivery returned an invalid state")
        updated = self.repository.activate(
            binding, policy=receipt, activated_at=self.clock(),
            expected_revision=expected_revision,
        )
        return {
            "deduped": state == "responded", "delivery_state": state,
            "binding": updated.model_dump(mode="json"), "context": prepared,
        }

    def candidates(self, project: str, task_id: str, *, limit: int = 100) -> dict:
        slug = self._authorize(project, "read")
        task = self.work.get_task(slug, task_id)
        values, next_cursor = self.provider.list_sessions(RuntimeSessionQuery(
            limit=max(1, min(int(limit), 200)), include_archived=False,
        ))
        rows = []
        actor = self.actor()
        for session in values:
            occupied = self.repository.by_session(self.provider.name, session.ref)
            if occupied is not None:
                if occupied.project not in set(actor.allowed_projects):
                    continue
            elif not self._owns_unbound_session(actor, session):
                continue
            rows.append({
                "ref": session.ref, "title": session.title,
                "agent_ref": session.agent_ref, "agent_name": session.agent_name,
                "host_ref": session.host_ref, "status": session.status,
                "updated_at": session.updated_at,
                "active_binding": occupied.model_dump(mode="json") if occupied else None,
                "selectable": occupied is None,
            })
        return {"project": slug, "task_id": str(task["id"]), "count": len(rows),
                "sessions": rows, "next_cursor": next_cursor}

    def attach(self, project: str, task_id: str, provider_session_ref: str,
               idempotency_key: str) -> dict:
        slug = self._authorize(project, "execute")
        task = self.work.get_task(slug, task_id)
        allocation = task.get("allocation")
        if allocation is not None and not isinstance(allocation, dict):
            raise TypeError("Task allocation must be a mapping")
        assignments = (allocation or {}).get("assignments", [])
        if not isinstance(assignments, list):
            raise TypeError("Task assignments must be a list")
        managed = any(isinstance(row, dict) and "graph_version" in row for row in assignments)
        execution = self.work.task_execution(slug, str(task["id"])) if managed else {}
        self.require_execution(execution)
        key = self._key(idempotency_key)
        existing = self.repository.by_key(slug, str(task["id"]), key)
        if existing is not None:
            self.require_execution(
                (existing.collaboration_policy or {}).get("execution") or {},
            )
            if is_managed_execution(execution) and provider_session_ref != existing.provider_session_ref:
                raise RuntimeError("idempotency_conflict: requested managed Session differs")
            with self.binding_execution(existing, execution):
                return {"deduped": True, "binding": existing.model_dump(mode="json")}
        if not all(callable(getattr(self.provider, operation, None)) for operation in (
            "find_session_by_intent", "create_session", "get_session",
            "get_session_usage",
        )):
            raise RuntimeError("Omnigent Hands provider is not enabled for Task Sessions")
        live = self.provider.get_session(str(provider_session_ref))
        occupied = self.repository.by_session(self.provider.name, live.ref)
        if occupied is not None:
            raise RuntimeError("Session already has an active Task binding")
        if not self._owns_unbound_session(self.actor(), live):
            raise PermissionError("Session is not owned by the current principal")
        with self.execution_boundary(execution, live.agent_ref or "", live.host_ref) as capability:
            self.check_worker_identity(capability, live)
            policy = freeze_admission({}, execution, capability) if capability is not None else None
            binding = self._binding(
                slug, task, live, key, agent_ref=live.agent_ref,
                origin="manual_attached", collaboration_policy=policy, active=False,
            )
            self.repository.put(binding)
        return {"deduped": False, "binding": binding.model_dump(mode="json"),
                "session": live.as_dict()}

    def start(
        self, project: str, task_id: str, idempotency_key: str, *,
        provider_agent_ref: str | None = None, provider_host_ref: str | None = None,
        workspace: str | None = None, initial_message: str | None = None,
        model_override: str | None = None, reasoning_effort: str | None = None,
        dispatch_initial: bool = True,
        origin: Literal["manual_created", "manual_attached", "automation", "legacy_unknown"] = "manual_created",
        runner_ref: str | None = None,
        runner_revision: int | None = None, attempt_ref: str | None = None,
    ) -> dict:
        slug = self._authorize(project, "execute")
        task = self.work.get_task(slug, task_id)
        if task.get("status") in {"done", "archived"}:
            raise ValueError("a terminal Task cannot start a new Session")
        execution = self.work.task_execution(slug, str(task["id"]))
        self.require_execution(execution)
        key = self._key(idempotency_key)
        existing = self.repository.by_key(slug, str(task["id"]), key)
        if existing is not None:
            self.require_execution(
                (existing.collaboration_policy or {}).get("execution") or {},
            )
            if is_managed_execution(execution):
                worker = frozen_worker(existing.collaboration_policy)
                if (provider_agent_ref is not None
                        and self._agent_ref(provider_agent_ref) != worker.agent_ref):
                    raise RuntimeError("idempotency_conflict: requested managed worker differs")
                if provider_host_ref is not None and provider_host_ref != worker.host_ref:
                    raise RuntimeError("idempotency_conflict: requested managed Host differs")
            with self.binding_execution(existing, execution):
                return {"deduped": True, "binding": existing.model_dump(mode="json")}

        agent_ref = self._agent_ref(provider_agent_ref)
        host_ref = str(provider_host_ref or "").strip() or None
        if (host_ref is None) != (workspace is None):
            raise ValueError("provider_host_ref and workspace must be supplied together")
        with self.execution_boundary(execution, agent_ref, host_ref) as capability:
            return self._start_verified(
                slug, task, key, execution, agent_ref, host_ref, workspace,
                initial_message, model_override, reasoning_effort, dispatch_initial,
                origin, runner_ref, runner_revision, attempt_ref, capability,
            )

    def _start_verified(
        self, slug: str, task: dict, key: str, execution: dict, agent_ref: str,
        host_ref: str | None, workspace: str | None, initial_message: str | None,
        model_override: str | None, reasoning_effort: str | None, dispatch_initial: bool,
        origin: Literal["manual_created", "manual_attached", "automation", "legacy_unknown"],
        runner_ref: str | None, runner_revision: int | None,
        attempt_ref: str | None, capability: VerifiedWorkerCapability | None,
    ) -> dict:
        prepared_context = self.work.prepare_context(slug, str(task["id"]))
        message = (task_collaboration_message(
            task,
            context_ref=str(
                prepared_context.get("context_ref") or task.get("context_ref") or ""
            ),
            execution=execution,
            initial_message=initial_message, automatic=origin == "automation",
        )
                   if dispatch_initial else None)
        policy_receipt = (
            activation_receipt(
                task=task, context=prepared_context, execution=execution,
                automatic=origin == "automation",
            ) if dispatch_initial else None
        )
        if capability is not None:
            policy_receipt = freeze_admission(policy_receipt or {}, execution, capability)
        intent = RuntimeCreateIntent(
            provider_agent_ref=agent_ref, executor_kind=agent_ref,
            title=str(task.get("title") or "Task")[:200],
            provider_host_ref=host_ref, workspace=workspace,
            model_override=model_override, reasoning_effort=reasoning_effort,
            initial_message=message,
            labels={
                "oc.origin": "automation" if origin == "automation" else "manual",
                "oc.project": slug, "oc.task": str(task["id"]),
                **({"oc.attempt": str(attempt_ref)} if attempt_ref else {}),
                **({"oc.runner": str(runner_ref)} if runner_ref else {}),
            },
        )
        # The provider recovery label follows the caller's idempotency identity,
        # not mutable Task content.  If OC crashes after upstream creation and
        # the Task is edited before retry, the same key must still adopt the
        # first Session instead of creating another one with a new digest.
        digest = hashlib.sha256(json.dumps({
            "schema": "oc.task-session-intent/1", "provider": self.provider.name,
            "project": slug, "task_id": str(task["id"]), "idempotency_key": key,
        }, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

        if not all(callable(getattr(self.provider, operation, None)) for operation in (
            "find_session_by_intent", "create_session", "ensure_initial_message",
        )):
            raise RuntimeError(
                "Omnigent Hands provider lacks recoverable Task Session control"
            )

        # The provider intent label recovers a crash after POST.  The lock only
        # serializes this process; the provider-side unique intent is the
        # cross-restart recovery fact without copying Session lifecycle state.
        with self._create_lock:
            existing = self.repository.by_key(slug, str(task["id"]), key)
            if existing is not None:
                with self.binding_execution(existing, execution):
                    pass
                return {"deduped": True, "binding": existing.model_dump(mode="json")}
            live = self.provider.find_session_by_intent(digest)
            recovered = live is not None
            if live is None:
                live = self.provider.create_session(intent, digest)
            self.check_worker_identity(capability, live)
            if message:
                # Session identity and first-turn delivery are two upstream
                # writes. Reconcile a stable delivery marker before publishing
                # the local binding so either crash point is safely retried.
                self.provider.ensure_initial_message(live.ref, message, digest)
            binding = self._binding(
                slug, task, live, key, agent_ref=agent_ref, origin=origin,
                runner_ref=runner_ref, runner_revision=runner_revision,
                collaboration_policy=policy_receipt,
                active=dispatch_initial,
            )
            try:
                self.repository.put(binding)
            except RuntimeError:
                adopted = self.repository.by_key(slug, str(task["id"]), key)
                if adopted is None:
                    raise
                binding = adopted
                recovered = True
        return {"deduped": recovered, "binding": binding.model_dump(mode="json"),
                "session": live.as_dict(), "context": prepared_context}

    def create_manual(
        self, project: str, task_id: str, idempotency_key: str, *,
        provider_agent_ref: str, provider_host_ref: str | None = None,
        workspace: str | None = None, dispatch_initial: bool = False,
        initial_message: str | None = None, model_override: str | None = None,
        reasoning_effort: str | None = None,
    ) -> dict:
        """Create a human-controlled Session; empty is the safe default."""

        require_permission(self.actor().permissions, "runtime.workbench")
        if provider_host_ref is None and workspace is None:
            if self.workspace_resolver is None or self.host_resolver is None:
                raise RuntimeError("Project workspace routing is unavailable")
            selected = self.workspace_resolver(project)
            value = runtime_mapping(selected)
            machine_ref = str(value.get("machine_ref") or "")
            workspace = str(value.get("workspace") or "")
            provider_host_ref = self.host_resolver(machine_ref)
        return self.start(
            project, task_id, idempotency_key,
            provider_agent_ref=provider_agent_ref,
            provider_host_ref=provider_host_ref, workspace=workspace,
            dispatch_initial=bool(dispatch_initial), initial_message=initial_message,
            model_override=model_override, reasoning_effort=reasoning_effort,
            origin="manual_created",
        )

    def release(self, binding_id: str, expected_revision: int | None = None) -> dict:
        binding = self.repository.get(str(binding_id))
        if binding is None:
            raise KeyError(binding_id)
        self._authorize(binding.project, "update")
        if binding.origin == "automation" and binding.released_at is None:
            raise PermissionError("an automatic Session binding cannot be released while managed")
        updated = self.repository.release(
            binding, self.clock(), expected_revision=expected_revision,
        )
        return {"ok": True, "binding": updated.model_dump(mode="json")}

    def _authorize(self, project: str, action: str = "read") -> str:
        slug = str(project or "").removeprefix("project://").strip()
        actor = self.actor()
        if not slug or "/" in slug:
            raise ValueError("project is invalid")
        require_permission(actor.permissions, "runtime.workbench")
        if slug not in set(actor.allowed_projects):
            raise PermissionError("Task Session is outside the authorized Project scope")
        if self.access_authorize is not None:
            self.access_authorize(slug, action)
        return slug

    def _owns_unbound_session(
        self, actor: TaskSessionActor, session: RuntimeSessionView,
    ) -> bool:
        """Require positive OC ownership evidence before adopting Provider state."""

        return bool(self.session_owner and self.session_owner(actor, session))

    def require_execution(self, execution: dict) -> None:
        require_supported_execution(execution, source=self.execution_support)

    def execution_boundary(self, execution: dict, agent_ref: str, host_ref: str | None,
                           *, prior: dict | None = None):
        worker = None
        if is_managed_execution(execution):
            if not host_ref:
                raise RuntimeError("unsupported: managed worker Host identity required")
            worker = WorkerSelection(self.provider.name, self._agent_ref(agent_ref), host_ref)
        return admitted_execution(execution, source=self.execution_support,
                                  worker=worker, prior=prior)

    def binding_execution(self, binding: TaskSessionBinding, execution: dict):
        policy = binding.collaboration_policy
        worker = (frozen_worker(policy) if is_managed_execution(execution)
                  or (policy is not None and "worker_admission" in policy) else None)
        return admitted_execution(execution, source=self.execution_support, worker=worker,
                                  prior=policy if worker is not None else None)

    @staticmethod
    def check_worker_identity(capability: VerifiedWorkerCapability | None,
                              session: RuntimeSessionView) -> None:
        if capability is not None and (
            session.provider, session.agent_ref, session.host_ref,
        ) != (
            capability.worker.provider, capability.worker.agent_ref, capability.worker.host_ref,
        ):
            raise RuntimeError("unsupported: Provider Session differs from admitted worker")

    def check_worker_session(self, capability: VerifiedWorkerCapability | None,
                             session_ref: str) -> None:
        if capability is not None:
            self.check_worker_identity(capability, self.provider.get_session(session_ref))

    @staticmethod
    def _key(value: str) -> str:
        key = str(value or "").strip()
        if not key or len(key) > 256:
            raise ValueError("idempotency_key is required and must be at most 256 characters")
        return key

    @staticmethod
    def _agent_ref(value: object) -> str:
        selected = str(value or "").strip()
        for prefix in ("omnigent-agent://", "agent://"):
            if selected.startswith(prefix):
                selected = selected.removeprefix(prefix)
        if not selected or not all(char.isalnum() or char in "._~-" for char in selected):
            raise ValueError("provider_agent_ref is required and must be an Omnigent Agent id")
        return selected

    def _binding(self, project: str, task: dict, session: RuntimeSessionView,
                 key: str, *, agent_ref: str | None,
                 origin: Literal["manual_created", "manual_attached", "automation", "legacy_unknown"],
                 runner_ref: str | None = None,
                 runner_revision: int | None = None,
                 collaboration_policy: dict | None = None,
                 active: bool | None = None) -> TaskSessionBinding:
        activated = bool(collaboration_policy) if active is None else active
        return TaskSessionBinding(
            binding_id=f"tsb_{secrets.token_hex(16)}", project=project,
            task_id=str(task["id"]), provider=self.provider.name,
            provider_session_ref=session.ref,
            provider_agent_ref=agent_ref or session.agent_ref,
            origin=origin,
            runner_ref=runner_ref, runner_revision=runner_revision,
            collaboration_state="active" if activated else "pending",
            collaboration_policy=collaboration_policy,
            activated_at=self.clock() if activated else None,
            idempotency_key=key, created_by=self.actor().principal_id,
            created_at=self.clock(),
        )


__all__ = ["TaskSessionActor", "TaskSessionApplication"]
