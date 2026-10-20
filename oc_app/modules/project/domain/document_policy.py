"""Project-owned routing policy for the closed multi-genre document set."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


DOCUMENT_GENRES = ("product", "design", "adr", "research", "runbook", "reference")


class GenreDocumentPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    location: Literal["project-resource", "project-git"] = "project-resource"

    @field_validator("location", mode="before")
    @classmethod
    def migrate_legacy_location(cls, value):
        return "project-resource" if value == "desk" else value


class ProjectDocumentPolicy(BaseModel):
    """One revisioned declaration; each genre has exactly one write authority."""

    model_config = ConfigDict(extra="forbid")

    version: Literal[1] = 1
    enabled: bool = True
    product: GenreDocumentPolicy = Field(default_factory=GenreDocumentPolicy)
    design: GenreDocumentPolicy = Field(default_factory=GenreDocumentPolicy)
    adr: GenreDocumentPolicy = Field(default_factory=GenreDocumentPolicy)
    research: GenreDocumentPolicy = Field(default_factory=GenreDocumentPolicy)
    runbook: GenreDocumentPolicy = Field(default_factory=GenreDocumentPolicy)
    reference: GenreDocumentPolicy = Field(default_factory=GenreDocumentPolicy)

    def genre(self, name: str) -> GenreDocumentPolicy:
        if name not in DOCUMENT_GENRES:
            raise ValueError(f"unknown Project document genre: {name}")
        return getattr(self, name)


def default_document_policy() -> ProjectDocumentPolicy:
    """Project Resource is the default; Git is always an explicit Project choice."""

    return ProjectDocumentPolicy()


__all__ = [
    "DOCUMENT_GENRES", "GenreDocumentPolicy", "ProjectDocumentPolicy",
    "default_document_policy",
]
