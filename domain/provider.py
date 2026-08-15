"""Provider protocols for incrementally producing DomainSurface entries."""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from .surface import DomainSurface


@runtime_checkable
class DomainSurfaceProvider(Protocol):
    def surface(self) -> DomainSurface:
        """Return a validated, target-neutral surface for one Domain."""


class CompositeProvider:
    """Merge providers only when they describe disjoint slices of one Domain."""

    def __init__(self, *providers: DomainSurfaceProvider):
        if not providers:
            raise ValueError("CompositeProvider needs at least one provider")
        self.providers = tuple(providers)

    def surface(self) -> DomainSurface:
        surfaces = [provider.surface() for provider in self.providers]
        first = surfaces[0]
        if any(surface.definition.ref != first.definition.ref for surface in surfaces[1:]):
            raise ValueError("CompositeProvider cannot merge different Domains")
        return DomainSurface(
            definition=first.definition,
            objects=tuple(item for surface in surfaces for item in surface.objects),
            operations=tuple(item for surface in surfaces for item in surface.operations),
            resources=tuple(item for surface in surfaces for item in surface.resources),
            operator=next((surface.operator for surface in surfaces if surface.operator), None),
            source_digest=first.source_digest,
        )


__all__ = ["CompositeProvider", "DomainSurfaceProvider"]
