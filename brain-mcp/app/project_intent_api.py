"""Brain MCP boundary for Project Intent reads, mutations and resources."""
from __future__ import annotations

import json
from typing import Literal, Optional

try:
    from mcp_compat import Context
except ModuleNotFoundError:
    Context = object

import mutation_contract as MUTATION
import oc_app_bridge
import principal_ctx as PC
import project_intent_resources
import resource_contract as RESOURCE
import scope as SCOPE
import projects_registry

ResourceSurfaceUnavailable = RESOURCE.ResourceSurfaceUnavailable
class ProjectIntentScopeDenied(RuntimeError):
    pass


def _principal_ref(register_principal):
    value = str(PC.current_or(None) or register_principal or "founder").strip()
    return value if "://" in value else "principal://%s" % value


def _project_from(name, kwargs):
    if kwargs.get("project"):
        return str(kwargs["project"]).removeprefix("project://")
    if kwargs.get("project_ref"):
        return str(kwargs["project_ref"]).removeprefix("project://")
    for key in ("node_ref", "source_ref", "target_ref", "replacement_ref"):
        if kwargs.get(key):
            from oc_app.domains.project_intent.models.entities import parse_ref
            return parse_ref(kwargs[key])[0]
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
    from oc_app.domains.project_intent.models.entities import parse_ref
    from oc_app.domains.project_intent.models.graph import RELATION_TARGETS
    source = oc_app_bridge.project_intent_get(source_ref)
    target = oc_app_bridge.project_intent_get(target_ref)
    if parse_ref(source_ref)[0] != parse_ref(target_ref)[0]:
        raise ValueError("typed links cannot cross projects")
    if relation not in RELATION_TARGETS:
        raise ValueError("relation must be one of %s" % tuple(RELATION_TARGETS))
    allowed = RELATION_TARGETS[relation]
    if relation == "supersedes":
        if source.get("kind") != target.get("kind"):
            raise ValueError("supersedes requires the same source and target kind")
    elif allowed is not None and target.get("kind") not in allowed:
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
    result = oc_app_bridge.project_intent_operation(
        "project_intent_set_links", {"node_ref": source_ref,
        "expected_revision": expected_revision, **kwargs})
    return {**result, "changed": True, "relation": relation,
            "target_ref": target_ref, "present": bool(present)}


