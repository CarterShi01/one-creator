"""Build and validate the deterministic DomainSurfaceCatalog."""
from __future__ import annotations

from pathlib import Path

from domain.surface import DomainSurfaceCatalog

from .discover import manager_class, manifests
from .reflect import compile_surface
from .serialize import content_digest, source_digest


def compile_catalog(repo: Path) -> DomainSurfaceCatalog:
    discovered = manifests(repo)
    surfaces = tuple(
        compile_surface(repo, path, document,
                        manager_class(str(document["domain"])))
        for path, document in discovered
    )
    all_refs: list[str] = []
    for surface in surfaces:
        all_refs.append(str(surface.definition.ref))
        all_refs.extend(str(item.ref) for item in (
            *surface.objects, *surface.operations, *surface.resources))
    duplicates = sorted({ref for ref in all_refs if all_refs.count(ref) > 1})
    if duplicates:
        raise ValueError(f"duplicate refs in catalog: {duplicates}")

    revision = source_digest(repo, [path for path, _ in discovered])
    catalog = DomainSurfaceCatalog(domains=surfaces, source_revision=revision)
    digest = content_digest(catalog.to_dict(include_digest=False))
    return DomainSurfaceCatalog(
        domains=surfaces,
        source_revision=revision,
        content_digest=digest,
    )


__all__ = ["compile_catalog"]
