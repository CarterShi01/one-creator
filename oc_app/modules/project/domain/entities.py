"""Project's persisted business entity, independent of controllers and SQLite."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .features import ProjectFeatures, default_project_features
from .document_policy import ProjectDocumentPolicy, default_document_policy


Slug = Annotated[str, Field(pattern=r"^[a-z0-9](?:[a-z0-9._-]{0,30}[a-z0-9])?$")]
Board = Annotated[str, Field(pattern=r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")]
Principal = Annotated[str, Field(pattern=r"^principal://[a-z][a-z0-9-]*$")]
Revision = Annotated[int, Field(ge=1)]
Member = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{0,30}[a-z0-9]$")]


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
    # ``components`` is the persisted/API field retained for compatibility;
    # its domain type is explicitly ProjectFeatures so it cannot be confused
    # with a UI component, Deployed Unit, External Runtime, or Managed Unit.
    components: ProjectFeatures = Field(default_factory=default_project_features)
    document_policy: ProjectDocumentPolicy = Field(default_factory=default_document_policy)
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


__all__ = ["Project"]