def register(mcp, *, io, principal, role, tools=None, cockpit_principals=None):
    allowed = set(tools or ())
    async def migrated(name, kwargs, operation):
        try:
            _guard(name, kwargs)
            return await io(operation)
        except KeyError as error:
            # `ProjectIntent.get` historically shaped a missing node as a
            # CitizenNotFound.  The repository uses KeyError internally; do
            # not leak that implementation difference at the MCP boundary.
            return {"ok": False, "error": {"code": "not-found", "message": str(error)}}
        except Exception as error:  # noqa: BLE001
            return _shape(error)

    async def mutation(name, command):
        """Run one explicit Project Intent command through Host policy."""
        try:
            _guard(name, command)
            return await io(
                oc_app_bridge.project_intent_mutation, name, command,
                approval_ref=command.pop("approval_ref", None),
                approval_choice=command.pop("approval_choice", None),
                approval_source=command.pop("approval_source", None),
                approval_binding=command.pop("approval_binding", None),
                created_by_ref=_principal_ref(principal),
            )
        except Exception as error:  # noqa: BLE001
            return _shape(error)

    # These are intentionally spelled out: MCP signatures are a compatibility
    # contract, while the command's business implementation belongs to oc_app.
    # Do not replace them with a name→Manager reflector.
    if "project_intent_create" in allowed:
        async def project_intent_create(project_ref: str, kind: Literal["intent", "constraint", "assumption", "decision", "evidence"],
                                        title: str, body: Optional[str] = None, truth: Optional[str] = None,
                                        refinement_mode: Optional[str] = None, ordinal: Optional[int] = None,
                                        request_id: Optional[str] = None, approval_ref: Optional[str] = None,
                                        approval_choice: Optional[str] = None, approval_source: Optional[str] = None,
                                        approval_binding: Optional[str] = None, ctx: Optional[Context] = None) -> dict:
            """Create a proposed, request-id-addressed Project Intent node."""
            del ctx
            return await mutation("project_intent_create", locals())
        mcp.tool()(project_intent_create)

    if "project_intent_patch" in allowed:
        async def project_intent_patch(node_ref: str, expected_revision: int, title: Optional[str] = None,
                                       body: Optional[str] = None, truth: Optional[str] = None,
                                       refinement_mode: Optional[str] = None, ordinal: Optional[int] = None,
                                       approval_ref: Optional[str] = None, approval_choice: Optional[str] = None,
                                       approval_source: Optional[str] = None, approval_binding: Optional[str] = None,
                                       ctx: Optional[Context] = None) -> dict:
            """CAS-patch a proposed Project Intent node."""
            del ctx
            return await mutation("project_intent_patch", locals())
        mcp.tool()(project_intent_patch)

    def transition(name, *, replacement=False):
        async def invoke(node_ref: str, expected_revision: int, replacement_ref: Optional[str] = None,
                         approval_ref: Optional[str] = None, approval_choice: Optional[str] = None,
                         approval_source: Optional[str] = None, approval_binding: Optional[str] = None,
                         ctx: Optional[Context] = None) -> dict:
            del ctx
            command = {"node_ref": node_ref, "expected_revision": expected_revision,
                       "approval_ref": approval_ref, "approval_choice": approval_choice,
                       "approval_source": approval_source, "approval_binding": approval_binding}
            if replacement:
                command["replacement_ref"] = replacement_ref
            return await mutation(name, command)
        invoke.__name__ = name
        return invoke

    for name in ("project_intent_accept", "project_intent_reject", "project_intent_archive"):
        if name in allowed:
            mcp.tool()(transition(name))
    if "project_intent_supersede" in allowed:
        mcp.tool()(transition("project_intent_supersede", replacement=True))

    if "project_intent_get" in allowed:
        async def project_intent_get(node_ref: str, ctx: Optional[Context] = None) -> dict:
            """Read one Project Intent node by full ``project-intent://`` ref."""
            del ctx
            return await migrated("project_intent_get", {"node_ref": node_ref},
                                  lambda: oc_app_bridge.project_intent_get(node_ref))
        mcp.tool()(project_intent_get)

    if "project_intent_query" in allowed:
        async def project_intent_query(project: str, start_refs: Optional[list[str]] = None,
                                       kinds: Optional[list[str]] = None, states: Optional[list[str]] = None,
                                       depth: int = 1, ctx: Optional[Context] = None) -> dict:
            """Return a deterministic bounded Project Intent subgraph."""
            del ctx
            return await migrated("project_intent_query", {"project": project},
                                  lambda: oc_app_bridge.project_intent_query(
                                      project, start_refs=start_refs, kinds=kinds, states=states, depth=depth))
        mcp.tool()(project_intent_query)

    if "project_intent_validate" in allowed:
        async def project_intent_validate(project: str, ctx: Optional[Context] = None) -> dict:
            """Validate one Project Intent graph without mutating or repairing it."""
            del ctx
            return await migrated("project_intent_validate", {"project": project},
                                  lambda: oc_app_bridge.project_intent_validate(project))
        mcp.tool()(project_intent_validate)

    if "project_intent_ask_context" in allowed:
        async def project_intent_ask_context(project: str, ctx: Optional[Context] = None) -> dict:
            """Compile normative Project-local context for ``/ask``."""
            del ctx
            return await migrated("project_intent_ask_context", {"project": project},
                                  lambda: oc_app_bridge.project_intent_ask_context(project))
        mcp.tool()(project_intent_ask_context)

    if "project_intent_dream" in allowed:
        async def project_intent_dream(project: str, ctx: Optional[Context] = None) -> dict:
            """Build a propose-only Project Intent DreamPacket."""
            del ctx
            return await migrated("project_intent_dream", {"project": project},
                                  lambda: oc_app_bridge.project_intent_dream(project))
        mcp.tool()(project_intent_dream)

    if "project_intent_link" in allowed:
        async def project_intent_link(
                source_ref: str, target_ref: str,
                relation: Literal["refined_by", "constrained_by", "supported_by",
                                  "conflicts_with", "supersedes"],
                expected_revision: int, present: bool = True,
                approval_ref: Optional[str] = None,
                approval_choice: Optional[str] = None,
                approval_source: Optional[str] = None,
                approval_binding: Optional[str] = None,
                ctx: Optional[Context] = None) -> dict:
            """Add or remove one typed edge using CAS. Body wikilinks are never inferred."""
            del ctx
            try:
                _guard("project_intent_link", {"source_ref": source_ref,
                                               "target_ref": target_ref})
                command = {"source_ref": source_ref, "target_ref": target_ref,
                           "relation": relation, "present": bool(present),
                           "expected_revision": expected_revision}
                from oc_app.domains.project_intent.models.entities import parse_ref
                project, _node = parse_ref(source_ref)
                with MUTATION.optional_approval_context(
                        approval_ref, approval_choice, approval_source, approval_binding):
                    MUTATION.consume_explicit_approval(
                        "project_intent_link", command, [f"project://{project}"])
                    return await io(MUTATION.execute, "project_intent_link", _link,
                                    source_ref, target_ref, relation, present,
                                    expected_revision)
            except Exception as error:  # noqa: BLE001
                return _shape(error)

        project_intent_link.__name__ = "project_intent_link"
        mcp.tool()(project_intent_link)

    # Resource declarations are founder-visible.  Their graph/node projections
    # have the same differential as the tools above, while visibility remains
    # a Brain boundary decision.
    resource_result = None
    if hasattr(mcp, "resource"):
        if cockpit_principals is None:
            import surface
            cockpit_principals = surface.cockpit_principals()
        visibility = RESOURCE.visibility(principal, role, cockpit_principals)

        def require_founder(uri):
            if visibility != "founder":
                raise ValueError("resource not found: " + uri)

        @mcp.resource("project-intent://{project}")
        async def project_intent_graph(project: str):
            uri = "project-intent://%s" % project
            require_founder(uri)
            try:
                return await io(lambda: json.dumps(oc_app_bridge.project_intent_graph(project),
                                                   ensure_ascii=False, indent=2))
            except Exception as error:  # noqa: BLE001
                raise ValueError("resource not found: " + uri) from error

        @mcp.resource("project-intent://{project}/{node}")
        async def project_intent_node(project: str, node: str):
            uri = "project-intent://%s/%s" % (project, node)
            require_founder(uri)
            try:
                return await io(lambda: json.dumps(oc_app_bridge.project_intent_get(
                    "project-intent://%s/%s" % (project, node)), ensure_ascii=False, indent=2))
            except Exception as error:  # noqa: BLE001
                raise ValueError("resource not found: " + uri) from error
        resource_result = {"templates": 2, "visibility": visibility,
                           "cutover": ("project-intent://{project}",
                                       "project-intent://{project}/{node}")}
    return {"tools": len(allowed), "resources": resource_result}


__all__ = ["ProjectIntentScopeDenied", "project_intent_resources", "register"]
