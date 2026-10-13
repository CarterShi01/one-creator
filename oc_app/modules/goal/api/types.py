"""Stable Goal command-boundary validation types."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

Slug = Annotated[str, Field(pattern=r"^[a-z0-9](?:[a-z0-9._-]{0,30}[a-z0-9])?$")]
Title = Annotated[str, Field(min_length=1, max_length=30)]
Why = Annotated[str, Field(min_length=10, max_length=500)]
Standard = Annotated[str, Field(min_length=5, max_length=300)]
Horizon = Annotated[str, Field(pattern=r"^(\d{4}-Q[1-4]|\d{4}-\d{2}-\d{2})$")]
Criterion = Annotated[str, Field(min_length=5, max_length=200)]
FocusItem = Annotated[str, Field(min_length=1, max_length=200)]
ObjectName = Annotated[str, Field(pattern=r"^[A-Z][A-Za-z]{1,30}$")]
Criteria = Annotated[list[Criterion], Field(min_length=1)]
ObjectNames = Annotated[list[ObjectName], Field(min_length=1, max_length=12)]
Revision = Annotated[int, Field(ge=1)]
RequestId = Annotated[str, Field(min_length=1, max_length=128)]


__all__ = [
    "Criteria",
    "Criterion",
    "FocusItem",
    "Horizon",
    "ObjectName",
    "ObjectNames",
    "RequestId",
    "Revision",
    "Slug",
    "Standard",
    "Title",
    "Why",
]
