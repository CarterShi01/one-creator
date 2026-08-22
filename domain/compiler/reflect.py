"""Compile a concrete Manager (or an unmigrated v1 declaration) into DomainSurface v2."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Mapping

from domain import schema as domain_schema
from domain.definition import DomainDefinition, OperatorSpec
from domain.refs import object_ref, operation_ref, resource_ref
from domain.surface import (DomainSurface, ObjectSurface, OperationSurface,
                            ResourceSurface)

from .discover import domain_dir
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
    if exposure in ("tool", "public"):
        return "public"
    if exposure == "hidden":
        return "hidden"
    return "internal"


def _manager_methods(manager_cls) -> dict[str, object]:
    return dict(manager_cls.methods()) if manager_cls else {}


def compile_surface(repo: Path, path: Path, document: Mapping[str, object],
                    manager_cls=None) -> DomainSurface:
    domain = str(document["domain"])
    home = domain_dir(repo, domain)
    if not home.is_dir():
        raise ValueError(
            f"{domain}: no manager.py under {home.relative_to(repo).as_posix()}/ "
            "— the declared domain home is missing")
    definition = (manager_cls.__definition__ if manager_cls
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
    declared_resources = []
    if manager_cls:
        for source_name, fn in manager_cls.methods(kind="read"):
            address = getattr(fn, "__address__", None)
            if address:
                declared_resources.append({
                    "name": source_name,
                    "uriTemplate": address,
                    "mimeType": getattr(fn, "__mime__", "application/json"),
                    "visibility": getattr(fn, "__visibility__", "scoped"),
                    "status": fn.__operation__.status,
                })
    else:
        declared_resources = list(((document.get("resources") or {}).get("read") or []))
    for item in declared_resources:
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
    if manager_cls:
        mutations = []
        for source_name, fn in methods.items():
            spec = fn.__operation__
            if spec.writes_truth:
                mutations.append((source_name, fn, spec))
        for source_name, fn, spec in mutations:
            operation_names.add(source_name)
            input_schema = domain_schema.of(fn)
            result_schema: dict[str, object] = {}
            effects = ("writes-domain-truth",)
            if any(str(target).startswith(("$", "http://", "https://"))
                   for target in spec.writes):
                effects = (*effects, "external-effect")
            approval = spec.approval.name if spec.approval else "none"
            operations.append(OperationSurface(
                ref=operation_ref(domain, operation_id(domain, source_name)),
                source_name=source_name, kind="mutation",
                publication=_publication(spec.exposure),
                input_schema=input_schema, result_schema=result_schema,
                input_schema_digest=content_digest(input_schema),
                result_schema_digest=content_digest(result_schema),
                effects=effects, risk=_risk(approval, effects), approval=approval,
                contract_kind=spec.manifest_kind,
                writes=tuple(spec.writes),
                validators=tuple(validator.command() for validator in spec.validators),
                implemented_by=f"{home.relative_to(repo).as_posix()}/manager.py",
                status=spec.status, schema_status="typed",
            ))
    else:
        for item in document.get("mutations") or ():
            source_name = str(item["name"])
            operation_names.add(source_name)
            input_schema = {"type": "object"}
            result_schema: dict[str, object] = {}
            effects = ("writes-domain-truth",)
            if any(str(target).startswith(("$", "http://", "https://"))
                   for target in item.get("writes") or ()):
                effects = (*effects, "external-effect")
            approval = _approval(item.get("approval"))
            operations.append(OperationSurface(
                ref=operation_ref(domain, operation_id(domain, source_name)),
                source_name=source_name, kind="mutation",
                publication=_publication(item.get("exposure")),
                input_schema=input_schema, result_schema=result_schema,
                input_schema_digest=content_digest(input_schema),
                result_schema_digest=content_digest(result_schema),
                effects=effects, risk=_risk(approval, effects), approval=approval,
                contract_kind=str(item.get("kind") or "mutation"),
                writes=tuple(item.get("writes") or ()),
                validators=tuple(item.get("validate_after") or ()),
                implemented_by=str(item.get("implemented_by") or ""),
                status=str(item.get("status") or "implemented"),
                schema_status="legacy-untyped",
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
            publication="public",
            input_schema=input_schema,
            result_schema=result_schema,
            input_schema_digest=content_digest(input_schema),
            result_schema_digest=content_digest(result_schema),
            effects=("reads-domain-truth",),
            risk="read-only",
            approval="none",
            status=fn.__operation__.status,
        ))

    operator = None
    if definition.operator:
        public_operations = tuple(item.ref for item in operations
                                  if item.publication == "public"
                                  and item.status == "implemented")
        public_resources = tuple(item.ref for item in resources
                                 if item.status == "implemented")
        operator = OperatorSpec(
            id=definition.operator.id,
            summary=definition.operator.summary,
            operations=public_operations,
            resources=public_resources,
            invocation="manage",
        )

    # A domain whose home is wrong contributes no source file of its own, and
    # `source_digest` then hashes nothing — a constant, identical for every such
    # domain and unchanged by every later edit. The drift gate would go on
    # passing while watching an empty set, so the one failure this indirection
    # exists to prevent would be the silent one. Declared truth paths are
    # repo-relative globs and can still match, which is why the check is for the
    # owned source rather than for an empty list.
    if manager_cls and not (home / "manager.py").is_file():
        raise ValueError(
            f"{domain}: no manager.py under {home.relative_to(repo).as_posix()}/ "
            "— the directory moved without DOMAIN_PATHS being told")

    source_paths = [] if manager_cls else [path]
    for candidate in (home / "manager.py", home / "model.py",
                      home / "resources.py"):
        if candidate.is_file():
            source_paths.append(candidate)
    for declared in definition.truth.paths:
        if "://" in declared or declared.startswith("$"):
            continue
        source_paths.extend(candidate for candidate in repo.glob(declared)
                            if candidate.is_file())
    return DomainSurface(
        definition=definition,
        objects=tuple(sorted(objects, key=lambda item: str(item.ref))),
        operations=tuple(sorted(operations, key=lambda item: str(item.ref))),
        resources=tuple(sorted(resources, key=lambda item: str(item.ref))),
        operator=operator,
        source_digest=source_digest(repo, source_paths),
    )


__all__ = ["compile_surface", "kebab", "operation_id", "resource_id"]
