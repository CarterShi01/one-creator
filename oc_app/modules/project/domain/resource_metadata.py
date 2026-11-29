"""Project-owned classification, provenance and exact-body curation evidence."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ResourceCuration(BaseModel):
    model_config = ConfigDict(extra="forbid")

    receipt_ref: Annotated[str, Field(min_length=1, max_length=2048)]
    etag: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class ResourceOrigin(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["local", "imported", "work_result"] = "local"
    source_refs: Annotated[list[str], Field(max_length=64)] = Field(default_factory=list)
    source_version: Annotated[str | None, Field(max_length=256)] = None
    source_etag: Annotated[str | None, Field(pattern=r"^(?:sha256:)?[0-9a-f]{64}$")] = None
    package_digest: Annotated[str | None, Field(max_length=128)] = None
    source_curation: ResourceCuration | None = None
    draft_edited: bool = False

    @field_validator("source_refs")
    @classmethod
    def stable_refs(cls, values: list[str]) -> list[str]:
        if len(set(values)) != len(values) or any(
            not value or len(value) > 2048 or "://" not in value
            or any(ord(char) < 32 for char in value) for value in values
        ):
            raise ValueError("provenance source_refs must be unique stable references")
        return values


class ResourceProvenance(ResourceOrigin):
    lineage: Annotated[list[ResourceOrigin], Field(max_length=16)] = Field(default_factory=list)


class ResourceMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: Annotated[int, Field(ge=0)] = 0
    doc_type: Annotated[str | None, Field(min_length=1, max_length=64)] = None
    tags: Annotated[list[str], Field(max_length=64)] = Field(default_factory=list)
    provenance: ResourceProvenance = Field(default_factory=ResourceProvenance)
    curation: ResourceCuration | None = None
    deleted: bool = False

    @field_validator("doc_type")
    @classmethod
    def readable_type(cls, value: str | None) -> str | None:
        if value is not None and (not value.strip() or any(ord(char) < 32 for char in value)):
            raise ValueError("doc_type must be a readable classification")
        return value

    @field_validator("tags")
    @classmethod
    def readable_tags(cls, values: list[str]) -> list[str]:
        if len(set(values)) != len(values) or any(
            not value.strip() or len(value) > 64 or any(ord(char) < 32 for char in value)
            for value in values
        ):
            raise ValueError("resource tags must be unique readable labels of at most 64 characters")
        return sorted(values)

    def view(self, *, etag: str | None = None) -> dict:
        state = "not_curated"
        if self.curation is not None:
            state = "curated" if etag == self.curation.etag else "modified_after_curation"
        return {**self.model_dump(mode="json"), "curation_state": state}


__all__ = ["ResourceCuration", "ResourceMetadata", "ResourceOrigin", "ResourceProvenance"]
