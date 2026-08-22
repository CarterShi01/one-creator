"""WorkItem aggregate composed from the typed nested contracts."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from oc_app.models.context import ContextConfig

from .execution_policy import ExecutionPolicy
from .labels import Labels
from .ledger import LedgerEntry, validate_anchors
from .refs import parse_workitem_ref
from .runtime import RuntimeBinding


_WORK_UNIT = re.compile(r"^work://(?P<project>[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?)/(?P<unit>wi_[a-z0-9][a-z0-9._-]*-[a-z0-9][a-z0-9-]*)$")


class Ask(BaseModel):
    model_config = ConfigDict(extra="forbid")
    verbatim: str = Field(min_length=1, max_length=8000)
    premises: list[str] = Field(default_factory=list, max_length=32)
    not_this: list[str] = Field(default_factory=list, max_length=32)


class WorkItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref: str
    schema_version: Literal[1] = 1
    id: str
    project_ref: str
    title: str = Field(min_length=1, max_length=160)
    objective: str = Field(min_length=1, max_length=8000)
    goal_refs: list[str] = Field(default_factory=list, max_length=64)
    success_criteria: list[str] = Field(default_factory=list, max_length=64)
    constraints: list[str] = Field(default_factory=list, max_length=64)
    ask: Ask | None = None
    ledger: list[LedgerEntry] = Field(default_factory=list, max_length=512)
    labels: Labels
    context: ContextConfig
    execution_policy: ExecutionPolicy
    runtime: RuntimeBinding
    status: str = "active"
    created_by_ref: str = Field(pattern=r"^(?:principal|agent)://[A-Za-z0-9][A-Za-z0-9._~/-]{0,254}$")
    created_at: str
    updated_at: str
    revision: int = Field(ge=1)
    artifact_index_ref: str | None = Field(default=None, pattern=r"^work://[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?/wi_[a-z0-9][a-z0-9._-]*-[a-z0-9][a-z0-9-]*/artifact-index\.yaml$")
    planner_ref: str | None = Field(default=None, pattern=r"^agent://[A-Za-z0-9][A-Za-z0-9._~/-]{0,254}$")
    autonomy: Literal["mode-a", "mode-b"] | None = None

    @field_validator("goal_refs")
    @classmethod
    def valid_goal_refs(cls, refs: list[str]) -> list[str]:
        import re
        pattern = re.compile(r"^goal://[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")
        if len(refs) != len(set(refs)) or any(not pattern.fullmatch(ref) for ref in refs):
            raise ValueError("goal_refs must be unique stable Goal refs")
        return refs

    @model_validator(mode="after")
    def coherent(self) -> "WorkItem":
        project, identifier = parse_workitem_ref(self.ref)
        if self.project_ref != f"project://{project}" or self.id != identifier:
            raise ValueError("WorkItem ref/id/project_ref must agree")
        if self.status not in {"active", "accepted", "canceled"}:
            raise ValueError("invalid WorkItem status")
        if self.ask is not None and set(self.ask.not_this) & set(self.success_criteria):
            raise ValueError("ask.not_this cannot restate success_criteria")
        validate_anchors(self.ledger, success_criteria=self.success_criteria, constraints=self.constraints,
                         premises=self.ask.premises if self.ask else [], not_this=self.ask.not_this if self.ask else [])
        work_units = [binding.ref for binding in self.context.sources
                      if binding.id == "work-unit" and binding.kind == "work-unit"
                      and binding.required is True and not binding.disabled]
        if len(work_units) != 1 or work_units[0] is None:
            raise ValueError("WorkItem context requires exactly one required work-unit source")
        match = _WORK_UNIT.fullmatch(work_units[0])
        if match is None or match.group("project") != project or not match.group("unit").startswith(f"{identifier}-"):
            raise ValueError("WorkItem work-unit source must belong to its project and id")
        expected_board = f"kanban://{match.group('project')}/{match.group('unit')}"
        if self.runtime.board_ref != expected_board:
            raise ValueError("runtime.board_ref must use the WorkItem work-unit")
        if self.artifact_index_ref is not None and self.artifact_index_ref != f"{work_units[0]}/artifact-index.yaml":
            raise ValueError("artifact_index_ref must belong to the WorkItem work-unit")
        if self.status == "accepted":
            if self.runtime.binding_state != "bound" or not self.artifact_index_ref:
                raise ValueError("accepted WorkItem requires a bound root Card and artifact index")
        return self


__all__ = ["Ask", "WorkItem"]
