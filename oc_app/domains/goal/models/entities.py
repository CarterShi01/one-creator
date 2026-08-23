"""Ordinary Goal-domain values and single-value validation rules."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

# Context is one shared type across every domain (see
# docs/briefs/context-as-child-role-spec-and-plan.md invariant #7); the Goal
# domain re-exports it rather than keeping a divergent local copy.
from oc_app.models.context import ContextBinding, ContextConfig, ContextEnvironment


SLUG_PATTERN = r"^[a-z0-9](?:[a-z0-9._-]{0,30}[a-z0-9])?$"
HORIZON_PATTERN = r"^(\d{4}-Q[1-4]|\d{4}-\d{2}-\d{2})$"
TOKEN_PATTERN = r"^[a-z][a-z0-9_-]*$"
OWNER_PATTERN = r"^principal://[a-z][a-z0-9-]*$"

Slug = Annotated[str, Field(pattern=SLUG_PATTERN)]
Title = Annotated[str, Field(min_length=1, max_length=30)]
Why = Annotated[str, Field(min_length=10, max_length=500)]
Standard = Annotated[str, Field(min_length=5, max_length=300)]
Horizon = Annotated[str, Field(pattern=HORIZON_PATTERN)]
Criterion = Annotated[str, Field(min_length=5, max_length=200)]
FocusItem = Annotated[str, Field(min_length=1, max_length=200)]
ObjectName = Annotated[str, Field(pattern=r"^[A-Z][A-Za-z]{1,30}$")]
Criteria = Annotated[list[Criterion], Field(min_length=1)]
ObjectNames = Annotated[list[ObjectName], Field(min_length=1, max_length=12)]
Revision = Annotated[int, Field(ge=1)]
Budget = Annotated[int, Field(ge=0, le=100)]


class DomainValue(BaseModel):
    model_config = ConfigDict(extra="forbid")


def default_goal_context() -> ContextConfig:
    return ContextConfig(environment=ContextEnvironment(memory_scopes=["project"], inheritance=["project"]))


class ManagedValue(DomainValue):
    owner_ref: Annotated[str, Field(pattern=OWNER_PATTERN)]
    revision: Revision
    created_at: str
    updated_at: str


class Area(ManagedValue):
    slug: Slug
    title: Title
    why: Why
    budget: Budget = 0
    standard: Standard = "TODO(founder): define what healthy means"
    status: Literal["active", "paused", "archived"] = "paused"
    objects: ObjectNames = Field(default_factory=lambda: ["Note"])


class Goal(ManagedValue):
    slug: Slug
    area: Slug
    title: Title
    why: Why
    horizon: Horizon = "2099-Q4"
    success: Criteria = Field(default_factory=lambda: ["TODO(founder): define what success means"])
    status: Literal["active", "done", "dropped"] = "active"
    context: ContextConfig = Field(default_factory=default_goal_context)


class Focus(ManagedValue):
    main_thread: FocusItem
    week_top: list[FocusItem] = Field(default_factory=list)
    not_doing: list[FocusItem] = Field(default_factory=list)


__all__ = [
    "Area", "Budget", "ContextBinding", "ContextConfig", "ContextEnvironment", "Criteria", "Criterion",
    "Focus", "FocusItem", "Goal", "Horizon", "ObjectName", "ObjectNames", "Revision", "Slug",
    "Standard", "Title", "Why", "default_goal_context",
]
