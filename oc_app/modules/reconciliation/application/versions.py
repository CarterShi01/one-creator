"""Trusted target-version capture; frozen evidence is never execution authority."""

from __future__ import annotations

from contextlib import AbstractAsyncContextManager
from typing import Protocol

from contexture.core.graph.canonical import parse_counter, validate_id
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..domain import TargetPolicy

VERSION_FIELD = "_oc_target_version"


class GraphPin(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    graph_id: str
    revision: str
    definition_digest: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    manifest_digest: str | None = Field(default=None, pattern=r"^sha256:[0-9a-f]{64}$")

    @field_validator("graph_id")
    @classmethod
    def graph_identity(cls, value: str) -> str:
        return validate_id(value)

    @field_validator("revision")
    @classmethod
    def counter(cls, value: str) -> str:
        parse_counter(value)
        return value


class ReconciliationTargetVersion(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    source_digest: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    identity_digest: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    graph_pins: tuple[GraphPin, ...] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique_graphs(self) -> ReconciliationTargetVersion:
        identities = [pin.graph_id for pin in self.graph_pins]
        if identities != sorted(set(identities)):
            raise ValueError("target graph pins must have unique sorted identities")
        return self


class ReconciliationVersionSource(Protocol):
    def capture(self, target: TargetPolicy) -> ReconciliationTargetVersion: ...
    def hold(self, target: TargetPolicy, expected: ReconciliationTargetVersion
             ) -> AbstractAsyncContextManager[None]:
        """Fence current source/identity/policy/versions across async Owner writes
        AND the final Coverage transaction. Stored evidence cannot implement it.
        """
        ...
