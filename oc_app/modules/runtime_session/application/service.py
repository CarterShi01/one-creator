"""Authorized Runtime Role use cases over a replaceable inventory provider."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
import secrets
from typing import Any

from ..domain import (
    ManagedSessionBinding, RuntimeBindingConflict, RuntimeChanges, RuntimeCreatedSession, RuntimeCreateIntent, RuntimeHostLink,
    RuntimeOrchestrationStep,
    RuntimeProviderError, RuntimeProviderInvalidResponse, RuntimeProviderRejected,
    RuntimeProviderNotFound, RuntimeProviderUnauthorized, RuntimeProviderUnavailable, RuntimeSessionIntent,
    RuntimeSessionOrchestration, RuntimeSessionQuery,
)
from .ports import RuntimeInventoryProvider, RuntimeRepository


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True, slots=True)
class RuntimeActor:
    principal_id: str
    founder: bool = False
    allowed_projects: tuple[str, ...] = ()


@dataclass(slots=True)
class RuntimeApplication:
    provider: RuntimeInventoryProvider
    actor: Callable[[], RuntimeActor]
    repository: RuntimeRepository | None = None
    clock: Callable[[], str] = _now
    machine_exists: Callable[[str], bool] | None = None
    machine_platform: Callable[[str], str] | None = None
    workitem_lookup: Callable[[str], dict] | None = None
    agent_spec_factory: Callable[..., Any] | None = None
    managed_create_mode: str = "disabled"

    def __post_init__(self) -> None:
        selected = str(self.managed_create_mode or "disabled").strip().lower()
        if selected not in {"disabled", "canary", "production"}:
            raise ValueError(
                "managed_create_mode must be disabled, canary, or production"
            )
        self.managed_create_mode = selected

    @staticmethod
    def _owner_ref(actor: RuntimeActor) -> str:
        return actor.principal_id if actor.principal_id.startswith("principal://") else f"principal://{actor.principal_id}"

    def _repository(self) -> RuntimeRepository:
        if self.repository is None:
            raise RuntimeError("runtime relationship repository is not configured")
        return self.repository

    @staticmethod
    def _project_slug(project_ref: str | None) -> str | None:
        if project_ref is None:
            return None
        if not project_ref.startswith("project://"):
            raise ValueError("project_ref must use project://")
        slug = project_ref.removeprefix("project://")
        if not slug or len(slug) > 128:
            raise ValueError("project_ref is invalid")
        return slug

    def _authorize_project(self, project_ref: str | None) -> RuntimeActor:
        current = self.actor()
        slug = self._project_slug(project_ref)
        if not current.founder and (slug is None or slug not in set(current.allowed_projects)):
            raise PermissionError("managed runtime relationship requires an authorized project")
        return current

    @staticmethod
    def _validate_business_refs(*, workitem_ref: str | None = None,
                                card_ref: str | None = None,
                                role_ref: str | None = None,
                                conversation_ref: str | None = None) -> None:
        for value, prefix, label in (
            (workitem_ref, "workitem://", "workitem_ref"),
            (card_ref, "card://", "card_ref"),
            (role_ref, "agent://", "role_ref"),
            (conversation_ref, "conversation://", "conversation_ref"),
        ):
            if value is not None and (not value.startswith(prefix) or len(value) > 256):
                raise ValueError(f"{label} must use {prefix}")

    def _authorize_inventory(self) -> RuntimeActor:
        current = self.actor()
        # Until M5 has ManagedSessionBinding project/owner authorization, a
        # global provider token must never become an all-session read oracle.
        if not current.founder:
            raise PermissionError("runtime inventory currently requires founder scope")
        return current

    def _failure(self, error: RuntimeProviderError, *, data=None) -> dict:
        return {
            "provider": self.provider.name,
            "availability": error.availability,
            "observed_at": None,
            "data": [] if data is None else data,
            "error": {"code": error.code, "message": str(error)},
        }

    def capabilities(self) -> dict:
        self._authorize_inventory()
        try:
            result = self.provider.capabilities().as_dict()
            provider_control = list(result.get("control") or ())
            bundled_ready = all((
                self.machine_platform, self.workitem_lookup, self.agent_spec_factory,
            ))
            create_available = self.managed_create_mode == "canary" or (
                self.managed_create_mode == "production" and bundled_ready
            )
            result["provider_control"] = provider_control
            result["control"] = [
                action for action in provider_control
                if action != "create" or create_available
            ]
            result["managed_create"] = {
                "mode": self.managed_create_mode,
                "available": create_available,
                "production_ready": self.managed_create_mode == "production" and bundled_ready,
                "policy_binding": "atomic-session-scoped-agent",
                "delivery_guarantee": "at-most-once-reconcile",
                "unknown_resolution": "operator",
                "gate": (
                    "session-scoped-bundle"
                    if self.managed_create_mode == "production" and bundled_ready else
                    "canary-at-most-once"
                    if self.managed_create_mode == "canary" else
                    "session-scoped-agent-compiler-required"
                    if self.managed_create_mode == "production" else
                    "disabled"
                ),
            }
            return result
        except RuntimeProviderError as error:
            return self._failure(error, data={})

    def hosts(self) -> dict:
        self._authorize_inventory()
        try:
            values = self.provider.list_hosts()
            observed = values[0].observed_at if values else self.provider.capabilities().observed_at
            return {"provider": self.provider.name, "availability": "available",
                    "observed_at": observed, "data": [item.as_dict() for item in values]}
        except RuntimeProviderError as error:
            return self._failure(error)

    def host(self, ref: str) -> dict:
        self._authorize_inventory()
        try:
            value = self.provider.get_host(ref)
            return value.as_dict()
        except RuntimeProviderError as error:
            return self._failure(error, data={})

    def harnesses(self, host_ref: str | None = None) -> dict:
        self._authorize_inventory()
        try:
            values = self.provider.list_harnesses(host_ref)
            observed = values[0].observed_at if values else self.provider.capabilities().observed_at
            return {"provider": self.provider.name, "availability": "available",
                    "observed_at": observed, "data": [item.as_dict() for item in values]}
        except RuntimeProviderError as error:
            return self._failure(error)

    def sessions(self, *, limit: int = 100, cursor: str | None = None,
                 include_archived: bool = False, kind: str = "any",
                 provider_project_ref: str | None = None) -> dict:
        self._authorize_inventory()
        query = RuntimeSessionQuery(
            limit=limit, cursor=cursor, include_archived=include_archived,
            kind=kind, provider_project_ref=provider_project_ref,  # type: ignore[arg-type]
        )
        try:
            values, next_cursor = self.provider.list_sessions(query)
            observed = values[0].observed_at if values else self.provider.capabilities().observed_at
            return {"provider": self.provider.name, "availability": "available",
                    "observed_at": observed, "data": [item.as_dict() for item in values],
                    "next_cursor": next_cursor}
        except RuntimeProviderError as error:
            return {**self._failure(error), "next_cursor": None}

    def session(self, ref: str) -> dict:
        self._authorize_inventory()
        try:
            return self.provider.get_session(ref).as_dict()
        except RuntimeProviderError as error:
            return self._failure(error, data={})

    def managed_session(self, binding_id: str) -> dict:
        """Read one Provider snapshot through an authorized OC relationship."""
        actor = self.actor()
        binding = self._repository().binding(self._owner_ref(actor), binding_id)
        if binding is None:
            raise KeyError("runtime binding")
        self._authorize_project(binding.project_ref)
        if binding.relationship == "released":
            raise RuntimeBindingConflict("released runtime binding is not controllable")
        if binding.relationship == "gone":
            return {
                "binding": binding.model_dump(mode="json"),
                "session": None, "availability": "unknown", "gone": True,
            }
        try:
            live = self.provider.get_session(binding.provider_session_ref)
        except RuntimeProviderNotFound:
            return {
                "binding": binding.model_dump(mode="json"),
                "session": None, "availability": "unknown", "gone": True,
            }
        except RuntimeProviderError as error:
            return {
                "binding": binding.model_dump(mode="json"),
                "session": None, "availability": error.availability,
                "error": {"code": error.code, "message": str(error)},
            }
        return {
            "binding": binding.model_dump(mode="json"),
            "session": live.as_dict(), "availability": live.availability,
            "gone": False,
        }

    def bindings(self, *, project_ref: str | None = None,
                 include_released: bool = False, limit: int = 200) -> dict:
        actor = self._authorize_project(project_ref) if project_ref else self.actor()
        if not actor.founder and project_ref is None:
            raise PermissionError("non-founder runtime binding queries require project_ref")
        rows = self._repository().bindings(
            self._owner_ref(actor), project_ref=project_ref,
            include_released=include_released, limit=limit,
        )
        return {"count": len(rows), "data": [row.model_dump(mode="json") for row in rows]}

    def create_orchestration(
        self, *, project_ref: str, workitem_ref: str, card_ref: str,
        developer_role_ref: str, reviewer_role_ref: str, fixer_role_ref: str,
        idempotency_key: str, max_fixer_rounds: int = 1,
    ) -> dict:
        """Create OC's business ordering ledger without starting a Session."""
        actor = self._authorize_project(project_ref)
        self._validate_business_refs(
            workitem_ref=workitem_ref, card_ref=card_ref,
            role_ref=developer_role_ref,
        )
        for role_ref in (reviewer_role_ref, fixer_role_ref):
            self._validate_business_refs(role_ref=role_ref)
        if len({developer_role_ref, reviewer_role_ref, fixer_role_ref}) != 3:
            raise ValueError("runtime orchestration requires three distinct Role refs")
        key = str(idempotency_key or "").strip()
        if not key or len(key) > 256:
            raise ValueError("idempotency_key is required and must be at most 256 characters")
        owner = self._owner_ref(actor)
        repository = self._repository()
        existing = repository.orchestration_by_idempotency(owner, key)
        requested = {
            "project_ref": project_ref, "workitem_ref": workitem_ref,
            "card_ref": card_ref, "developer_role_ref": developer_role_ref,
            "reviewer_role_ref": reviewer_role_ref, "fixer_role_ref": fixer_role_ref,
            "max_fixer_rounds": int(max_fixer_rounds),
        }
        if existing is not None:
            if any(getattr(existing, field) != value for field, value in requested.items()):
                raise RuntimeBindingConflict(
                    "runtime orchestration idempotency key belongs to another plan"
                )
            return {"created": False, "orchestration": existing.model_dump(mode="json")}
        if self.workitem_lookup is None:
            raise RuntimeProviderUnavailable(
                "runtime orchestration requires the authoritative WorkItem query"
            )
        workitem = self.workitem_lookup(workitem_ref)
        runtime = workitem.get("runtime") if isinstance(workitem.get("runtime"), dict) else {}
        board = str(runtime.get("board_ref") or "").removeprefix("kanban://")
        raw_card = card_ref.removeprefix("card://")
        card_board, separator, card_id = raw_card.rpartition("/")
        if (workitem.get("ref") != workitem_ref
                or workitem.get("project_ref") != project_ref
                or workitem.get("status") != "active"
                or not separator or not card_id or card_board != board):
            raise ValueError(
                "runtime orchestration requires an active authoritative WorkItem/Card"
            )
        execution = (
            workitem.get("execution_policy")
            if isinstance(workitem.get("execution_policy"), dict) else {}
        )
        allowed_roles = set(execution.get("allowed_role_refs") or ())
        if allowed_roles and not set((
            developer_role_ref, reviewer_role_ref, fixer_role_ref,
        )).issubset(allowed_roles):
            raise PermissionError("runtime orchestration Role is outside WorkItem policy")
        stamp = self.clock()
        value = RuntimeSessionOrchestration(
            orchestration_id=f"rto_{secrets.token_hex(16)}", owner_ref=owner,
            idempotency_key=key, created_at=stamp, updated_at=stamp,
            **requested,
        )
        repository.put_orchestration(value)
        return {"created": True, "orchestration": value.model_dump(mode="json")}

    def orchestration(self, orchestration_id: str) -> dict:
        actor = self.actor()
        value = self._repository().orchestration(
            self._owner_ref(actor), orchestration_id,
        )
        if value is None:
            raise KeyError("runtime orchestration")
        self._authorize_project(value.project_ref)
        return value.model_dump(mode="json")

    def orchestration_usage(self, orchestration_id: str) -> dict:
        """Aggregate live Provider usage across the ledger's bound Sessions."""
        actor = self.actor()
        owner = self._owner_ref(actor)
        repository = self._repository()
        value = repository.orchestration(owner, orchestration_id)
        if value is None:
            raise KeyError("runtime orchestration")
        self._authorize_project(value.project_ref)
        rows: list[dict] = []
        try:
            for step in value.steps:
                binding = repository.binding(owner, step.binding_id)
                if binding is None:
                    raise RuntimeBindingConflict(
                        "runtime orchestration usage binding is missing"
                    )
                usage = self.provider.get_session_usage(binding.provider_session_ref)
                if usage.session_ref != binding.provider_session_ref:
                    raise RuntimeProviderInvalidResponse(
                        "runtime orchestration usage Session disagrees with its binding"
                    )
                rows.append({
                    "step_key": step.step_key, "kind": step.kind,
                    "role_ref": step.role_ref, "binding_id": step.binding_id,
                    **usage.as_dict(),
                })
        except RuntimeProviderError as error:
            return {
                "schema_version": "oc.runtime-orchestration-usage/1",
                "orchestration_id": value.orchestration_id,
                "project_ref": value.project_ref, "workitem_ref": value.workitem_ref,
                "provider": self.provider.name, "authority": "provider-live-read",
                "availability": error.availability, "observed_at": None,
                "data": [], "totals": None,
                "error": {"code": error.code, "message": str(error)},
            }

        token_fields = (
            "input_tokens", "output_tokens", "total_tokens",
            "cache_read_input_tokens", "cache_creation_input_tokens",
        )

        def sum_known(field: str) -> int | None:
            known = [row[field] for row in rows if row.get(field) is not None]
            return sum(known) if known else None

        priced = [float(row["total_cost_usd"]) for row in rows
                  if row.get("total_cost_usd") is not None]
        observed = max((str(row["observed_at"]) for row in rows), default=self.clock())
        return {
            "schema_version": "oc.runtime-orchestration-usage/1",
            "orchestration_id": value.orchestration_id,
            "project_ref": value.project_ref, "workitem_ref": value.workitem_ref,
            "provider": self.provider.name, "authority": "provider-live-read",
            "availability": "available", "observed_at": observed,
            "data": rows,
            "totals": {
                **{field: sum_known(field) for field in token_fields},
                "total_cost_usd": round(math.fsum(priced), 12) if priced else None,
            },
            "coverage": {
                "sessions": len(rows), "priced_sessions": len(priced),
                "unpriced_sessions": len(rows) - len(priced),
                "token_reported_sessions": sum(
                    any(row.get(field) is not None for field in token_fields)
                    for row in rows
                ),
                "complete_pricing": len(priced) == len(rows),
            },
        }

    def orchestrations(self, *, project_ref: str | None = None,
                       workitem_ref: str | None = None,
                       include_released: bool = False,
                       limit: int = 200) -> dict:
        actor = self._authorize_project(project_ref) if project_ref else self.actor()
        if not actor.founder and project_ref is None:
            raise PermissionError("non-founder orchestration queries require project_ref")
        if workitem_ref is not None:
            self._validate_business_refs(workitem_ref=workitem_ref)
        rows = self._repository().orchestrations(
            self._owner_ref(actor), project_ref=project_ref,
            workitem_ref=workitem_ref, include_released=include_released,
            limit=limit,
        )
        return {"count": len(rows), "data": [row.model_dump(mode="json") for row in rows]}

    def append_orchestration_step(
        self, orchestration_id: str, *, expected_revision: int,
        step_key: str, kind: str, role_ref: str, binding_id: str,
        outcome: str, evidence_sha256: str,
        parent_step_key: str | None = None, attempt: int = 1,
    ) -> dict:
        actor = self.actor()
        owner = self._owner_ref(actor)
        repository = self._repository()
        current = repository.orchestration(owner, orchestration_id)
        if current is None:
            raise KeyError("runtime orchestration")
        self._authorize_project(current.project_ref)
        existing = next((row for row in current.steps if row.step_key == step_key), None)
        candidate = RuntimeOrchestrationStep(
            step_key=step_key, kind=kind, role_ref=role_ref,
            binding_id=binding_id, parent_step_key=parent_step_key,
            attempt=attempt, outcome=outcome, evidence_sha256=evidence_sha256,
            observed_at=self.clock(),
        )
        if existing is not None:
            same = existing.model_dump(exclude={"observed_at"}) == candidate.model_dump(
                exclude={"observed_at"}
            )
            if not same:
                raise RuntimeBindingConflict(
                    "runtime orchestration step key belongs to another result"
                )
            return {"deduped": True, "orchestration": current.model_dump(mode="json")}
        if current.revision != expected_revision:
            raise RuntimeBindingConflict("runtime orchestration revision conflict")
        if current.relationship != "active":
            raise RuntimeBindingConflict("released runtime orchestration cannot advance")
        if current.state != "active":
            raise RuntimeBindingConflict(
                f"runtime orchestration cannot advance while {current.state}"
            )
        binding = repository.binding(owner, binding_id)
        if binding is None:
            raise KeyError("runtime binding")
        if (binding.project_ref != current.project_ref
                or binding.workitem_ref != current.workitem_ref
                or binding.card_ref != current.card_ref
                or binding.role_ref != role_ref
                or binding.relationship == "released"):
            raise RuntimeBindingConflict(
                "runtime orchestration step binding disagrees with its business plan"
            )
        next_state = (
            "review-accepted"
            if candidate.kind == "reviewer" and candidate.outcome == "accepted"
            else "active"
        )
        payload = current.model_dump(mode="python")
        payload.update({
            "steps": [*current.steps, candidate], "state": next_state,
            "revision": current.revision + 1, "updated_at": self.clock(),
        })
        updated = RuntimeSessionOrchestration.model_validate(payload)
        repository.update_orchestration(updated, expected_revision=current.revision)
        return {"deduped": False, "orchestration": updated.model_dump(mode="json")}

    def close_orchestration(
        self, orchestration_id: str, *, expected_revision: int,
        outcome: str, workitem_acceptance_ref: str | None = None,
    ) -> dict:
        actor = self.actor()
        owner = self._owner_ref(actor)
        repository = self._repository()
        current = repository.orchestration(owner, orchestration_id)
        if current is None:
            raise KeyError("runtime orchestration")
        self._authorize_project(current.project_ref)
        if outcome not in {"workitem-accepted", "failed", "released"}:
            raise ValueError("runtime orchestration close outcome is invalid")
        # A Prefect task may lose the response after the CAS committed.  An
        # exact terminal replay must therefore converge even when it carries
        # the pre-commit revision; a different outcome still conflicts.
        if outcome == "released" and current.relationship == "released":
            return current.model_dump(mode="json")
        if (outcome == "failed" and current.state == "failed"
                and current.relationship == "active"
                and workitem_acceptance_ref is None):
            return current.model_dump(mode="json")
        if (outcome == "workitem-accepted"
                and current.state == "workitem-accepted"
                and current.relationship == "active"
                and current.workitem_acceptance_ref == workitem_acceptance_ref):
            return current.model_dump(mode="json")
        if current.revision != expected_revision:
            raise RuntimeBindingConflict("runtime orchestration revision conflict")
        if current.relationship != "active":
            raise RuntimeBindingConflict("runtime orchestration is already released")
        if outcome != "workitem-accepted" and workitem_acceptance_ref is not None:
            raise ValueError("only WorkItem acceptance can carry an acceptance receipt")
        if outcome == "workitem-accepted":
            if current.state != "review-accepted" or workitem_acceptance_ref is None:
                raise RuntimeBindingConflict(
                    "review acceptance and an independent WorkItem receipt are required"
                )
            state, relationship, released_at = "workitem-accepted", "active", None
        elif outcome == "failed":
            if current.state != "active":
                raise RuntimeBindingConflict(
                    "only an active runtime orchestration can be marked failed"
                )
            state, relationship, released_at = "failed", "active", None
        else:
            state, relationship, released_at = current.state, "released", self.clock()
        payload = current.model_dump(mode="python")
        payload.update({
            "state": state, "relationship": relationship,
            "workitem_acceptance_ref": (
                workitem_acceptance_ref
                if outcome == "workitem-accepted" else current.workitem_acceptance_ref
            ),
            "released_at": released_at, "revision": current.revision + 1,
            "updated_at": self.clock(),
        })
        updated = RuntimeSessionOrchestration.model_validate(payload)
        repository.update_orchestration(updated, expected_revision=current.revision)
        return updated.model_dump(mode="json")

    def bind_session(self, provider_session_ref: str, *, project_ref: str | None = None,
                     workitem_ref: str | None = None, card_ref: str | None = None,
                     role_ref: str | None = None, conversation_ref: str | None = None,
                     executor_kind: str | None = None, placement: dict | None = None,
                     autonomy: str = "interactive", idempotency_key: str) -> dict:
        actor = self._authorize_project(project_ref)
        # This operation adopts an already-existing Session through OC App's
        # cluster-level Provider credential.  Until Omnigent offers a
        # delegated per-principal ownership proof, project membership alone
        # must not let a caller claim a leaked/guessed Session id.
        if not actor.founder:
            raise PermissionError(
                "binding an existing Provider Session requires founder approval"
            )
        self._validate_business_refs(
            workitem_ref=workitem_ref, card_ref=card_ref,
            role_ref=role_ref, conversation_ref=conversation_ref,
        )
        owner = self._owner_ref(actor)
        repository = self._repository()
        key = str(idempotency_key or "").strip()
        if not key or len(key) > 256:
            raise ValueError("idempotency_key is required and must be at most 256 characters")
        existing = repository.binding_by_idempotency(owner, key)
        if existing is not None:
            if existing.provider_session_ref != provider_session_ref or existing.project_ref != project_ref:
                raise RuntimeBindingConflict("idempotency key already belongs to another runtime intent")
            return {"deduped": True, "binding": existing.model_dump(mode="json")}
        provider_existing = repository.binding_by_provider_ref(owner, self.provider.name, provider_session_ref)
        if provider_existing is not None:
            raise RuntimeBindingConflict("Provider Session is already bound with another idempotency key")

        # Existence and executor facts are read from the Provider at bind time;
        # no live state from this snapshot is persisted in the relationship.
        session = self.provider.get_session(provider_session_ref)
        selected_executor = str(executor_kind or session.harness or session.agent_name or "unknown").strip()
        if not selected_executor or len(selected_executor) > 128:
            raise ValueError("executor_kind is invalid")
        stamp = self.clock()
        binding = ManagedSessionBinding(
            binding_id=f"rtb_{secrets.token_hex(16)}",
            owner_ref=owner,
            provider=self.provider.name,
            provider_session_ref=session.ref,
            origin="manual-bound",
            project_ref=project_ref,
            workitem_ref=workitem_ref,
            card_ref=card_ref,
            role_ref=role_ref,
            conversation_ref=conversation_ref,
            executor_kind=selected_executor,
            placement=dict(placement or {}),
            autonomy=autonomy,
            idempotency_key=key,
            relationship="bound",
            created_at=stamp,
        )
        repository.put_binding(binding)
        return {"deduped": False, "binding": binding.model_dump(mode="json")}

    @staticmethod
    def _intent_digest(create: RuntimeCreateIntent, draft: dict) -> str:
        encoded = json.dumps(
            {"create": create.model_dump(mode="json"), "binding": draft},
            ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        ).encode()
        return hashlib.sha256(encoded).hexdigest()

    def _managed_agent_spec(
        self, owner_ref: str, *, project_ref: str, workitem_ref: str | None,
        card_ref: str | None, role_ref: str | None, executor_kind: str,
        provider_host_ref: str | None, model_override: str | None,
        reasoning_effort: str | None, filesystem_ceiling: str | None,
    ) -> Any | None:
        if not all((workitem_ref, card_ref, role_ref, provider_host_ref)):
            return None
        if not all((self.workitem_lookup, self.machine_platform, self.agent_spec_factory)):
            return None
        link = self._repository().host_link(
            owner_ref, self.provider.name, str(provider_host_ref),
        )
        if link is None:
            raise PermissionError(
                "automated Runtime Host must be explicitly linked to an OC Machine"
            )
        workitem = self.workitem_lookup(str(workitem_ref))
        platform = self.machine_platform(link.machine_ref)
        return self.agent_spec_factory(
            workitem, project_ref=project_ref, workitem_ref=str(workitem_ref),
            card_ref=str(card_ref), role_ref=str(role_ref), harness=executor_kind,
            machine_platform=platform, model=model_override,
            reasoning_effort=reasoning_effort,
            filesystem_ceiling=filesystem_ceiling,
        )

    def _intent_create_from_draft(self, intent: RuntimeSessionIntent) -> RuntimeCreateIntent:
        draft = dict(intent.binding_draft)
        placement = draft.get("placement") if isinstance(draft.get("placement"), dict) else {}
        spec = self._managed_agent_spec(
            intent.owner_ref, project_ref=str(draft.get("project_ref") or ""),
            workitem_ref=draft.get("workitem_ref"), card_ref=draft.get("card_ref"),
            role_ref=draft.get("role_ref"), executor_kind=str(draft.get("executor_kind") or ""),
            provider_host_ref=placement.get("provider_host_ref"),
            model_override=draft.get("model_override"),
            reasoning_effort=draft.get("reasoning_effort"),
            filesystem_ceiling=draft.get("filesystem_ceiling"),
        )
        if spec is None:
            raise RuntimeProviderUnavailable(
                "pending Runtime intent has no reproducible session-scoped AgentSpec"
            )
        if (draft.get("agent_spec_revision") != spec.revision
                or draft.get("agent_bundle_sha256") != spec.bundle_sha256
                or draft.get("agent_policy_revision") != spec.policy_revision):
            raise RuntimeProviderUnavailable("pending Runtime AgentSpec authority has drifted")
        return RuntimeCreateIntent(
            provider_agent_ref=None, executor_kind=str(draft["executor_kind"]),
            title=draft.get("title"), provider_host_ref=placement.get("provider_host_ref"),
            model_override=draft.get("model_override"),
            reasoning_effort=draft.get("reasoning_effort"),
            agent_bundle=spec.bundle, agent_bundle_sha256=spec.bundle_sha256,
            agent_spec_revision=spec.revision,
            agent_policy_revision=spec.policy_revision,
        )

    def _finalize_created_intent(self, intent: RuntimeSessionIntent,
                                 provider_session_ref: str) -> ManagedSessionBinding:
        repository = self._repository()
        draft = dict(intent.binding_draft)
        binding = ManagedSessionBinding(
            binding_id=f"rtb_{secrets.token_hex(16)}",
            owner_ref=intent.owner_ref,
            provider=intent.provider,
            provider_session_ref=provider_session_ref,
            origin="automated",
            project_ref=draft.get("project_ref"),
            workitem_ref=draft.get("workitem_ref"),
            card_ref=draft.get("card_ref"),
            role_ref=draft.get("role_ref"),
            conversation_ref=draft.get("conversation_ref"),
            executor_kind=str(draft["executor_kind"]),
            placement=dict(draft.get("placement") or {}),
            autonomy=str(draft.get("autonomy") or "autonomous"),
            agent_spec_revision=draft.get("agent_spec_revision"),
            policy_revision=draft.get("policy_revision"),
            provider_agent_ref=intent.provider_agent_ref,
            provider_agent_version=intent.provider_agent_version,
            agent_bundle_sha256=intent.agent_bundle_sha256,
            idempotency_key=intent.idempotency_key,
            relationship="bound",
            last_control_receipt={
                "action": "create", "outcome": "created",
                "provider_session_ref": provider_session_ref, "observed_at": self.clock(),
            },
            created_at=self.clock(),
        )
        selected, _ = repository.finalize_intent(
            binding, expected_revision=intent.revision, updated_at=self.clock(),
        )
        return selected

    def create_managed_session(
        self, provider_agent_ref: str | None, executor_kind: str, idempotency_key: str, *,
        project_ref: str, workitem_ref: str | None = None, card_ref: str | None = None,
        role_ref: str | None = None, conversation_ref: str | None = None,
        title: str | None = None, provider_host_ref: str | None = None,
        workspace: str | None = None, model_override: str | None = None,
        reasoning_effort: str | None = None, initial_message: str | None = None,
        autonomy: str = "autonomous",
        agent_spec_revision: str | None = None, policy_revision: str | None = None,
        filesystem_ceiling: str | None = None,
    ) -> dict:
        if self.managed_create_mode == "disabled":
            raise RuntimeProviderUnavailable(
                "managed Runtime Session create is disabled"
            )
        actor = self._authorize_project(project_ref)
        self._validate_business_refs(
            workitem_ref=workitem_ref, card_ref=card_ref,
            role_ref=role_ref, conversation_ref=conversation_ref,
        )
        owner = self._owner_ref(actor)
        key = str(idempotency_key or "").strip()
        if not key or len(key) > 256:
            raise ValueError("idempotency_key is required and must be at most 256 characters")
        spec = self._managed_agent_spec(
            owner, project_ref=project_ref, workitem_ref=workitem_ref,
            card_ref=card_ref, role_ref=role_ref, executor_kind=executor_kind,
            provider_host_ref=provider_host_ref, model_override=model_override,
            reasoning_effort=reasoning_effort,
            filesystem_ceiling=filesystem_ceiling,
        )
        if self.managed_create_mode == "production" and spec is None:
            raise RuntimeProviderUnavailable(
                "production managed create requires a session-scoped AgentSpec"
            )
        if spec is not None:
            if agent_spec_revision is not None and agent_spec_revision != spec.revision:
                raise ValueError("caller AgentSpec revision disagrees with OC authority")
            if policy_revision is not None and policy_revision != spec.policy_revision:
                raise ValueError("caller policy revision disagrees with OC authority")
        create = RuntimeCreateIntent(
            provider_agent_ref=provider_agent_ref, executor_kind=executor_kind,
            title=title, provider_host_ref=provider_host_ref, workspace=workspace,
            model_override=model_override, reasoning_effort=reasoning_effort,
            initial_message=initial_message if spec is None else None,
            agent_bundle=spec.bundle if spec is not None else None,
            agent_bundle_sha256=spec.bundle_sha256 if spec is not None else None,
            agent_spec_revision=spec.revision if spec is not None else None,
            agent_policy_revision=spec.policy_revision if spec is not None else None,
        )
        draft = {
            "project_ref": project_ref, "workitem_ref": workitem_ref, "card_ref": card_ref,
            "role_ref": role_ref, "conversation_ref": conversation_ref,
            "executor_kind": executor_kind,
            "placement": {"provider_host_ref": provider_host_ref} if provider_host_ref else {},
            "autonomy": autonomy,
            "agent_spec_revision": spec.revision if spec is not None else agent_spec_revision,
            "agent_bundle_sha256": spec.bundle_sha256 if spec is not None else None,
            "agent_policy_revision": spec.policy_revision if spec is not None else None,
            "agent_policy": spec.policy if spec is not None else None,
            "sandbox_type": spec.sandbox_type if spec is not None else None,
            "policy_revision": spec.policy_revision if spec is not None else policy_revision,
            "title": title, "model_override": model_override,
            "reasoning_effort": reasoning_effort,
            "filesystem_ceiling": filesystem_ceiling,
        }
        digest = self._intent_digest(create, draft)
        stamp = self.clock()
        if self.provider.name != "omnigent":
            raise RuntimeProviderUnavailable("Omnigent runtime provider is not enabled")
        candidate = RuntimeSessionIntent(
            owner_ref=owner, idempotency_key=key, intent_digest=digest,
            provider=self.provider.name, binding_draft=draft, dispatch_state="reserved",
            created_at=stamp, updated_at=stamp,
        )
        repository = self._repository()
        intent, _ = repository.reserve_intent(candidate)
        if intent.state == "bound" and intent.binding_id:
            binding = repository.binding(owner, intent.binding_id)
            if binding is None:
                raise RuntimeBindingConflict("bound runtime intent has no binding")
            return {"state": "bound", "deduped": True,
                    "binding": binding.model_dump(mode="json")}
        if intent.state == "failed":
            return {"state": "failed", "deduped": True,
                    "error": {"code": intent.last_error_code or "provider_rejected"}}
        if intent.provider_session_ref:
            if create.agent_bundle is not None and not intent.agent_bundle_sha256:
                verified = self.provider.verify_created_session(  # type: ignore[attr-defined]
                    intent.provider_session_ref, create,
                )
                intent = intent.model_copy(update={
                    "provider_agent_ref": verified.agent_ref,
                    "provider_agent_version": verified.agent_version,
                    "agent_bundle_sha256": verified.agent_bundle_sha256,
                })
            binding = self._finalize_created_intent(intent, intent.provider_session_ref)
            return {"state": "bound", "deduped": True,
                    "binding": binding.model_dump(mode="json")}

        # Always recover an orphan before any create.  Provider lookup happens
        # while the intent is still `reserved`; if the lookup itself fails, a
        # later caller may safely retry because no POST was authorized yet.
        recovered = self.provider.find_session_by_intent(intent.intent_digest)  # type: ignore[attr-defined]
        if recovered is not None:
            if create.agent_bundle is not None:
                verified = self.provider.verify_created_session(  # type: ignore[attr-defined]
                    recovered.ref, create,
                )
                intent = intent.model_copy(update={
                    "provider_agent_ref": verified.agent_ref,
                    "provider_agent_version": verified.agent_version,
                    "agent_bundle_sha256": verified.agent_bundle_sha256,
                })
            binding = self._finalize_created_intent(intent, recovered.ref)
            return {"state": "bound", "deduped": True, "reconciled": True,
                    "binding": binding.model_dump(mode="json")}

        # A durable CAS is the send fence.  Exactly one caller can move a
        # never-dispatched reservation to dispatching and perform POST.  Once
        # fenced, absence from a label scan is not proof that an earlier POST
        # failed (the response or label write may have been lost), so no caller
        # is allowed to re-POST.
        if intent.dispatch_state != "reserved":
            return {"state": "unknown", "deduped": True, "retry_safe": True,
                    "intent_digest": intent.intent_digest,
                    "resolution": "reconcile_or_operator"}
        dispatching = intent.model_copy(update={
            "dispatch_state": "dispatching", "revision": intent.revision + 1,
            "updated_at": self.clock(), "last_error_code": None,
        })
        try:
            repository.update_intent(dispatching, expected_revision=intent.revision)
        except RuntimeBindingConflict:
            concurrent = repository.intent(intent.owner_ref, intent.idempotency_key)
            if concurrent is None:
                raise
            return {"state": "unknown", "deduped": True, "retry_safe": True,
                    "intent_digest": concurrent.intent_digest,
                    "resolution": "reconcile_or_operator"}
        intent = dispatching
        try:
            created = self.provider.create_session(create, digest)  # type: ignore[attr-defined]
        except (RuntimeProviderUnavailable, RuntimeProviderInvalidResponse) as error:
            # The request may have committed upstream. Keep `requested`; a
            # retry/reconciler can only adopt by intent and must never re-POST.
            unknown = intent.model_copy(update={
                "dispatch_state": "unknown", "revision": intent.revision + 1,
                "updated_at": self.clock(), "last_error_code": error.code,
            })
            try:
                repository.update_intent(unknown, expected_revision=intent.revision)
            except RuntimeBindingConflict:
                pass
            return {"state": "unknown", "deduped": False, "retry_safe": True,
                    "intent_digest": digest,
                    "resolution": "reconcile_or_operator",
                    "error": {"code": error.code, "message": str(error)}}
        except (RuntimeProviderRejected, RuntimeProviderUnauthorized) as error:
            failed = intent.model_copy(update={
                "state": "failed", "dispatch_state": "committed",
                "revision": intent.revision + 1,
                "updated_at": self.clock(), "last_error_code": error.code,
            })
            repository.update_intent(failed, expected_revision=intent.revision)
            raise
        created_session = created.session if isinstance(created, RuntimeCreatedSession) else created
        created_intent = intent.model_copy(update={
            "state": "created", "dispatch_state": "committed",
            "provider_session_ref": created_session.ref,
            "provider_agent_ref": (
                created.agent_ref if isinstance(created, RuntimeCreatedSession) else None
            ),
            "provider_agent_version": (
                created.agent_version if isinstance(created, RuntimeCreatedSession) else None
            ),
            "agent_bundle_sha256": (
                created.agent_bundle_sha256 if isinstance(created, RuntimeCreatedSession) else None
            ),
            "revision": intent.revision + 1, "updated_at": self.clock(),
        })
        repository.update_intent(created_intent, expected_revision=intent.revision)
        binding = self._finalize_created_intent(created_intent, created_session.ref)
        return {"state": "bound", "deduped": False,
                "binding": binding.model_dump(mode="json")}

    def reconcile_intents(self, *, limit: int = 100) -> dict:
        actor = self.actor()
        if not actor.founder:
            raise PermissionError("runtime reconcile requires founder scope")
        repository = self._repository()
        results: list[dict] = []
        for intent in repository.pending_intents(provider=self.provider.name, limit=limit):
            try:
                bundled_create = (
                    self._intent_create_from_draft(intent)
                    if (intent.binding_draft or {}).get("agent_bundle_sha256") else None
                )
                provider_ref = intent.provider_session_ref
                if provider_ref is None:
                    recovered = self.provider.find_session_by_intent(intent.intent_digest)  # type: ignore[attr-defined]
                    if recovered is None:
                        results.append({"idempotency_key": intent.idempotency_key, "state": "pending"})
                        continue
                    provider_ref = recovered.ref
                if bundled_create is not None:
                    verified = self.provider.verify_created_session(  # type: ignore[attr-defined]
                        provider_ref, bundled_create,
                    )
                    intent = intent.model_copy(update={
                        "provider_agent_ref": verified.agent_ref,
                        "provider_agent_version": verified.agent_version,
                        "agent_bundle_sha256": verified.agent_bundle_sha256,
                    })
                binding = self._finalize_created_intent(intent, provider_ref)
                results.append({"idempotency_key": intent.idempotency_key, "state": "bound",
                                "binding_id": binding.binding_id})
            except RuntimeProviderError as error:
                results.append({"idempotency_key": intent.idempotency_key,
                                "state": "unknown", "error_code": error.code})
                break
        return {"count": len(results), "results": results}

    def reconcile_bindings(self, *, limit: int = 100) -> dict:
        """Mark bound relationships gone only on authoritative Provider 404.

        Transport/auth failures leave every relationship untouched. This is an
        explicit worker use case, never an implicit full scan on an HTTP read.
        """
        actor = self.actor()
        if not actor.founder:
            raise PermissionError("runtime binding reconciliation requires founder scope")
        owner = self._owner_ref(actor)
        rows = self._repository().bindings(
            owner, include_released=True, limit=max(1, min(int(limit), 500)),
        )
        results = []
        for current in rows:
            if current.relationship != "bound":
                continue
            try:
                self.provider.get_session(current.provider_session_ref)
                results.append({"binding_id": current.binding_id, "state": "bound"})
            except RuntimeProviderNotFound:
                updated = self._record_control(
                    current, action="reconcile", outcome="provider_not_found",
                    relationship="gone",
                )
                results.append({
                    "binding_id": updated.binding_id, "state": "gone",
                    "revision": updated.revision,
                })
            except RuntimeProviderError as error:
                results.append({
                    "binding_id": current.binding_id, "state": "unknown",
                    "error_code": error.code,
                })
                break
        return {"count": len(results), "results": results}

    def _controlled_binding(self, binding_id: str, expected_revision: int, *,
                            allow_gone: bool = False) -> ManagedSessionBinding:
        actor = self.actor()
        current = self._repository().binding(self._owner_ref(actor), binding_id)
        if current is None:
            raise KeyError("runtime binding")
        self._authorize_project(current.project_ref)
        allowed = {"bound", "gone"} if allow_gone else {"bound"}
        if current.relationship not in allowed:
            raise RuntimeBindingConflict(
                f"runtime binding cannot be controlled while {current.relationship}"
            )
        if current.revision != expected_revision:
            raise RuntimeBindingConflict("runtime binding revision conflict")
        return current

    def _record_control(self, current: ManagedSessionBinding, *, action: str,
                        outcome: str, relationship: str | None = None) -> ManagedSessionBinding:
        receipt = {
            "action": action, "outcome": outcome,
            "provider_session_ref": current.provider_session_ref,
            "observed_at": self.clock(),
        }
        updated = current.model_copy(update={
            "last_control_receipt": receipt,
            "relationship": relationship or current.relationship,
            "revision": current.revision + 1,
        })
        self._repository().update_binding(updated, expected_revision=current.revision)
        return updated

    def update_managed_session(self, binding_id: str, *, expected_revision: int,
                               title: str | None = None,
                               model_override: str | None = None,
                               reasoning_effort: str | None = None) -> dict:
        current = self._controlled_binding(binding_id, expected_revision)
        values = {key: value for key, value in {
            "title": title, "model_override": model_override,
            "reasoning_effort": reasoning_effort,
        }.items() if value is not None}
        changes = RuntimeChanges.model_validate(values)
        live = self.provider.update_session(current.provider_session_ref, changes)  # type: ignore[attr-defined]
        updated = self._record_control(current, action="update", outcome="updated")
        return {"binding": updated.model_dump(mode="json"), "session": live.as_dict()}

    def interrupt_managed_session(self, binding_id: str, *, expected_revision: int) -> dict:
        current = self._controlled_binding(binding_id, expected_revision)
        result = self.provider.interrupt_session(current.provider_session_ref)  # type: ignore[attr-defined]
        outcome = "queued" if result.get("queued") else "delivered"
        updated = self._record_control(current, action="interrupt", outcome=outcome)
        return {"binding": updated.model_dump(mode="json"), "control": result}

    def archive_managed_session(self, binding_id: str, *, expected_revision: int) -> dict:
        current = self._controlled_binding(binding_id, expected_revision)
        live = self.provider.archive_session(current.provider_session_ref)  # type: ignore[attr-defined]
        updated = self._record_control(current, action="archive", outcome="archived")
        return {"binding": updated.model_dump(mode="json"), "session": live.as_dict()}

    def delete_managed_session(self, binding_id: str, *, expected_revision: int) -> dict:
        if not self.actor().founder:
            raise PermissionError("deleting a managed runtime Session requires founder approval")
        current = self._controlled_binding(
            binding_id, expected_revision, allow_gone=True,
        )
        if current.relationship == "gone":
            return {"binding": current.model_dump(mode="json"), "deduped": True}
        try:
            result = self.provider.delete_session(current.provider_session_ref)  # type: ignore[attr-defined]
            outcome = "deleted"
        except RuntimeProviderNotFound:
            result = {"deleted": False, "provider_ref": current.provider_session_ref}
            outcome = "already_gone"
        updated = self._record_control(
            current, action="delete", outcome=outcome, relationship="gone",
        )
        return {"binding": updated.model_dump(mode="json"), "control": result}

    def release_binding(self, binding_id: str, *, expected_revision: int) -> dict:
        actor = self.actor()
        owner = self._owner_ref(actor)
        repository = self._repository()
        current = repository.binding(owner, binding_id)
        if current is None:
            raise KeyError("runtime binding")
        self._authorize_project(current.project_ref)
        if current.relationship == "released":
            return current.model_dump(mode="json")
        if current.revision != expected_revision:
            raise RuntimeBindingConflict("runtime binding revision conflict")
        updated = current.model_copy(update={
            "relationship": "released", "released_at": self.clock(),
            "revision": current.revision + 1,
        })
        repository.update_binding(updated, expected_revision=expected_revision)
        return updated.model_dump(mode="json")

    def host_links(self) -> dict:
        actor = self.actor()
        if not actor.founder:
            raise PermissionError("runtime Host links require founder scope")
        rows = self._repository().host_links(self._owner_ref(actor))
        return {"count": len(rows), "data": [row.model_dump(mode="json") for row in rows]}

    def link_host(self, provider_host_ref: str, machine_ref: str, *,
                  expected_revision: int | None = None) -> dict:
        actor = self.actor()
        if not actor.founder:
            raise PermissionError("runtime Host links require founder scope")
        owner = self._owner_ref(actor)
        repository = self._repository()
        # Identity is explicit. Hostname/IP/cwd inference is never accepted.
        if self.machine_exists is not None and not self.machine_exists(machine_ref):
            raise ValueError("machine_ref is not a declared OC Machine")
        self.provider.get_host(provider_host_ref)
        existing = repository.host_link(owner, self.provider.name, provider_host_ref)
        if existing is None:
            if expected_revision is not None:
                raise RuntimeBindingConflict("runtime Host link does not exist at expected revision")
            link = RuntimeHostLink(
                owner_ref=owner, provider=self.provider.name,
                provider_host_ref=provider_host_ref, machine_ref=machine_ref,
                paired_by=owner, created_at=self.clock(),
            )
            repository.put_host_link(link)
            return {"created": True, "link": link.model_dump(mode="json")}
        if existing.machine_ref == machine_ref:
            return {"created": False, "link": existing.model_dump(mode="json")}
        if expected_revision != existing.revision:
            raise RuntimeBindingConflict("repairing a Host link requires its expected revision")
        repaired = existing.model_copy(update={
            "machine_ref": machine_ref, "paired_by": owner,
            "revision": existing.revision + 1,
        })
        repository.update_host_link(repaired, expected_revision=existing.revision)
        return {"created": False, "repaired": True, "link": repaired.model_dump(mode="json")}


__all__ = ["RuntimeActor", "RuntimeApplication"]
