"""Hand-neutral value objects shared by Runner Core and ACP drivers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping


@dataclass(frozen=True)
class DriverDescriptor:
    name: str
    executor: str
    protocol: str = "acp"
    capabilities: frozenset[str] = field(default_factory=frozenset)
    runnable: bool = True


@dataclass(frozen=True)
class DriverHealth:
    ready: bool
    reason: str = ""
    detail: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ExecutionRequest:
    card: Mapping[str, Any]
    context: Mapping[str, Any]
    config: Mapping[str, Any]


@dataclass(frozen=True)
class ExecutionHandle:
    execution_id: str
    driver: str
    opaque: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class DriverEvent:
    kind: str
    payload: Mapping[str, Any] = field(default_factory=dict)
    cursor: str | None = None


@dataclass(frozen=True)
class RecoverResult:
    state: str  # attached | gone | terminal | incompatible
    handle: ExecutionHandle | None = None
    reason: str = ""
