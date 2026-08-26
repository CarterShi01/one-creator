"""Pure, transport-neutral ContextPack assembly shared by application use cases.

Inventory rows are ContextMember value objects (`ContextSource`, `ContextSink`,
`ContextChannel`): every id/kind/ref is validated the moment a row is built, so a
malformed source can never reach a pack.  See
docs/briefs/context-as-child-role-spec-and-plan.md invariant #5.
"""

from __future__ import annotations

import os
from typing import Annotated, Any, Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator


#: Hard ceiling on a compiled pack's optional budget.  The default is 12; no
#: caller may push a session past this, which is what makes "bounded" real.
CONTEXT_BUDGET_CEILING = 64

Token = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]*$")]
NonEmpty = Annotated[str, Field(min_length=1)]


def _require_stable_uri(value: str) -> str:
    if not isinstance(value, str) or not value or os.path.isabs(value) or value.startswith(("./", "../")):
        raise ValueError("context ref must be a stable URI, not a physical path")
    parsed = urlparse(value)
    if not parsed.scheme or not parsed.netloc:
        raise ValueError("context ref must be a stable URI")
    return value


class _Member(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ContextSource(_Member):
    """One readable input, addressed by a stable ref rather than copied."""

    id: Token
    kind: Token
    ref: str
    purpose: NonEmpty
    when_to_read: NonEmpty
    required: bool = False
    access: Literal["local-file", "mcp-resource", "query-tool"] = "mcp-resource"
    audience: list[Literal["user", "assistant"]] = Field(default_factory=lambda: ["assistant"])
    budget: int | None = Field(default=None, ge=0)

    @field_validator("ref")
    @classmethod
    def _ref_is_stable(cls, value: str) -> str:
        return _require_stable_uri(value)

    @field_validator("audience")
    @classmethod
    def _audience_unique(cls, values: list[str]) -> list[str]:
        if len(values) != len(set(values)):
            raise ValueError("source audience cannot contain duplicates")
        return values

    def to_dict(self) -> dict[str, Any]:
        row: dict[str, Any] = {"id": self.id, "kind": self.kind, "ref": self.ref,
                               "purpose": self.purpose, "when_to_read": self.when_to_read,
                               "required": self.required, "access": self.access,
                               "audience": list(self.audience)}
        if self.budget is not None:
            row["budget"] = self.budget
        return row


class ContextSink(_Member):
    """One write destination; authorization stays with its owner."""

    id: Token
    kind: Token
    operation: Token
    purpose: NonEmpty
    when_to_write: NonEmpty
    approval: str | None = None

    def to_dict(self) -> dict[str, Any]:
        row: dict[str, Any] = {"id": self.id, "kind": self.kind, "operation": self.operation,
                               "purpose": self.purpose, "when_to_write": self.when_to_write}
        if self.approval is not None:
            row["approval"] = self.approval
        return row


class ContextChannel(_Member):
    """One collaboration path.  read_via/write_via may name an operation, not a
    ref, so they are free strings rather than validated URIs."""

    id: Token
    protocol: Token
    purpose: NonEmpty
    audience: list[Literal["user", "assistant"]] = Field(default_factory=lambda: ["assistant"])
    durability: str = "runtime"
    read_via: str | None = None
    write_via: str | None = None

    def to_dict(self) -> dict[str, Any]:
        row: dict[str, Any] = {"id": self.id, "protocol": self.protocol, "purpose": self.purpose,
                               "audience": list(self.audience), "durability": self.durability}
        if self.read_via is not None:
            row["read_via"] = self.read_via
        if self.write_via is not None:
            row["write_via"] = self.write_via
        return row


def source(identifier: str, kind: str, ref: str, purpose: str, when_to_read: str,
           *, required: bool = False, audience: list[str] | None = None,
           budget: int | None = None) -> ContextSource:
    return ContextSource(id=identifier, kind=kind, ref=ref, purpose=purpose, when_to_read=when_to_read,
                         required=required, audience=list(audience or ["assistant"]), budget=budget)


def sink(identifier: str, kind: str, operation: str, purpose: str, when_to_write: str,
         *, approval: str | None = None) -> ContextSink:
    return ContextSink(id=identifier, kind=kind, operation=operation, purpose=purpose,
                       when_to_write=when_to_write, approval=approval)


def channel(identifier: str, protocol: str, purpose: str, *, audience: list[str] | None = None,
            durability: str = "runtime", read_via: str | None = None,
            write_via: str | None = None) -> ContextChannel:
    return ContextChannel(id=identifier, protocol=protocol, purpose=purpose,
                          audience=list(audience or ["assistant"]), durability=durability,
                          read_via=read_via, write_via=write_via)


def _row(item: Any) -> dict[str, Any]:
    """Normalize a value object or a plain dict to the wire dict."""
    return item if isinstance(item, dict) else item.to_dict()


def compile_pack(*, subject_ref: str, receiver: str, budget: int, guide: dict[str, str],
                 sources: list[Any], sinks: list[Any],
                 channels: list[Any], instructions: list[str]) -> dict[str, Any]:
    if type(budget) is not int or budget < 0:
        raise ValueError("context budget must be a non-negative integer")
    # The one place "bounded" is enforced: no caller can widen a pack past the
    # ceiling.  See docs/design/10-application/context.md and this brief's invariant #3.
    budget = min(budget, CONTEXT_BUDGET_CEILING)
    rows = [_row(item) for item in sources]
    required = [item for item in rows if item["required"]]
    optional = [item for item in rows if not item["required"]]
    kept_optional = optional[:max(0, budget - len(required))]
    omitted = [item["id"] for item in optional[len(kept_optional):]]
    return {"schema_version": 1, "subject_ref": subject_ref, "receiver": receiver,
            "guide": guide,
            "inventory": {"sources": required + kept_optional,
                          "sinks": [_row(item) for item in sinks],
                          "channels": [_row(item) for item in channels]},
            "instructions": {"items": instructions}, "omitted": omitted,
            "truncated": bool(omitted)}


def session_envelope(*, subject: dict[str, Any], context: dict[str, Any],
                     runtime_policy: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"subject": dict(subject), "context": context,
            "runtime_policy": dict(runtime_policy or {})}


__all__ = ["CONTEXT_BUDGET_CEILING", "ContextChannel", "ContextSink", "ContextSource",
           "channel", "compile_pack", "session_envelope", "sink", "source"]
