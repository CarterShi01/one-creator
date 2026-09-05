"""Explicit assembly registry for heterogeneous capability sources."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Awaitable, Callable


Search = Callable[[str, str], Awaitable[list[dict]]]
Resolve = Callable[[dict], Awaitable[dict]]
ResolveComponent = Callable[[dict, dict], Awaitable[dict]]


@dataclass(frozen=True, slots=True)
class DiscoverySourceAdapter:
    source_id: str
    label: str
    search: Search | None
    resolve: Resolve | None
    status: Callable[[], str] = lambda: "ready"
    resolve_component: ResolveComponent | None = None

    def descriptor(self) -> dict:
        return {"id": self.source_id, "label": self.label,
                "status": self.status(), "search": self.search is not None,
                "resolve": self.resolve is not None,
                "components": self.resolve_component is not None}


class DiscoverySourceRegistry:
    """Select adapters at composition time; never load user-provided code."""

    def __init__(self) -> None:
        self._adapters: dict[str, DiscoverySourceAdapter] = {}

    def register(self, adapter: DiscoverySourceAdapter) -> None:
        if not adapter.source_id or adapter.source_id in self._adapters:
            raise ValueError(f"duplicate discovery source: {adapter.source_id}")
        self._adapters[adapter.source_id] = adapter

    def descriptors(self) -> list[dict]:
        return [adapter.descriptor() for adapter in self._adapters.values()]

    def get(self, source_id: str) -> DiscoverySourceAdapter:
        try:
            return self._adapters[source_id]
        except KeyError as error:
            raise ValueError("未知能力来源") from error


__all__ = ["DiscoverySourceAdapter", "DiscoverySourceRegistry"]
