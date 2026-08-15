"""Compile a v1 concrete manifest plus an optional Manager into DomainSurface v2."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Mapping

from domain import schema as domain_schema
from domain.definition import DomainDefinition, OperatorSpec
from domain.refs import object_ref, operation_ref, resource_ref
from domain.surface import (DomainSurface, ObjectSurface, OperationSurface,
                            ResourceSurface)

from .serialize import content_digest, source_digest


def kebab(value: str) -> str:
    value = re.sub(r"([a-z0-9])([A-Z])", r"\1-\2", value)
    value = re.sub(r"[^a-zA-Z0-9]+", "-", value).strip("-").lower()
    if not value or not value[0].isalpha():
        value = "item-" + value
    return value


def operation_id(domain: str, source_name: str) -> str:
    prefix = domain.replace("-", "_") + "_"
    if source_name.startswith(prefix) and len(source_name) > len(prefix):
        source_name = source_name[len(prefix):]
    return kebab(source_name)


def resource_id(item: Mapping[str, object]) -> str:
    if item.get("name"):
        return kebab(str(item["name"]))
    return kebab(str(item.get("uriTemplate") or "resource"))


def _approval(value: object) -> str:
    return str(value or "none")


def _risk(approval: str, effects: tuple[str, ...]) -> str:
    if "external-effect" in effects:
        return "external-effect"
    if approval == "none":
        return "read-only"
    return "controlled-write"


def _publication(exposure: object) -> str:
    return "public" if exposure in ("tool", "public") else "internal"


def _manager_methods(manager_cls) -> dict[str, object]:
    return dict(manager_cls.methods()) if manager_cls else {}


def compile_surface(repo: Path, path: Path, document: Mapping[str, object],
                    manager_cls=None) -> DomainSurface:
    domain = str(document["domain"])
    definition = (manager_cls.__definition__ if manager_cls and manager_cls.__definition__
                  else DomainDefinition.from_v1(document))
    methods = _manager_methods(manager_cls)

    objects = []
    if manager_cls:
        for cls in manager_cls.__owns__:
            if hasattr(cls, "__key__"):
                schema = domain_schema.of_citizen_document(cls)
            else:
                # ``Document`` is a singleton and intentionally has no primary
                # key/container wrapper.  Its persisted shape is still part of
                # the object surface, using the same Field reflector.
                schema = {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": domain_schema.of_fields(
                        cls, include_write_locked=True),
                }
            objects.append(ObjectSurface(
                ref=object_ref(domain, kebab(cls.__name__)),
                schema=schema,
                schema_digest=content_digest(schema),
            ))

    resources = []
    resource_ids: set[str] = set()
    for item in ((document.get("resources") or {}).get("read") or []):
        rid = resource_id(item)
        if rid in resource_ids:
            raise ValueError(f"{domain}: duplicate resource id {rid}")
        resource_ids.add(rid)
        resources.append(ResourceSurface(
            ref=resource_ref(domain, rid),
            source_name=str(item.get("name") or item.get("uriTemplate")),
            uri_template=str(item["uriTemplate"]),
            media_type=str(item.get("mimeType") or "application/json"),
            visibility=str(item.get("visibility") or "scoped"),
            status=str(item.get("status") or "implemented"),
        ))

    operations = []
    operation_names: set[str] = set()
    mutations = list(document.get("mutations") or [])
    for item in mutations:
        source_name = str(item["name"])
        operation_names.add(source_name)
        fn = methods.get(source_name)
        input_schema = domain_schema.of(fn) if fn else {"type": "object"}
        result_schema: dict[str, object] = {}
        effects = ("writes-domain-truth",)
        if any(str(target).startswith(("$", "http://", "https://"))
               for target in item.get("writes") or ()):
            effects = (*effects, "external-effect")
        approval = _approval(item.get("approval"))
        operations.append(OperationSurface(
            ref=operation_ref(domain, operation_id(domain, source_name)),
            source_name=source_name,
            kind="mutation",
            publication=_publication(item.get("exposure")),
            input_schema=input_schema,
            result_schema=result_schema,
            input_schema_digest=content_digest(input_schema),
            result_schema_digest=content_digest(result_schema),
            effects=effects,
            risk=_risk(approval, effects),
            approval=approval,
            status=str(item.get("status") or "implemented"),
            schema_status="typed" if fn else "legacy-untyped",
        ))

    # Manager query tools and compile operations are not represented by v1's
    # ``mutations`` list.  Addressed reads are already resources above.
    for source_name, fn in methods.items():
        if source_name in operation_names:
            continue
        kind = getattr(fn, "__kind__", "")
        if kind == "read" and getattr(fn, "__address__", None):
            continue
        if kind not in ("read", "compile"):
            continue
        input_schema = domain_schema.of(fn)
        result_schema: dict[str, object] = {}
        operations.append(OperationSurface(
            ref=operation_ref(domain, operation_id(domain, source_name)),
            source_name=source_name,
            kind="query" if kind == "read" else "compile",
            # Compile/query helpers are not automatically agent-callable.  A
            # public MCP binding must be explicit in the concrete manifest.
            publication="internal",
            input_schema=input_schema,
            result_schema=result_schema,
            input_schema_digest=content_digest(input_schema),
            result_schema_digest=content_digest(result_schema),
            effects=("reads-domain-truth",),
            risk="read-only",
            approval="none",
            status=fn.__operation__.status,
        ))

    manager = dict(document.get("manager") or {})
    operator = None
    if manager.get("status") == "implemented" and manager.get("profile"):
        public_operations = tuple(item.ref for item in operations
                                  if item.publication == "public"
                                  and item.status == "implemented")
        public_resources = tuple(item.ref for item in resources
                                 if item.status == "implemented")
        operator = OperatorSpec(
            id=kebab(str(manager["profile"])),
            summary=definition.summary,
            operations=public_operations,
            resources=public_resources,
            invocation="manage",
        )

    source_paths = [path]
    for candidate in (repo / domain / "manager.py", repo / domain / "model.py",
                      repo / domain / "resources.py"):
        if candidate.is_file():
            source_paths.append(candidate)
    return DomainSurface(
        definition=definition,
        objects=tuple(sorted(objects, key=lambda item: str(item.ref))),
        operations=tuple(sorted(operations, key=lambda item: str(item.ref))),
        resources=tuple(sorted(resources, key=lambda item: str(item.ref))),
        operator=operator,
        source_digest=source_digest(repo, source_paths),
    )


__all__ = ["compile_surface", "kebab", "operation_id", "resource_id"]
