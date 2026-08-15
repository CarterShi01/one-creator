"""Target-neutral Domain surface intermediate representation."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Mapping

from .definition import DomainDefinition, OperatorSpec
from .refs import LogicalRef


def _ref(value: LogicalRef) -> str:
    return str(value)


@dataclass(frozen=True)
class ObjectSurface:
    ref: LogicalRef
    schema: Mapping[str, object]
    schema_digest: str
    status: str = "implemented"


@dataclass(frozen=True)
class OperationSurface:
    ref: LogicalRef
    source_name: str
    kind: str
    publication: str
    input_schema: Mapping[str, object]
    result_schema: Mapping[str, object]
    input_schema_digest: str
    result_schema_digest: str
    effects: tuple[str, ...]
    risk: str
    approval: str
    contract_kind: str = "query"
    writes: tuple[str, ...] = ()
    validators: tuple[str, ...] = ()
    implemented_by: str = ""
    status: str = "implemented"
    schema_status: str = "typed"


@dataclass(frozen=True)
class ResourceSurface:
    ref: LogicalRef
    source_name: str
    uri_template: str
    media_type: str
    visibility: str
    status: str = "implemented"


@dataclass(frozen=True)
class DomainSurface:
    definition: DomainDefinition
    objects: tuple[ObjectSurface, ...] = ()
    operations: tuple[OperationSurface, ...] = ()
    resources: tuple[ResourceSurface, ...] = ()
    operator: OperatorSpec | None = None
    source_digest: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "objects", tuple(self.objects))
        object.__setattr__(self, "operations", tuple(self.operations))
        object.__setattr__(self, "resources", tuple(self.resources))
        seen: set[str] = set()
        for item in (*self.objects, *self.operations, *self.resources):
            value = str(item.ref)
            if value in seen:
                raise ValueError(f"duplicate surface ref: {value}")
            seen.add(value)
            if not value.startswith(str(self.definition.ref) + "/"):
                raise ValueError(f"surface ref belongs to another Domain: {value}")
        operator = self.operator or self.definition.operator
        if operator:
            available = {str(item.ref) for item in (*self.operations, *self.resources)}
            missing = [str(ref) for ref in (*operator.operations, *operator.resources)
                       if str(ref) not in available]
            if missing:
                raise ValueError(f"operator references absent surface: {missing}")

    def to_dict(self) -> dict[str, object]:
        operator = self.operator or self.definition.operator
        return {
            "ref": str(self.definition.ref),
            "title": self.definition.title,
            "summary": self.definition.summary,
            "truth": {
                "kind": self.definition.truth.kind,
                "owner": self.definition.truth.owner,
                "paths": list(self.definition.truth.paths),
            },
            "objects": [_surface_dict(item) for item in self.objects],
            "resources": [_surface_dict(item) for item in self.resources],
            "operations": [_surface_dict(item) for item in self.operations],
            **({"operator": {
                "id": operator.id,
                "summary": operator.summary,
                "operations": [_ref(ref) for ref in operator.operations],
                "resources": [_ref(ref) for ref in operator.resources],
                "invocation": operator.invocation,
            }} if operator else {}),
            "source_digest": self.source_digest,
        }


def _surface_dict(item: object) -> dict[str, object]:
    out = asdict(item)
    out["ref"] = str(getattr(item, "ref"))
    for key in ("effects", "writes", "validators"):
        if key in out:
            out[key] = list(out[key])
    return out


@dataclass(frozen=True)
class DomainSurfaceCatalog:
    domains: tuple[DomainSurface, ...]
    source_revision: str
    content_digest: str = ""
    schema: str = "oc.domain-surface-catalog/2"
    compatibility: Mapping[str, int] = field(
        default_factory=lambda: {"min_reader": 2, "max_reader": 2})

    def to_dict(self, *, include_digest: bool = True) -> dict[str, object]:
        return {
            "schema": self.schema,
            "source_revision": self.source_revision,
            **({"content_digest": self.content_digest} if include_digest else {}),
            "compatibility": dict(self.compatibility),
            "domains": [surface.to_dict() for surface in self.domains],
        }


__all__ = [
    "DomainSurface", "DomainSurfaceCatalog", "ObjectSurface",
    "OperationSurface", "ResourceSurface",
]
