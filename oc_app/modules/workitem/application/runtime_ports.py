"""Typed side-effect ports required by WorkItem application workflows."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ..domain.entities import WorkItem


@dataclass(frozen=True, slots=True)
class WorkItemRuntimePorts:
    ensure_context_unit: Callable[[dict, str], dict]
    bind_root: Callable[[dict, Callable[..., dict]], dict]
    card_done: Callable[[WorkItem], bool]
    orphan_gate: Callable[[], list[str]]
    artifact_index: Callable[[str, str], dict[str, Any]]
    receipt: Callable[[WorkItem, str, str, list[str | None]], Any]
    harvest: Callable[[WorkItem], Any]
    cancel_subgraph: Callable[[WorkItem], dict[str, Any]]
    retire_context: Callable[[WorkItem], Any] | None = None
    execution_views: Callable[[list[dict]], dict[str, dict[str, Any]]] | None = None

    @classmethod
    def from_mapping(cls, values: dict[str, Any]) -> "WorkItemRuntimePorts":
        required = (
            "ensure_context_unit", "bind_root", "card_done", "orphan_gate",
            "artifact_index", "receipt", "harvest", "cancel_subgraph",
        )
        missing = [name for name in required if not callable(values.get(name))]
        if missing:
            raise RuntimeError(f"WorkItem runtime ports are not configured: {missing}")
        return cls(**{name: values.get(name) for name in (*required, "retire_context", "execution_views")})


__all__ = ["WorkItemRuntimePorts"]
