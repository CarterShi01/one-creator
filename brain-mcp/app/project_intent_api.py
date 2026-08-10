"""Brain MCP boundary for Project Intent reads, mutations and resources (ADR 0109)."""
from __future__ import annotations

import importlib
from typing import Literal, Optional

try:
    from mcp.server.fastmcp import Context
except ModuleNotFoundError:
    Context = object

import citizen_reflect as reflect
import mutation_contract as MUTATION
import principal_ctx as PC
import project_intent_resources
import resource_contract as RESOURCE
import scope as SCOPE
import projects_registry

ResourceSurfaceUnavailable = RESOURCE.ResourceSurfaceUnavailable
ProjectIntentManager = importlib.import_module(
    "project-intent.manager").ProjectIntentManager


class ProjectIntentScopeDenied(RuntimeError):
    pass


def _modules():
    manager = importlib.import_module("project-intent.manager")
    model = importlib.import_module("project-intent.model")
    return manager, model


def _principal_ref(register_principal):
    value = str(PC.current_or(None) or register_principal or "founder").strip()
    return value if "://" in value else "principal://%s" % value


def _project_from(name, kwargs):
    _manager, model = _modules()
    if kwargs.get("project"):
        return model.project_slug(kwargs["project"])
    if kwargs.get("project_ref"):
        return model.project_slug(kwargs["project_ref"])
    for key in ("node_ref", "source_ref", "target_ref", "replacement_ref"):
        if kwargs.get(key):
            return model.parse_ref(kwargs[key])[0]
    return None


def _guard(name, kwargs):
    project = _project_from(name, kwargs)
    if not project:
        return
    declaration = projects_registry.declarations().get(project) or {}
    board = declaration.get("board") or project
    denied = SCOPE.check_sync(board, name)
    if denied:
        raise ProjectIntentScopeDenied(project)


def _shape(error):
    from domain import (CitizenError, CitizenNotFound, ConflictError, InvariantError,
                        StoreError)
    if isinstance(error, ProjectIntentScopeDenied):
        return {"ok": False, "error": {
            "code": "not-found",
            "message": "Project Intent not found",
        }}
    if isinstance(error, StoreError):
        return {"ok": False, "error": {
            "code": "project-intent-storage-unavailable",
            "message": "Project Intent storage adapter is not connected yet.",
        }}
    if isinstance(error, CitizenNotFound):
        return {"ok": False, "error": {"code": "not-found", "message": str(error)}}
    if isinstance(error, ConflictError):
        return {"ok": False, "error": {"code": "conflict", "message": str(error)}}
    if isinstance(error, (InvariantError, CitizenError, ValueError, KeyError)):
        return {"ok": False, "error": {"code": "validation", "message": str(error)}}
    if isinstance(error, RuntimeError) and "port is not configured" in str(error):
        return {"ok": False, "error": {
            "code": "project-intent-runtime-unavailable", "message": str(error),
        }}
    return {"ok": False, "error": {
        "code": "project-intent-runtime-unavailable",
        "message": "Project Intent runtime is unavailable: %s" % type(error).__name__,
    }}


def _link(source_ref, target_ref, relation, present, expected_revision):
    manager_module, model = _modules()
    source = model.ProjectIntent.get(source_ref).to_dict(with_key=True)
    target = model.ProjectIntent.get(target_ref).to_dict(with_key=True)
    if model.parse_ref(source_ref)[0] != model.parse_ref(target_ref)[0]:
        raise ValueError("typed links cannot cross projects")
    if relation not in model.RELATIONS:
        raise ValueError("relation must be one of %s" % (model.RELATIONS,))
    allowed = model.RELATION_TARGET_KINDS[relation]
    if relation == "supersedes":
        if source.get("kind") != target.get("kind"):
            raise ValueError("supersedes requires the same source and target kind")
    elif target.get("kind") not in allowed:
        raise ValueError("%s target must be one of %s" % (relation, sorted(allowed)))
    if source.get("state") != "proposed" and relation not in ("supported_by", "conflicts_with"):
        raise ValueError("accepted structure evolves through a proposed replacement and supersedes")
    links = list(source.get(relation) or [])
    if present and target_ref not in links:
        links.append(target_ref)
        links.sort()
    elif not present and target_ref in links:
        links.remove(target_ref)
    else:
        return {"ok": True, "changed": False, "entry": source,
                "relation": relation, "target_ref": target_ref, "present": bool(present)}
    kwargs = {key: None for key in model.RELATIONS}
    kwargs[relation] = links
    result = manager_module.ProjectIntentManager().invoke(
        "project_intent_set_links", node_ref=source_ref,
        expected_revision=expected_revision, **kwargs)
    return {**result, "changed": True, "relation": relation,
            "target_ref": target_ref, "present": bool(present)}


def register(mcp, *, io, principal, role, tools=None, cockpit_principals=None):
    manager_module, model = _modules()
    allowed = set(tools or ())
    reflected = {spec["name"] for spec in reflect.tool_specs(ProjectIntentManager)}
    reflect.register_tools(
        mcp, ProjectIntentManager, io=io,
        only=(allowed & reflected),
        inject={"created_by_ref": lambda: _principal_ref(principal)},
        guard=_guard, on_error=_shape)

    if "project_intent_link" in allowed:
        async def project_intent_link(
                source_ref: str, target_ref: str,
                relation: Literal["refined_by", "constrained_by", "supported_by",
                                  "conflicts_with", "supersedes"],
                expected_revision: int, present: bool = True,
                approval_ref: Optional[str] = None,
                approval_choice: Optional[str] = None,
                approval_source: Optional[str] = None,
                ctx: Optional[Context] = None) -> dict:
            """Add or remove one typed edge using CAS. Body wikilinks are never inferred."""
            del ctx
            try:
                _guard("project_intent_link", {"source_ref": source_ref,
                                               "target_ref": target_ref})
                with MUTATION.optional_approval_context(
                        approval_ref, approval_choice, approval_source):
                    return await io(MUTATION.execute, "project_intent_link", _link,
                                    source_ref, target_ref, relation, present,
                                    expected_revision)
            except Exception as error:  # noqa: BLE001
                return _shape(error)

        project_intent_link.__name__ = "project_intent_link"
        mcp.tool()(project_intent_link)

    # Resource declarations are founder-visible. Scoped hand consumption uses
    # project_intent_ask_context and therefore passes the row-level guard above.
    resource_result = None
    if hasattr(mcp, "resource"):
        resource_result = reflect.register_resources(
            mcp, ProjectIntentManager, io=io, principal=principal,
            role=role, cockpit_principals=cockpit_principals)
    return {"tools": len(allowed), "resources": resource_result}


__all__ = ["ProjectIntentScopeDenied", "project_intent_resources", "register"]
