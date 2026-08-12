"""MCP binding for Context **Resources**.

Relationship to `context_read.py` (the Tool version): **this is the
correct primitive for the same underlying thing.** The Tool version is
kept alive for a transition period, because its signature is part of the
Panel's contract and can't be changed unilaterally; deployment always
rolls out core first, Cockpit second. `context_read.py` will be removed
once the Panel migration finishes; the removal condition is written in
the implementation brief.

**Visibility is derived from the principal, no longer self-declared by
the caller.** The Tool version let the Panel pass `audience=`, which
means trusting the caller's own claim about its permissions; the
Resources version follows the MCP spec's own approach instead -- results
"MAY vary by the authorization presented on the request" -- deriving
visibility from `surface.py`'s existing principal authorization gate.
The caller's own claim carries no weight. This is an incidental security
tightening, not a new mechanism.

**This module is the one layer in the entire pipeline that cannot be
verified on the dev machine**: the `mcp` package isn't available on the
Windows dev machine, so FastMCP's resource API shape had to be written
from documentation alone. As a result:
  - all the real logic lives in `app/context_resources.py` (pure
    Python, fully tested);
  - this module does nothing but "attach those functions" -- thin
    enough that any bug here would show up as an import/attribute-level
    failure, loudly;
  - `register()` probes for the capability -- if FastMCP has no
    `resource` decorator, this **fails loudly**, rather than silently
    degrading into "the resource surface didn't come up, but the
    service still started" (which would masquerade as "there was
    nothing to expose").
"""
from __future__ import annotations

import json

import context_resources
import resource_contract as RESOURCE


ResourceSurfaceUnavailable = RESOURCE.ResourceSurfaceUnavailable


def _visibility(principal, role, cockpit_principals):
    """principal -> {founder, partner}. Any unauthorized principal is treated as partner (a fail-closed narrowing)."""
    return RESOURCE.visibility(principal, role, cockpit_principals)


def _resource_templates(extra_resource_modules=()):
    templates = list(context_resources.templates())
    for module in extra_resource_modules:
        templates += module.templates()
    return templates


def _resource_list(surface, *, visibility, extra_resource_modules=()):
    resources = list((surface.list_(visibility=visibility).get("resources") or []))
    for module in extra_resource_modules:
        resources += module.list_(visibility=visibility).get("resources") or []
    return resources


def register(mcp, *, io, principal, role, resources=None, cockpit_principals=None,
             extra_resource_modules=()):
    if not hasattr(mcp, "resource"):
        raise ResourceSurfaceUnavailable(
            "FastMCP 实例没有 .resource() —— 装的 mcp 版本不支持 Resources 原语。"
            "这是部署故障:不要降级为『只注册 Tool』,那会让资源面静默缺席。")

    if cockpit_principals is None:
        import surface as SURFACE
        cockpit_principals = SURFACE.cockpit_principals()
    surface = resources or context_resources.ContextResources(principal, role)
    visibility = _visibility(principal, role, cockpit_principals)

    def _read(uri):
        try:
            payload = surface.read(uri, visibility=visibility)
        except RESOURCE.ResourceNotFound:
            # per the MCP spec: nonexistent -> JSON-RPC -32602. Missing and unauthorized share this same code (identical shape).
            raise ValueError("resource not found: %s" % uri)
        blocks = payload.get("contents") or []
        return blocks[0].get("text", "") if blocks else ""

    # -- parameterized families -> Resource Template (repo/runlog/artifact can't be enumerated) --
    @mcp.resource("repo://{project}/{path}")
    async def repo_document(project: str, path: str) -> str:
        """Project document content. A hand with a local checkout of the project should just read the file directly -- this template is for the cockpit/Bot/hands working across projects."""
        return await io(_read, "repo://%s/%s" % (project, path))

    @mcp.resource("work://{project}/{path}")
    async def work_unit(project: str, path: str) -> str:
        """The single-period Context in the central Memory space
        (`work://<project>/<unit>[/<file>]`).

        The hand side only has a disposable cache; this is for the
        cockpit/Bot/hands working across projects. A directory ref
        returns a listing, a file ref returns its content.
        """
        return await io(_read, "work://%s/%s" % (project, path))

    @mcp.resource("memory://project/{project}")
    async def project_memory(project: str) -> str:
        """This project's memory."""
        return await io(_read, "memory://project/%s" % project)

    @mcp.resource("memory://global/{name}")
    async def global_memory(name: str) -> str:
        """Global memory (MEMORY.md / USER.md / global-notes.md); readable only from the founder's cockpit."""
        return await io(_read, "memory://global/%s" % name)

    @mcp.resource("runlog://{project}/{entry}")
    async def runlog_entry(project: str, entry: str) -> str:
        """Runlog entries. The write side is not implemented yet (carrier runlog status=planned), so the read side currently has nothing to return."""
        return await io(_read, "runlog://%s/%s" % (project, entry))

    @mcp.resource("artifact://{workitem}/{artifact}")
    async def workitem_artifact(workitem: str, artifact: str) -> str:
        """A WorkItem's formal deliverable (= an A2A Artifact); immutable once the WorkItem is accepted."""
        return await io(_read, "artifact://%s/%s" % (workitem, artifact))

    @mcp.resource("desk://{principal}/{path}")
    async def central_desk_file(principal: str, path: str) -> str:
        """Authenticated principal's Central Desk file; foreign owner and absence are identical."""
        return await io(_read, "desk://%s/%s" % (principal, path))

    # -- the enumerable surface -> a single index resource --
    # FastMCP builds resources from function signatures, which can't
    # express "a list whose length varies at runtime" -- and the memory
    # listing genuinely does vary with which projects are visible. So a
    # single index resource carries it instead of pretending to be a
    # static resource list (which would silently go stale as projects
    # are added or removed).
    @mcp.resource("context://index")
    async def context_index() -> str:
        """The enumerable context-resource listing under the current authorization (the memory surface) plus every Resource Template."""
        listing = await io(_resource_list, surface, visibility=visibility,
                           extra_resource_modules=extra_resource_modules)
        return json.dumps({"resources": listing,
                           "resourceTemplates": _resource_templates(extra_resource_modules)},
                          ensure_ascii=False, indent=2)

    return {"templates": 7, "index": "context://index", "visibility": visibility}
