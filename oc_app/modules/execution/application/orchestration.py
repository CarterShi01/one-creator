"""WorkExecution-owned multi-Session business orchestration use cases."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import math
import secrets

from ..domain import (
    ExecutionOrchestrationConflict, ExecutionOrchestrationStep,
    WorkExecutionOrchestration,
)
from .actor import ExecutionActor
from .ports import ExecutionOrchestrationRepository


@dataclass(slots=True)
class ExecutionOrchestrationApplication:
    repository: ExecutionOrchestrationRepository
    actor: Callable[[], ExecutionActor]
    clock: Callable[[], str]
    workitem_lookup: Callable[[str], dict]
    binding_lookup: Callable[[str, str], dict | None]
    session_usage: Callable[[str], dict]
    usage_provider_name: Callable[[], str]

    @staticmethod
    def _owner_ref(actor: ExecutionActor) -> str:
        return (
            actor.principal_id if actor.principal_id.startswith("principal://")
            else f"principal://{actor.principal_id}"
        )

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

    def _authorize_project(self, project_ref: str | None) -> ExecutionActor:
        current = self.actor()
        slug = self._project_slug(project_ref)
        if not current.founder and (slug is None or slug not in set(current.allowed_projects)):
            raise PermissionError("execution orchestration requires an authorized project")
        return current

    @staticmethod
    def _validate_refs(*, workitem_ref: str | None = None,
                       card_ref: str | None = None,
                       role_ref: str | None = None) -> None:
        for value, prefix, label in (
            (workitem_ref, "workitem://", "workitem_ref"),
            (card_ref, "card://", "card_ref"),
            (role_ref, "agent://", "role_ref"),
        ):
            if value is not None and (not value.startswith(prefix) or len(value) > 256):
                raise ValueError(f"{label} must use {prefix}")

    def create(
        self, *, project_ref: str, workitem_ref: str, card_ref: str,
        developer_role_ref: str, reviewer_role_ref: str, fixer_role_ref: str,
        idempotency_key: str, max_fixer_rounds: int = 1,
    ) -> dict:
        actor = self._authorize_project(project_ref)
        self._validate_refs(
            workitem_ref=workitem_ref, card_ref=card_ref,
            role_ref=developer_role_ref,
        )
        for role_ref in (reviewer_role_ref, fixer_role_ref):
            self._validate_refs(role_ref=role_ref)
        if len({developer_role_ref, reviewer_role_ref, fixer_role_ref}) != 3:
            raise ValueError("execution orchestration requires three distinct Role refs")
        key = str(idempotency_key or "").strip()
        if not key or len(key) > 256:
            raise ValueError("idempotency_key is required and must be at most 256 characters")
        owner = self._owner_ref(actor)
        existing = self.repository.orchestration_by_idempotency(owner, key)
        requested = {
            "project_ref": project_ref, "workitem_ref": workitem_ref,
            "card_ref": card_ref, "developer_role_ref": developer_role_ref,
            "reviewer_role_ref": reviewer_role_ref, "fixer_role_ref": fixer_role_ref,
            "max_fixer_rounds": int(max_fixer_rounds),
        }
        if existing is not None:
            if any(getattr(existing, field) != value for field, value in requested.items()):
                raise ExecutionOrchestrationConflict(
                    "execution orchestration idempotency key belongs to another plan"
                )
            return {"created": False, "orchestration": existing.model_dump(mode="json")}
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
                "execution orchestration requires an active authoritative WorkItem/Card"
            )
        execution = (
            workitem.get("execution_policy")
            if isinstance(workitem.get("execution_policy"), dict) else {}
        )
        allowed_roles = set(execution.get("allowed_role_refs") or ())
        if allowed_roles and not {
            developer_role_ref, reviewer_role_ref, fixer_role_ref,
        }.issubset(allowed_roles):
            raise PermissionError("execution orchestration Role is outside WorkItem policy")
        stamp = self.clock()
        value = WorkExecutionOrchestration(
            orchestration_id=f"rto_{secrets.token_hex(16)}", owner_ref=owner,
            idempotency_key=key, created_at=stamp, updated_at=stamp,
            **requested,
        )
        self.repository.put_orchestration(value)
        return {"created": True, "orchestration": value.model_dump(mode="json")}

    def get(self, orchestration_id: str) -> dict:
        actor = self.actor()
        value = self.repository.orchestration(
            self._owner_ref(actor), orchestration_id,
        )
        if value is None:
            raise KeyError("execution orchestration")
        self._authorize_project(value.project_ref)
        return value.model_dump(mode="json")

    def usage(self, orchestration_id: str) -> dict:
        actor = self.actor()
        owner = self._owner_ref(actor)
        value = self.repository.orchestration(owner, orchestration_id)
        if value is None:
            raise KeyError("execution orchestration")
        self._authorize_project(value.project_ref)
        rows: list[dict] = []
        provider_name = self.usage_provider_name()
        try:
            for step in value.steps:
                binding = self.binding_lookup(owner, step.binding_id)
                if binding is None:
                    raise ExecutionOrchestrationConflict(
                        "execution orchestration usage binding is missing"
                    )
                provider_ref = str(binding.get("provider_session_ref") or "")
                usage = self.session_usage(provider_ref)
                if usage.get("session_ref") != provider_ref:
                    raise ExecutionOrchestrationConflict(
                        "execution orchestration usage Session disagrees with its binding"
                    )
                rows.append({
                    "step_key": step.step_key, "kind": step.kind,
                    "role_ref": step.role_ref, "binding_id": step.binding_id,
                    **usage,
                })
        except ExecutionOrchestrationConflict:
            raise
        except RuntimeError as error:
            availability = str(getattr(error, "availability", "unknown"))
            return {
                "schema_version": "oc.execution-orchestration-usage/1",
                "orchestration_id": value.orchestration_id,
                "project_ref": value.project_ref, "workitem_ref": value.workitem_ref,
                "provider": provider_name, "authority": "provider-live-read",
                "availability": availability, "observed_at": None,
                "data": [], "totals": None,
                "error": {
                    "code": str(getattr(error, "code", "provider-error")),
                    "message": str(error),
                },
            }

        token_fields = (
            "input_tokens", "output_tokens", "total_tokens",
            "cache_read_input_tokens", "cache_creation_input_tokens",
        )

        def sum_known(field: str) -> int | None:
            known = [row[field] for row in rows if row.get(field) is not None]
            return sum(known) if known else None

        priced = [
            float(row["total_cost_usd"]) for row in rows
            if row.get("total_cost_usd") is not None
        ]
        observed = max((str(row["observed_at"]) for row in rows), default=self.clock())
        return {
            "schema_version": "oc.execution-orchestration-usage/1",
            "orchestration_id": value.orchestration_id,
            "project_ref": value.project_ref, "workitem_ref": value.workitem_ref,
            "provider": provider_name, "authority": "provider-live-read",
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

    def list(self, *, project_ref: str | None = None,
             workitem_ref: str | None = None,
             include_released: bool = False,
             limit: int = 200) -> dict:
        actor = self._authorize_project(project_ref) if project_ref else self.actor()
        if not actor.founder and project_ref is None:
            raise PermissionError("non-founder execution queries require project_ref")
        if workitem_ref is not None:
            self._validate_refs(workitem_ref=workitem_ref)
        rows = self.repository.orchestrations(
            self._owner_ref(actor), project_ref=project_ref,
            workitem_ref=workitem_ref, include_released=include_released,
            limit=limit,
        )
        return {"count": len(rows), "data": [row.model_dump(mode="json") for row in rows]}

    def append_step(
        self, orchestration_id: str, *, expected_revision: int,
        step_key: str, kind: str, role_ref: str, binding_id: str,
        outcome: str, evidence_sha256: str,
        parent_step_key: str | None = None, attempt: int = 1,
    ) -> dict:
        actor = self.actor()
        owner = self._owner_ref(actor)
        current = self.repository.orchestration(owner, orchestration_id)
        if current is None:
            raise KeyError("execution orchestration")
        self._authorize_project(current.project_ref)
        existing = next((row for row in current.steps if row.step_key == step_key), None)
        candidate = ExecutionOrchestrationStep(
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
                raise ExecutionOrchestrationConflict(
                    "execution orchestration step key belongs to another result"
                )
            return {"deduped": True, "orchestration": current.model_dump(mode="json")}
        if current.revision != expected_revision:
            raise ExecutionOrchestrationConflict("execution orchestration revision conflict")
        if current.relationship != "active":
            raise ExecutionOrchestrationConflict("released execution orchestration cannot advance")
        if current.state != "active":
            raise ExecutionOrchestrationConflict(
                f"execution orchestration cannot advance while {current.state}"
            )
        binding = self.binding_lookup(owner, binding_id)
        if binding is None:
            raise KeyError("hand binding")
        if (binding.get("project_ref") != current.project_ref
                or binding.get("workitem_ref") != current.workitem_ref
                or binding.get("card_ref") != current.card_ref
                or binding.get("role_ref") != role_ref
                or binding.get("relationship") == "released"):
            raise ExecutionOrchestrationConflict(
                "execution orchestration step binding disagrees with its business plan"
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
        updated = WorkExecutionOrchestration.model_validate(payload)
        self.repository.update_orchestration(updated, expected_revision=current.revision)
        return {"deduped": False, "orchestration": updated.model_dump(mode="json")}

    def close(
        self, orchestration_id: str, *, expected_revision: int,
        outcome: str, workitem_acceptance_ref: str | None = None,
    ) -> dict:
        actor = self.actor()
        owner = self._owner_ref(actor)
        current = self.repository.orchestration(owner, orchestration_id)
        if current is None:
            raise KeyError("execution orchestration")
        self._authorize_project(current.project_ref)
        if outcome not in {"workitem-accepted", "failed", "released"}:
            raise ValueError("execution orchestration close outcome is invalid")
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
            raise ExecutionOrchestrationConflict("execution orchestration revision conflict")
        if current.relationship != "active":
            raise ExecutionOrchestrationConflict("execution orchestration is already released")
        if outcome != "workitem-accepted" and workitem_acceptance_ref is not None:
            raise ValueError("only WorkItem acceptance can carry an acceptance receipt")
        if outcome == "workitem-accepted":
            if current.state != "review-accepted" or workitem_acceptance_ref is None:
                raise ExecutionOrchestrationConflict(
                    "review acceptance and an independent WorkItem receipt are required"
                )
            state, relationship, released_at = "workitem-accepted", "active", None
        elif outcome == "failed":
            if current.state != "active":
                raise ExecutionOrchestrationConflict(
                    "only an active execution orchestration can be marked failed"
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
        updated = WorkExecutionOrchestration.model_validate(payload)
        self.repository.update_orchestration(updated, expected_revision=current.revision)
        return updated.model_dump(mode="json")


__all__ = ["ExecutionOrchestrationApplication"]
