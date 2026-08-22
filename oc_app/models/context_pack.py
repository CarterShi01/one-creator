"""Pure, transport-neutral ContextPack assembly shared by domain use cases."""

from __future__ import annotations

from typing import Any


def source(identifier: str, kind: str, ref: str, purpose: str, when_to_read: str,
           *, required: bool = False, audience: list[str] | None = None,
           budget: int | None = None) -> dict[str, Any]:
    value: dict[str, Any] = {"id": identifier, "kind": kind, "ref": ref,
                             "purpose": purpose, "when_to_read": when_to_read,
                             "required": required, "access": "mcp-resource",
                             "audience": list(audience or ["assistant"])}
    if budget is not None:
        value["budget"] = budget
    return value


def sink(identifier: str, kind: str, operation: str, purpose: str, when_to_write: str,
         *, approval: str | None = None) -> dict[str, Any]:
    value = {"id": identifier, "kind": kind, "operation": operation,
             "purpose": purpose, "when_to_write": when_to_write}
    if approval is not None:
        value["approval"] = approval
    return value


def compile_pack(*, subject_ref: str, receiver: str, budget: int, guide: dict[str, str],
                 sources: list[dict[str, Any]], sinks: list[dict[str, Any]],
                 channels: list[dict[str, Any]], instructions: list[str]) -> dict[str, Any]:
    if type(budget) is not int or budget < 0:
        raise ValueError("context budget must be a non-negative integer")
    required = [item for item in sources if item["required"]]
    optional = [item for item in sources if not item["required"]]
    kept_optional = optional[:max(0, budget - len(required))]
    omitted = [item["id"] for item in optional[len(kept_optional):]]
    return {"schema_version": 1, "subject_ref": subject_ref, "receiver": receiver,
            "guide": guide,
            "inventory": {"sources": required + kept_optional, "sinks": sinks, "channels": channels},
            "instructions": {"items": instructions}, "omitted": omitted,
            "truncated": bool(omitted)}


def session_envelope(*, subject: dict[str, Any], context: dict[str, Any],
                     runtime_policy: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"subject": dict(subject), "context": context,
            "runtime_policy": dict(runtime_policy or {})}


__all__ = ["compile_pack", "session_envelope", "sink", "source"]
