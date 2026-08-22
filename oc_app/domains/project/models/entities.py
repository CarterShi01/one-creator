"""Project's persisted business entity, independent of controllers and SQLite."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from oc_app.models.context import ContextConfig, ContextEnvironment

from .components import ComponentsConfig, default_components


Slug = Annotated[str, Field(pattern=r"^[a-z0-9](?:[a-z0-9._-]{0,30}[a-z0-9])?$")]
Board = Annotated[str, Field(pattern=r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")]
Principal = Annotated[str, Field(pattern=r"^principal://[a-z][a-z0-9-]*$")]
Revision = Annotated[int, Field(ge=1)]
Member = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{0,30}[a-z0-9]$")]


def default_project_context() -> ContextConfig:
    return ContextConfig(environment=ContextEnvironment(
        memory_scopes=["project"], desk_policy="explicit-refs", notebook_policy="explicit-refs",
        inheritance=["goals"],
    ))


class Project(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: Slug
    title: Annotated[str, Field(min_length=1, max_length=80)]
    category: Annotated[str, Field(min_length=1)]
    area: Slug
    division: Slug | None = None
    exposure: Literal["private", "public"] = "private"
    goals: Annotated[list[Slug], Field(min_length=1)] | None = None
    members: Annotated[list[Member], Field(max_length=200)] | None = None
    description: Annotated[str, Field(min_length=1)]
    status: Literal["active", "paused", "archived"] = "active"
    board: Board | None = None
    context: ContextConfig = Field(default_factory=default_project_context)
    components: ComponentsConfig = Field(default_factory=default_components)
    owner_ref: Principal
    revision: Revision
    created_at: str
    updated_at: str

    @field_validator("members")
    @classmethod
    def unique_members(cls, value: list[str] | None) -> list[str] | None:
        if value is not None and len(value) != len(set(value)):
            raise ValueError("project members cannot contain duplicates")
        return value


__all__ = ["Project", "default_project_context"]
