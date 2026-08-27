"""Frozen preview contract and recoverable process state for Adoption."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


Action = Literal[
    "reuse_area", "create_area", "reuse_goal", "create_goal", "update_goal",
    "link_project", "create_project", "update_project", "create_intent",
    "update_intent", "link_intents", "accept_intent", "create_workitem",
    "update_workitem", "append_project_memory", "bind_project", "skip_evidence",
]
Confidence = Literal["high", "medium", "low"]
RunState = Literal[
    "started", "scanned", "staged", "awaiting_review", "approved", "validating",
    "needs_rebase", "applying", "awaiting_local_finalize", "failed_retriable",
    "finalizing", "finalized", "aborted",
]


class AdoptionOperation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operation_id: str = Field(pattern=r"^op_[a-f0-9]{32}$")
    action: Action
    target_ref: str | None = Field(default=None, max_length=300)
    payload: dict = Field(default_factory=dict)
    expected_revision: int | None = Field(default=None, ge=1)
    evidence_refs: list[str] = Field(default_factory=list, max_length=100)
    reason: str = Field(min_length=1, max_length=1_000)
    confidence: Confidence
    alternatives: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("evidence_refs")
    @classmethod
    def evidence_is_unique(cls, value: list[str]) -> list[str]:
        if len(value) != len(set(value)):
            raise ValueError("evidence_refs must be unique")
        return value


class AdoptionPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["oc.adoption.plan/1"] = "oc.adoption.plan/1"
    plan_id: str = Field(pattern=r"^ap_[a-f0-9]{32}$")
    run_id: str = Field(pattern=r"^ar_[a-f0-9]{32}$")
    candidate_cursor_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    operations: list[AdoptionOperation] = Field(min_length=1, max_length=500)
    scan_summary: dict = Field(default_factory=dict)
    plan_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    staged_at: str

    @model_validator(mode="after")
    def operation_ids_are_unique(self) -> "AdoptionPlan":
        values = [item.operation_id for item in self.operations]
        if len(values) != len(set(values)):
            raise ValueError("operation_id must be unique within a plan")
        projects = [item for item in self.operations
                    if item.action in {"link_project", "create_project", "update_project"}]
        if len(projects) != 1:
            raise ValueError("every Adoption preview must reconcile exactly one Project")
        if sum(item.action == "bind_project" for item in self.operations) != 1:
            raise ValueError("every Adoption preview must contain exactly one bind_project operation")
        binding = next(item for item in self.operations if item.action == "bind_project")
        if binding.target_ref != projects[0].target_ref:
            raise ValueError("bind_project must target the reconciled Project")
        return self


class AdoptionRun(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(pattern=r"^ar_[a-f0-9]{32}$")
    owner_ref: str = Field(pattern=r"^principal://[a-z][a-z0-9-]*$")
    source_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    machine_ref: str = Field(pattern=r"^machine://[a-z0-9][a-z0-9._-]*$")
    root_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    state: RunState = "started"
    candidate_cursor_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    scan_summary: dict = Field(default_factory=dict)
    plan: AdoptionPlan | None = None
    abort_reason: str | None = Field(default=None, max_length=500)
    operation_receipts: list[dict] = Field(default_factory=list)
    binding: dict | None = None
    server_checkpoint: dict | None = None
    revision: int = Field(ge=1)
    created_at: str
    updated_at: str


__all__ = ["Action", "AdoptionOperation", "AdoptionPlan", "AdoptionRun", "RunState"]
