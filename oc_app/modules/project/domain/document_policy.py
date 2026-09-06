"""Project-owned routing policy for the closed multi-genre document set."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


DOCUMENT_GENRES = ("product", "design", "adr", "research", "runbook", "reference")


class GenreDocumentPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    location: Literal["desk", "project-git"] = "desk"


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
    """Desk is the safe default; a Git route is always an explicit Project choice."""

    return ProjectDocumentPolicy()


__all__ = [
    "DOCUMENT_GENRES", "GenreDocumentPolicy", "ProjectDocumentPolicy",
    "default_document_policy",
]
