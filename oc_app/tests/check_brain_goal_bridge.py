"""Goal MCP declaration writes preserve their public contract through OC App."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path


class FakeMcp:
    def __init__(self) -> None:
        self.tools = {}

    def tool(self):
        def register(function):
            self.tools[function.__name__] = function
            return function
        return register


async def direct_io(function, *args, **kwargs):
    return function(*args, **kwargs)


def _seed(path: str) -> None:
    import object_store
    from object_repository import ObjectRows

    object_store.reset_init_cache()
    areas = ObjectRows("area", path=path)
    goals = ObjectRows("goal", path=path)
    focus = ObjectRows("focus", path=path)
    areas.put_row("product", {
        "slug": "product", "title": "Product", "why": "The product must work for people outside the team.",
        "budget": 100, "standard": "Someone outside the team used it this week.", "status": "active",
        "objects": ["Note"], "owner_ref": "principal://founder", "revision": 1,
        "created_at": "2026-08-22T00:00:00Z", "updated_at": "2026-08-22T00:00:00Z",
    })
    goals.put_row("ship", {
        "slug": "ship", "area": "product", "title": "Ship", "why": "Ship a usable release for outside people.",
        "horizon": "2026-Q4", "success": ["Outside people install the release without help."], "status": "active",
        "context": {"version": 1, "environment": {"session_policy": "current", "memory_scopes": ["project"],
                    "desk_policy": "none", "notebook_policy": "none", "inheritance": ["project"], "explicit_refs": []},
                    "sources": [], "sinks": [], "channels": []},
        "owner_ref": "principal://founder", "revision": 1,
        "created_at": "2026-08-22T00:00:00Z", "updated_at": "2026-08-22T00:00:00Z",
    })
    focus.put_row("current", {
        "main_thread": "Ship the release.", "week_top": ["Publish install steps"], "not_doing": ["A rewrite"],
        "owner_ref": "principal://founder", "revision": 1,
        "created_at": "2026-08-22T00:00:00Z", "updated_at": "2026-08-22T00:00:00Z",
    })


def _row(path: str, table: str, key: str) -> dict:
    from object_repository import ObjectRows
    result = ObjectRows(table, path=path).get_row(key)
    result.pop("created_at", None); result.pop("updated_at", None)
    return result


def _storage_db(root: Path) -> Path:
    from storage.api import StorageCatalog
    return StorageCatalog(storage_root=root).location("oc.object-db").path


def main() -> int:
    brain = Path(__file__).resolve().parents[2] / "brain-mcp"
    for candidate in (str(brain), str(brain / "kernel"), str(brain / "app")):
        if candidate not in sys.path:
            sys.path.insert(0, candidate)
    import _paths  # noqa: F401
    import declare_api
    import oc_app_bridge

    original_db, original_audit = os.environ.get("OC_OBJECT_DB_PATH"), os.environ.get("OC_MUTATION_AUDIT_LOG")
    original_records = os.environ.get("OC_RECORDS_DB")
    original_storage = os.environ.get("OC_STORAGE_ROOT")
    with tempfile.TemporaryDirectory(prefix="oc-app-brain-goal-") as directory:
        root = Path(directory)
        os.environ["OC_RECORDS_DB"] = str(root / "records.db")
        storage_root = root / "storage"
        database = _storage_db(storage_root)
        database.parent.mkdir(parents=True)
        _seed(str(database))
        os.environ["OC_STORAGE_ROOT"] = str(storage_root)
        os.environ["OC_OBJECT_DB_PATH"] = str(database)
        os.environ["OC_MUTATION_AUDIT_LOG"] = str(root / "mutations.jsonl")

        cases = [
            ("area_upsert", {"slug": "writing", "why": "Writing makes important reasoning inspectable."}, "area", "writing"),
            ("goal_upsert", {"slug": "learn", "why": "Learning makes future product choices more reliable.", "area": "product"}, "goal", "learn"),
            ("goal_context_update", {"slug": "ship", "context": {"version": 1, "environment": {"session_policy": "current", "memory_scopes": ["project"], "desk_policy": "none", "notebook_policy": "none", "inheritance": ["project"], "explicit_refs": []}, "sources": [], "sinks": [], "channels": []}, "expected_revision": 1}, "goal", "ship"),
            ("focus_update", {"main_thread": "Ship the complete release."}, "focus", "current"),
        ]
        for name, command, table, key in cases:
            target = (f"area://{command['slug']}" if name == "area_upsert" else
                      f"goal://{command['slug']}" if name in {"goal_upsert", "goal_context_update"} else
                      "goal://focus")
            import records_tools
            import mutation_contract
            mutation_contract.bind_explicit_approval_consumer(records_tools.consume_approval_binding)
            binding = records_tools.approval_binding_prepare(name, command, [target], "cockpit:goal")["approval_binding"]
            actual = oc_app_bridge.goal_declaration_mutation(name, dict(command), approval_binding=binding)
            assert actual["ok"] is True, actual
            if name in {"area_upsert", "goal_upsert", "focus_update"}:
                assert actual["file"] == "storage://oc.object-db#" + table, actual
            assert _row(str(database), table, key)["revision"] == (2 if key in {"ship", "current"} else 1)

        mcp = FakeMcp(); declare_api.register(mcp, io=direct_io)
        assert {"area_upsert", "goal_upsert", "goal_context_update", "focus_update"} <= set(mcp.tools)
        # Bind exactly the command shape emitted by the explicit MCP facade;
        # optional fields are present with ``None`` and are part of the
        # approval fingerprint.
        mcp_command = {"slug": "research", "why": "Research makes uncertain decisions inspectable.",
                       "title": None, "standard": None, "objects": None,
                       "expected_revision": None}
        import records_tools
        binding = records_tools.approval_binding_prepare("area_upsert", mcp_command, ["area://research"], "cockpit:goal")["approval_binding"]
        invoked = asyncio.run(mcp.tools["area_upsert"](
            slug="research", why="Research makes uncertain decisions inspectable.",
            approval_ref="approval://goal-cutover", approval_choice="approved",
            approval_source="founder", approval_binding=binding))
        assert invoked["ok"] and invoked["file"] == "storage://oc.object-db#area"
        audit = [json.loads(line) for line in (root / "mutations.jsonl").read_text(encoding="utf-8").splitlines()]
        assert audit[-1]["mutation"] == "area_upsert"
        assert {key: audit[-1][key] for key in ("approval_ref", "approval_choice", "approval_source")} == {
            "approval_ref": "approval://goal-cutover", "approval_choice": "approved", "approval_source": "founder"}

    if original_db is None: os.environ.pop("OC_OBJECT_DB_PATH", None)
    else: os.environ["OC_OBJECT_DB_PATH"] = original_db
    if original_audit is None: os.environ.pop("OC_MUTATION_AUDIT_LOG", None)
    else: os.environ["OC_MUTATION_AUDIT_LOG"] = original_audit
    if original_storage is None: os.environ.pop("OC_STORAGE_ROOT", None)
    else: os.environ["OC_STORAGE_ROOT"] = original_storage
    if original_records is None: os.environ.pop("OC_RECORDS_DB", None)
    else: os.environ["OC_RECORDS_DB"] = original_records
    print("oc_app Brain Goal bridge: public receipts, durable rows, approval, and MCP facade pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
