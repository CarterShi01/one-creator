"""Build and validate the deterministic DomainSurfaceCatalog."""
from __future__ import annotations

from pathlib import Path

import yaml

from domain.surface import DomainSurfaceCatalog

from .discover import manager_class, manifests
from .reflect import compile_surface
from .serialize import content_digest, source_digest

STORAGE_LAYOUT = Path("storage") / "core" / "layout.yaml"
STORAGE_SCHEME = "storage://"


def _declared_stores(repo: Path) -> frozenset[str]:
    """Store ids declared by the Storage layer, read as data (no code import)."""
    document = yaml.safe_load((repo / STORAGE_LAYOUT).read_text(encoding="utf-8"))
    return frozenset(str(store["id"]) for store in (document or {}).get("stores") or ())


def _check_storage_closure(repo: Path, surfaces) -> None:
    """Every ``storage://<id>`` a Domain claims must be a real declared store.

    Domains already name their store in ``truth.paths``; without this gate that
    reference is prose.  A Domain whose truth lives in repo declarations or an
    external system simply has no ``storage://`` path and is not checked here.
    """
    declared = _declared_stores(repo)
    dangling = sorted({
        f"{surface.definition.ref} -> {path}"
        for surface in surfaces
        for path in surface.definition.truth.paths
        if str(path).startswith(STORAGE_SCHEME)
        and str(path)[len(STORAGE_SCHEME):].split("#", 1)[0] not in declared
    })
    if dangling:
        raise ValueError(
            "truth path names a store absent from "
            f"{STORAGE_LAYOUT.as_posix()}: {dangling}")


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
    _check_storage_closure(repo, surfaces)

    revision = source_digest(repo, [path for path, _ in discovered])
    catalog = DomainSurfaceCatalog(domains=surfaces, source_revision=revision)
    digest = content_digest(catalog.to_dict(include_digest=False))
    return DomainSurfaceCatalog(
        domains=surfaces,
        source_revision=revision,
        content_digest=digest,
    )


__all__ = ["compile_catalog"]
