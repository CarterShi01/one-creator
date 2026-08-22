"""Domain-owned WorkItem document and Artifact Index contracts.

These declarations describe Work Units; Memory/Brain owns their physical files
and execution evidence through explicit ports.
"""
from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .refs import make_workitem_ref

DOCUMENTS = (
    {"id": "spec", "template": "templates/single/spec.md", "path": "context/spec.md", "required": True},
    {"id": "plan", "template": "templates/single/plan.md", "path": "context/plan.md", "required": True},
    {"id": "report", "template": "templates/single/report.md", "path": "reports/report-{kind}.md", "report_kinds": ["qa", "review", "handoff"]},
    {"id": "report", "template": "templates/single/acceptance.md", "path": "context/acceptance.md", "report_kinds": ["acceptance"], "required": True},
)
HARVEST_DESTINATIONS = (
    {"token": "adr", "long_term": True}, {"token": "design", "long_term": True},
    {"token": "learn", "long_term": True}, {"token": "research", "long_term": True},
    {"token": "todo", "long_term": False}, {"token": "none", "long_term": False},
)

_WORKITEM_ID = re.compile(r"^wi_[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?$")
_ARTIFACT_ID = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?$")
_CARD_REF = re.compile(r"^kanban://[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?/wi_[a-z0-9][a-z0-9._-]*-[a-z0-9][a-z0-9-]*/[A-Za-z0-9][A-Za-z0-9._~-]{0,127}$")
_ROLE_REF = re.compile(r"^agent://[A-Za-z0-9][A-Za-z0-9._~/-]{0,254}$")
_CONTENT_REF = re.compile(r"^(?:work|repo|memory|records|kanban|https)://[A-Za-z0-9][A-Za-z0-9._~:/?#@%&=+\-]{0,2047}$")


def required_document_paths() -> tuple[str, ...]: return tuple(row["path"] for row in DOCUMENTS if row.get("required"))
def harvest_destinations() -> tuple[str, ...]: return tuple(sorted(row["token"] for row in HARVEST_DESTINATIONS))
def long_term_destinations() -> tuple[str, ...]: return tuple(sorted(row["token"] for row in HARVEST_DESTINATIONS if row["long_term"]))
def workitem_id_pattern(): return _WORKITEM_ID
def artifact_id_pattern(): return _ARTIFACT_ID


class Artifact(BaseModel):
    model_config = ConfigDict(extra="forbid")
    artifact_id: str = Field(min_length=1, max_length=128)
    title: str = Field(min_length=1, max_length=200)
    producer_card_ref: str
    producer_role_ref: str
    refs: list[str] = Field(min_length=1, max_length=64)
    summary: str = Field(min_length=1, max_length=2000)
    verified_by_refs: list[str] = Field(default_factory=list, max_length=64)

    @field_validator("artifact_id")
    @classmethod
    def valid_identifier(cls, value):
        if not _ARTIFACT_ID.fullmatch(value): raise ValueError("invalid artifact_id")
        return value
    @field_validator("producer_card_ref")
    @classmethod
    def valid_card(cls, value):
        if not _CARD_REF.fullmatch(value): raise ValueError("invalid producer_card_ref")
        return value
    @field_validator("producer_role_ref")
    @classmethod
    def valid_role(cls, value):
        if not _ROLE_REF.fullmatch(value): raise ValueError("invalid producer_role_ref")
        return value
    @field_validator("refs", "verified_by_refs")
    @classmethod
    def valid_refs(cls, values):
        if len(values) != len(set(values)) or any(not _CONTENT_REF.fullmatch(value) for value in values):
            raise ValueError("artifact refs must be unique supported content refs")
        return values


class ArtifactIndex(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: int = 1
    workitem_ref: str
    artifacts: list[Artifact] = Field(min_length=1, max_length=256)
    @field_validator("schema_version")
    @classmethod
    def v1_only(cls, value):
        if value != 1: raise ValueError("unsupported artifact index schema_version")
        return value
    @field_validator("workitem_ref")
    @classmethod
    def valid_workitem(cls, value):
        try:
            project, identifier = value.removeprefix("workitem://").split("/", 1)
            if not value.startswith("workitem://"): raise ValueError
            make_workitem_ref(project, identifier)
        except ValueError as error: raise ValueError("invalid workitem_ref") from error
        return value
    @field_validator("artifacts")
    @classmethod
    def distinct_artifacts(cls, values):
        if len({value.artifact_id for value in values}) != len(values): raise ValueError("duplicate artifact_id values")
        return values


def artifact_index_errors(document: Any) -> list[str]:
    try: ArtifactIndex.model_validate(document)
    except ValidationError as error:
        return ["artifact-index %s: %s" % (".".join(str(part) for part in item["loc"]) or "<root>", item["msg"]) for item in error.errors()]
    return []


def closeout_contract_errors() -> list[str]:
    destinations, durable = set(harvest_destinations()), set(long_term_destinations())
    errors = []
    if not destinations or "none" not in destinations: errors.append("harvest destinations require explicit 'none'")
    if not durable or not durable <= destinations: errors.append("long-term harvest destinations must be a non-empty subset")
    if not required_document_paths(): errors.append("WorkItem required document contract is empty")
    return errors


__all__ = ["ArtifactIndex", "DOCUMENTS", "HARVEST_DESTINATIONS", "artifact_id_pattern", "artifact_index_errors", "closeout_contract_errors", "harvest_destinations", "long_term_destinations", "required_document_paths", "workitem_id_pattern"]
