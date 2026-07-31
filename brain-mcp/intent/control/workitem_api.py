"""MCP binding for business-level WorkItem operations (ADR 0081)."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

try:
    from mcp.server.fastmcp import Context
except ModuleNotFoundError:
    Context = object

import persona as PERSONA
import workitem_service
from workitem_errors import WorkItemError, WorkItemNotFound


def _principal_ref(principal):
    value = str(principal or "founder").strip()
    return value if "://" in value else "principal://%s" % value


def _error(error):
    message = "WorkItem not found" if isinstance(error, WorkItemNotFound) else str(error)
    return {"ok": False, "error": {"code": error.code, "message": message}}


def register(mcp, *, io, principal, role, service=None, tools=None):
    service_instance = service
    allowed = set(tools or PERSONA.WORKITEM_INTENTS)

    def expose(name):
        return mcp.tool() if name in allowed else (lambda fn: fn)

    def resolve_service():
        nonlocal service_instance
        if service_instance is None:
            service_instance = workitem_service.WorkItemService()
        return service_instance

    async def invoke(method, *args, **kwargs):
        try:
            return await io(getattr(resolve_service(), method), *args, **kwargs)
        except WorkItemError as error:
            return _error(error)
        except Exception as error:  # noqa: BLE001 -- do not expose filesystem/SQLite internals
            return {"ok": False, "error": {
                "code": "workitem-runtime-unavailable",
                "message": "WorkItem runtime is unavailable: %s" % type(error).__name__,
            }}

    @expose("workitem_create")
    async def workitem_create(request_id: str, title: str, objective: str,
                              project_ref: str, goal_refs: List[str],
                              success_criteria: List[str], constraints: List[str],
                              labels: Dict[str, Any],
                              execution_policy: Optional[Dict[str, Any]] = None,
                              ctx: Optional[Context] = None) -> dict:
        """Create one business WorkItem and idempotently bind its Hermes root Card."""
        draft = {
            "title": title,
            "objective": objective,
            "project_ref": project_ref,
            "goal_refs": goal_refs,
            "success_criteria": success_criteria,
            "constraints": constraints,
            "labels": labels,
            "execution_policy": execution_policy or {},
        }
        result = await invoke(
            "create_with_root", draft, _principal_ref(principal), request_id)
        return result if result.get("ok") is False else {"ok": True, **result}

    @expose("workitem_get")
    async def workitem_get(workitem_ref: str, ctx: Optional[Context] = None) -> dict:
        """Read one WorkItem plus a bounded execution summary derived from its Hermes root graph."""
        result = await invoke("view", workitem_ref)
        return result if result.get("ok") is False else {"ok": True, **result}

    @expose("workitem_list")
    async def workitem_list(project_ref: Optional[str] = None,
                            ctx: Optional[Context] = None) -> dict:
        """List WorkItem business manifests; Task progress remains a derived projection."""
        result = await invoke("list", project_ref)
        return result if result.get("ok") is False else {"ok": True, **result}

    @expose("workitem_update")
    async def workitem_update(workitem_ref: str, patch: Dict[str, Any],
                              expected_revision: int,
                              ctx: Optional[Context] = None) -> dict:
        """CAS-update business-editable WorkItem fields; runtime binding is not client writable."""
        result = await invoke("update", workitem_ref, patch, expected_revision)
        return result if result.get("ok") is False else {"ok": True, "workitem": result}

    @expose("workitem_accept")
    async def workitem_accept(workitem_ref: str, artifact_index_ref: str,
                              expected_revision: int,
                              ctx: Optional[Context] = None) -> dict:
        """Accept a WorkItem after its root Card is done and Artifact Index validates."""
        result = await invoke(
            "accept", workitem_ref, artifact_index_ref, expected_revision,
            _principal_ref(principal))
        return result if result.get("ok") is False else {"ok": True, **result}

    @expose("workitem_cancel")
    async def workitem_cancel(workitem_ref: str, expected_revision: int,
                              ctx: Optional[Context] = None) -> dict:
        """Cancel a WorkItem and archive non-terminal Cards in its Hermes root graph."""
        result = await invoke(
            "cancel", workitem_ref, expected_revision, _principal_ref(principal))
        return result if result.get("ok") is False else {"ok": True, **result}
