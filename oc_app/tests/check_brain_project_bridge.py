"""Public Project declaration bridge receipt, with no legacy Manager seam."""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from pathlib import Path


class FakeMcp:
    def __init__(self): self.tools = {}
    def tool(self):
        def register(function): self.tools[function.__name__] = function; return function
        return register


async def direct_io(function, *args, **kwargs): return function(*args, **kwargs)


def _seed(path: str) -> None:
    from object_repository import ObjectRows
    ObjectRows("area", path=path).put_row("product", {"slug": "product", "title": "Product", "why": "Outside people need a useful product.", "budget": 100, "standard": "Outside people use it weekly.", "status": "active", "objects": ["Note"], "owner_ref": "principal://founder", "revision": 1, "created_at": "t", "updated_at": "t"})
    ObjectRows("goal", path=path).put_row("ship", {"slug": "ship", "area": "product", "title": "Ship", "why": "A release helps people use the product.", "horizon": "2026-Q4", "success": ["People install without live help."], "status": "active", "context": {"version": 1, "environment": {"session_policy": "current", "memory_scopes": ["project"], "desk_policy": "none", "notebook_policy": "none", "inheritance": ["project"], "explicit_refs": []}, "sources": [], "sinks": [], "channels": []}, "owner_ref": "principal://founder", "revision": 1, "created_at": "t", "updated_at": "t"})


def main() -> int:
    root = Path(__file__).resolve().parents[2]; brain = root / "brain-mcp"
    for candidate in (brain, brain / "kernel", brain / "app"):
        if str(candidate) not in sys.path: sys.path.insert(0, str(candidate))
    import _paths  # noqa: F401
    import declare_api, oc_app_bridge, records_tools, mutation_contract
    from storage.api import StorageCatalog
    saved = {key: os.environ.get(key) for key in ("OC_STORAGE_ROOT", "OC_OBJECT_DB_PATH", "OC_MUTATION_AUDIT_LOG", "OC_RECORDS_DB")}
    with tempfile.TemporaryDirectory(prefix="oc-app-brain-project-") as directory:
        base = Path(directory); os.environ["OC_STORAGE_ROOT"] = str(base / "storage")
        database = StorageCatalog(storage_root=base / "storage").location("oc.object-db").path
        database.parent.mkdir(parents=True, exist_ok=True); _seed(str(database))
        os.environ["OC_OBJECT_DB_PATH"] = str(database); os.environ["OC_RECORDS_DB"] = str(base / "records.db"); os.environ["OC_MUTATION_AUDIT_LOG"] = str(base / "audit.jsonl")
        mutation_contract.bind_explicit_approval_consumer(records_tools.consume_approval_binding)
        command = {"slug": "one-creator", "title": "One Creator", "category": "product", "area": "product", "goals": ["ship"], "description": "A product that helps a person create and operate projects."}
        binding = records_tools.approval_binding_prepare("project_upsert", command, ["project://one-creator"], "cockpit:project")["approval_binding"]
        created = oc_app_bridge.project_upsert_mutation("project_upsert", command, approval_binding=binding)
        assert created == {"ok": True, "slug": "one-creator", "created": True,
                           "file": "storage://oc.object-db#project", "exposure": "private"}, created
        components = {"version": 1, "workitem": {"enabled": True}, "intent": {"enabled": True}, "memory": {"enabled": False}, "document": {"enabled": True}}
        component_command = {"slug": "one-creator", "components": components, "expected_revision": 1}
        component_binding = records_tools.approval_binding_prepare("project_components_update", component_command, ["project://one-creator"], "cockpit:project")["approval_binding"]
        assert oc_app_bridge.project_declaration_mutation("project_components_update", component_command, approval_binding=component_binding)["revision"] == 2
        mcp = FakeMcp(); declare_api.register(mcp, io=direct_io)
        mcp_command = {"slug": "second", "title": "Second", "category": "product", "division": None,
                       "area": "product", "goals": ["ship"], "members": None,
                       "expected_revision": None, "description": "A second durable Project declaration."}
        mcp_binding = records_tools.approval_binding_prepare("project_upsert", mcp_command, ["project://second"], "cockpit:project")["approval_binding"]
        receipt = asyncio.run(mcp.tools["project_upsert"](**mcp_command, approval_ref="approval://project", approval_choice="approved", approval_source="founder", approval_binding=mcp_binding))
        assert receipt["ok"] and receipt["slug"] == "second" and receipt["created"]
    for key, value in saved.items():
        os.environ.pop(key, None) if value is None else os.environ.__setitem__(key, value)
    print("oc_app Brain Project bridge: approved declarations, components, durable rows, and MCP facade pass")
    return 0


if __name__ == "__main__": raise SystemExit(main())
