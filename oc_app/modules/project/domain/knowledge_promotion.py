"""Project-owned metadata for promoting Task findings into curated knowledge."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class KnowledgePromotion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["oc.project-knowledge-promotion/1"] = (
        "oc.project-knowledge-promotion/1"
    )
    promotion_id: str = Field(pattern=r"^kpr_[a-f0-9]{32}$")
    project: str = Field(pattern=r"^[A-Za-z0-9._~-]{1,128}$")
    task_id: str = Field(pattern=r"^[0-9]+$")
    task_ref: str
    state: Literal["pending", "rejected", "approved", "applied"] = "pending"
    revision: int = Field(default=1, ge=1)
    idempotency_key: str = Field(min_length=1, max_length=256)
    genre: str = Field(default="", max_length=100)
    path: str = Field(min_length=3, max_length=300)
    title: str = Field(min_length=1, max_length=200)
    draft_ref: str
    draft_body: str | None = Field(default=None, max_length=262_144)
    source_refs: tuple[str, ...] = Field(min_length=1, max_length=20)
    target_ref: str
    # "project-git" only appears on rows written before the Git target was
    # removed (2026-11); such a row can be read and rejected, not applied.
    target_location: Literal["project-resource", "project-git"]
    target: dict
    expected_target_etag: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    policy: dict
    requested_by: str = Field(min_length=1, max_length=256)
    created_at: str
    updated_at: str
    decided_by: str | None = Field(default=None, max_length=256)
    decided_at: str | None = None
    decision_note: str | None = Field(default=None, max_length=2000)
    receipt: dict | None = None

    @model_validator(mode="before")
    @classmethod
    def drop_retired_manifest(cls, value):
        if isinstance(value, dict) and "application_manifest" in value:
            value = {key: item for key, item in value.items() if key != "application_manifest"}
        return value

    @field_validator("target_location", mode="before")
    @classmethod
    def migrate_legacy_location(cls, value):
        return "project-resource" if value == "desk" else value


__all__ = ["KnowledgePromotion"]
