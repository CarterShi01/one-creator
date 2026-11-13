"""Transport-neutral identity and request facts for one invocation."""

from __future__ import annotations

from dataclasses import dataclass, field
from contextvars import ContextVar
from enum import Enum
from typing import Mapping

current_request_id: ContextVar[str | None] = ContextVar("oc_request_id", default=None)


class InvocationSource(str, Enum):
    MCP = "mcp"
    REST = "rest"
    MACHINE = "machine"
    SYSTEM = "system"
    WORKER = "worker"


@dataclass(frozen=True, slots=True)
class InvocationContext:
    principal_id: str
    actor_ref: str
    source: InvocationSource
    request_id: str = field(default_factory=lambda: current_request_id.get() or "")
    scopes: frozenset[str] = frozenset()
    allowed_projects: tuple[str, ...] = ()
    founder: bool = False
    permissions: frozenset[str] = frozenset()
    idempotency_key: str | None = None
    claims: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.principal_id.strip():
            raise ValueError("principal_id is required")
        if not self.actor_ref.strip():
            raise ValueError("actor_ref is required")
        if not self.request_id.strip():
            raise ValueError("request_id is required")

    def can_access_project(self, project: str) -> bool:
        return self.founder or project in self.allowed_projects


__all__ = ["InvocationContext", "InvocationSource", "current_request_id"]
