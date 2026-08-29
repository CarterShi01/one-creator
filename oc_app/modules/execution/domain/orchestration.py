"""Business ordering for a WorkExecution that spans multiple Hand Sessions."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ExecutionOrchestrationConflict(RuntimeError):
    """A CAS, identity, binding or terminal-state conflict."""


class ExecutionOrchestrationStep(BaseModel):
    """One immutable, content-free result edge in a multi-Session execution."""

    model_config = ConfigDict(extra="forbid")

    step_key: str = Field(pattern=r"^[a-z][a-z0-9._-]{0,63}$")
    kind: Literal["developer", "reviewer", "fixer"]
    role_ref: str = Field(pattern=r"^agent://[A-Za-z0-9][A-Za-z0-9._~/-]{0,254}$")
    binding_id: str = Field(pattern=r"^rtb_[a-f0-9]{32}$")
    parent_step_key: str | None = Field(
        default=None, pattern=r"^[a-z][a-z0-9._-]{0,63}$",
    )
    attempt: int = Field(default=1, ge=1, le=20)
    outcome: Literal["produced", "accepted", "changes-requested", "failed", "cancelled"]
    evidence_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    observed_at: str

    @model_validator(mode="after")
    def outcome_matches_role(self) -> "ExecutionOrchestrationStep":
        allowed = {
            "developer": {"produced", "failed", "cancelled"},
            "reviewer": {"accepted", "changes-requested", "failed", "cancelled"},
            "fixer": {"produced", "failed", "cancelled"},
        }
        if self.outcome not in allowed[self.kind]:
            raise ValueError("execution orchestration outcome is invalid for this step kind")
        return self


class WorkExecutionOrchestration(BaseModel):
    """OC business ordering; Hands and Prefect retain their own runtime facts."""

    model_config = ConfigDict(extra="forbid")

    # Keep the serialized version during W1 so existing rows/checkpoints remain
    # readable. W4 changes physical ownership and can version the document with
    # an explicit data migration.
    schema_version: Literal["oc.runtime-session-orchestration/1"] = (
        "oc.runtime-session-orchestration/1"
    )
    orchestration_id: str = Field(pattern=r"^rto_[a-f0-9]{32}$")
    owner_ref: str = Field(min_length=3, max_length=256)
    project_ref: str = Field(pattern=r"^project://[A-Za-z0-9][A-Za-z0-9._~/-]{0,246}$")
    workitem_ref: str = Field(pattern=r"^workitem://[A-Za-z0-9][A-Za-z0-9._~/-]{0,245}$")
    card_ref: str = Field(pattern=r"^card://[A-Za-z0-9][A-Za-z0-9._~:/-]{0,249}$")
    developer_role_ref: str = Field(pattern=r"^agent://[A-Za-z0-9][A-Za-z0-9._~/-]{0,254}$")
    reviewer_role_ref: str = Field(pattern=r"^agent://[A-Za-z0-9][A-Za-z0-9._~/-]{0,254}$")
    fixer_role_ref: str = Field(pattern=r"^agent://[A-Za-z0-9][A-Za-z0-9._~/-]{0,254}$")
    max_fixer_rounds: int = Field(default=1, ge=0, le=5)
    state: Literal["active", "review-accepted", "workitem-accepted", "failed"] = "active"
    relationship: Literal["active", "released"] = "active"
    steps: list[ExecutionOrchestrationStep] = Field(default_factory=list, max_length=64)
    workitem_acceptance_ref: str | None = Field(
        default=None, pattern=r"^record://[A-Za-z0-9][A-Za-z0-9._~:/-]{0,247}$",
    )
    idempotency_key: str = Field(min_length=1, max_length=256)
    revision: int = Field(default=1, ge=1)
    created_at: str
    updated_at: str
    released_at: str | None = None

    @model_validator(mode="after")
    def graph_is_ordered_and_bounded(self) -> "WorkExecutionOrchestration":
        by_key: dict[str, ExecutionOrchestrationStep] = {}
        bindings: set[str] = set()
        expected_attempts = {"developer": 0, "reviewer": 0, "fixer": 0}
        for step in self.steps:
            if step.step_key in by_key or step.binding_id in bindings:
                raise ValueError("execution orchestration step and binding identities must be unique")
            expected_attempts[step.kind] += 1
            if step.attempt != expected_attempts[step.kind]:
                raise ValueError("execution orchestration attempts must be contiguous per kind")
            expected_role = {
                "developer": self.developer_role_ref,
                "reviewer": self.reviewer_role_ref,
                "fixer": self.fixer_role_ref,
            }[step.kind]
            if step.role_ref != expected_role:
                raise ValueError("execution orchestration step role disagrees with its plan")
            parent = by_key.get(step.parent_step_key or "")
            if step.kind == "developer":
                if step.parent_step_key is not None:
                    raise ValueError("developer step cannot have a parent")
                previous = [row for row in by_key.values() if row.kind == "developer"]
                if previous and previous[-1].outcome not in {"failed", "cancelled"}:
                    raise ValueError("developer retry requires a failed prior attempt")
            elif step.kind == "reviewer":
                if parent is None or parent.kind not in {"developer", "fixer"} or parent.outcome != "produced":
                    raise ValueError("reviewer must follow produced developer/fixer evidence")
            elif parent is None or parent.kind != "reviewer" or parent.outcome != "changes-requested":
                raise ValueError("fixer must follow a reviewer changes-requested decision")
            by_key[step.step_key] = step
            bindings.add(step.binding_id)
        fixer_rounds = {step.parent_step_key for step in self.steps if step.kind == "fixer"}
        if len(fixer_rounds) > self.max_fixer_rounds:
            raise ValueError("execution orchestration exceeded its fixer-round ceiling")
        accepted = bool(
            self.steps and self.steps[-1].kind == "reviewer"
            and self.steps[-1].outcome == "accepted"
        )
        if self.state in {"review-accepted", "workitem-accepted"} and not accepted:
            raise ValueError("execution orchestration acceptance requires the latest reviewer decision")
        if self.state == "workitem-accepted" and self.workitem_acceptance_ref is None:
            raise ValueError("WorkItem acceptance requires an independent OC receipt")
        if self.workitem_acceptance_ref is not None and self.state != "workitem-accepted":
            raise ValueError("WorkItem acceptance receipt cannot imply another state")
        if self.relationship == "released" and self.released_at is None:
            raise ValueError("released execution orchestration requires released_at")
        if self.relationship == "active" and self.released_at is not None:
            raise ValueError("active execution orchestration cannot have released_at")
        return self


__all__ = [
    "ExecutionOrchestrationConflict", "ExecutionOrchestrationStep",
    "WorkExecutionOrchestration",
]
