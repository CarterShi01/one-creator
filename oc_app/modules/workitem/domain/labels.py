"""Closed WorkItem classification dimensions and invariants."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Labels(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["requirement", "feature", "bugfix", "research", "experiment", "decision", "operation", "maintenance", "migration", "incident", "security", "compliance", "documentation", "refactor", "performance", "quality", "support", "content", "growth", "integration", "automation", "deprecation", "procurement", "governance"]
    intent: Literal["build", "repair", "validate", "learn", "decide", "operate", "protect", "simplify", "communicate", "grow"]
    source: Literal["founder", "customer", "partner", "agent", "monitor", "schedule", "workflow", "incident", "external"]
    impact: Literal["critical", "high", "medium", "low", "negligible"]
    urgency: Literal["immediate", "soon", "normal", "whenever"]
    risk: Literal["critical", "high", "medium", "low", "none"]
    horizon: Literal["today", "this-week", "this-cycle", "this-quarter", "later"]
    tags: list[str] = Field(max_length=32)

    @field_validator("tags")
    @classmethod
    def tags_are_unique_slugs(cls, tags: list[str]) -> list[str]:
        import re
        pattern = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")
        if len(tags) != len(set(tags)) or any(not pattern.fullmatch(tag) for tag in tags):
            raise ValueError("WorkItem tags must be unique slugs")
        return tags


__all__ = ["Labels"]
