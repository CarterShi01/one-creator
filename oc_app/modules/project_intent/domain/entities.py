"""Typed Project Intent aggregate identity and local invariants."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


KINDS = ("intent", "constraint", "assumption", "decision", "evidence")
PREFIX = {"intent": "I", "constraint": "C", "assumption": "A", "decision": "D", "evidence": "E"}
NODE_ID = r"[ICADE]-[A-F0-9]{12}"
_SLUG = r"[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?"
_REF = re.compile(rf"^project-intent://(?P<project>{_SLUG})/(?P<node>{NODE_ID})$")


def parse_ref(ref: str) -> tuple[str, str]:
    match = _REF.fullmatch(ref)
    if not match:
        raise ValueError(f"invalid project-intent ref: {ref!r}")
    return match.group("project"), match.group("node")


def make_ref(project: str, node_id: str) -> str:
    ref = f"project-intent://{project.removeprefix('project://')}/{node_id}"
    parse_ref(ref)
    return ref


class IntentNode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref: str
    schema_version: Literal[1] = 1
    protocol: Literal["oc.project-intent/v1"] = "oc.project-intent/v1"
    node_id: str
    project_ref: str
    kind: Literal["intent", "constraint", "assumption", "decision", "evidence"]
    title: str = Field(min_length=1, max_length=160)
    body: str | None = Field(default=None, max_length=20_000)
    state: Literal["proposed", "accepted", "rejected", "superseded", "archived"] = "proposed"
    truth: Literal["unknown", "supported", "refuted"] | None = None
    refinement_mode: Literal["all", "any"] | None = None
    refined_by: list[str] = Field(default_factory=list, max_length=256)
    constrained_by: list[str] = Field(default_factory=list, max_length=256)
    supported_by: list[str] = Field(default_factory=list, max_length=256)
    conflicts_with: list[str] = Field(default_factory=list, max_length=256)
    supersedes: list[str] = Field(default_factory=list, max_length=256)
    ordinal: int = Field(default=1000, ge=0, le=999_999)
    created_by_ref: str
    created_at: str
    updated_at: str
    revision: int = Field(ge=1)

    @model_validator(mode="after")
    def local_invariants(self) -> "IntentNode":
        project, node = parse_ref(self.ref)
        if self.project_ref != f"project://{project}" or self.node_id != node or not node.startswith(PREFIX[self.kind] + "-"):
            raise ValueError("Intent node identity does not match ref/kind")
        if (self.kind == "assumption") != (self.truth is not None):
            raise ValueError("truth is required only on assumptions")
        if (self.kind == "intent") != (self.refinement_mode is not None):
            raise ValueError("refinement_mode is required only on intents")
        for links in (self.refined_by, self.constrained_by, self.supported_by, self.conflicts_with, self.supersedes):
            if self.ref in links or len(links) != len(set(links)):
                raise ValueError("Intent links must be unique and cannot point to self")
            for target in links:
                parse_ref(target)
        return self


__all__ = ["KINDS", "PREFIX", "IntentNode", "make_ref", "parse_ref"]
