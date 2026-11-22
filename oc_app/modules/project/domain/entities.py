"""Project's persisted business entity, independent of controllers and SQLite."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


Slug = Annotated[str, Field(pattern=r"^[a-z0-9](?:[a-z0-9._-]{0,30}[a-z0-9])?$")]
# ``project=none`` selects Tasks without a Project (ADR 0156).
RESERVED_SLUGS = frozenset({"none"})
Principal = Annotated[str, Field(pattern=r"^principal://[a-z][a-z0-9-]*$")]
Revision = Annotated[int, Field(ge=1)]
Tag = Annotated[
    str,
    Field(
        min_length=1,
        max_length=64,
        pattern=r"^[a-z0-9](?:[a-z0-9._-]{0,30}[a-z0-9])?(?::[a-z0-9](?:[a-z0-9._-]{0,30}[a-z0-9])?)?$",
    ),
]
ProjectType = Annotated[
    str,
    Field(
        min_length=1,
        max_length=32,
        pattern=r"^[a-z0-9](?:[a-z0-9._-]{0,30}[a-z0-9])?$",
    ),
]


class Project(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: Slug
    title: Annotated[str, Field(min_length=1, max_length=80)]
    parent: Slug | None = None
    types: Annotated[list[ProjectType], Field(max_length=16)] = Field(default_factory=list)
    tags: Annotated[list[Tag], Field(max_length=64)] = Field(default_factory=list)
    exposure: Literal["private", "public"] = "private"
    description: Annotated[str, Field(min_length=1)]
    status: Literal["active", "paused", "archived"] = "active"
    owner_ref: Principal
    revision: Revision
    created_at: str
    updated_at: str

    @model_validator(mode="before")
    @classmethod
    def drop_retired_document_policy(cls, value):
        # The per-genre document policy was removed in 2026-11; rows written
        # before still carry it and lose it on their next write.
        if isinstance(value, dict) and "document_policy" in value:
            value = {key: item for key, item in value.items() if key != "document_policy"}
        return value

    @field_validator("tags")
    @classmethod
    def unique_sorted_tags(cls, value: list[str]) -> list[str]:
        if len(value) != len(set(value)):
            raise ValueError("project tags cannot contain duplicates")
        if value != sorted(value):
            raise ValueError("project tags must use stable lexical order")
        return value

    @field_validator("types")
    @classmethod
    def unique_sorted_types(cls, value: list[str]) -> list[str]:
        if len(value) != len(set(value)):
            raise ValueError("project types cannot contain duplicates")
        if value != sorted(value):
            raise ValueError("project types must use stable lexical order")
        return value

    @model_validator(mode="after")
    def parent_is_not_self(self) -> "Project":
        if self.parent == self.slug:
            raise ValueError("a Project cannot be its own parent")
        if self.slug in RESERVED_SLUGS:
            raise ValueError(f"'{self.slug}' is reserved (Work filters Tasks without a Project by it)")
        return self


__all__ = ["Project", "ProjectType", "Tag"]
