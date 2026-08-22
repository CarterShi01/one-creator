"""Public Project Intent bridge receipt, without a legacy Manager comparison."""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path


def _seed(path: str) -> None:
    from oc_app.domains.project.infrastructure import ObjectDbProjectRepository
    from oc_app.domains.project.models import Project
    ObjectDbProjectRepository(path).put(Project.model_validate({
        "slug": "demo", "title": "Demo", "category": "product", "area": "product",
        "description": "A Project declaration for the Intent bridge.", "owner_ref": "principal://founder",
        "revision": 1, "created_at": "t", "updated_at": "t"}), expected_revision=None)


def main() -> int:
    root = Path(__file__).resolve().parents[2]; brain = root / "brain-mcp"
    for candidate in (brain, brain / "kernel", brain / "app"):
        if str(candidate) not in sys.path: sys.path.insert(0, str(candidate))
    import _paths  # noqa: F401
    import mutation_contract, oc_app_bridge, records_tools
    from storage.api import StorageCatalog
    saved = {key: os.environ.get(key) for key in ("OC_STORAGE_ROOT", "OC_MUTATION_AUDIT_LOG", "OC_RECORDS_DB")}
    with tempfile.TemporaryDirectory(prefix="oc-app-brain-project-intent-") as directory:
        base = Path(directory); os.environ["OC_STORAGE_ROOT"] = str(base / "storage")
        os.environ["OC_MUTATION_AUDIT_LOG"] = str(base / "audit.jsonl"); os.environ["OC_RECORDS_DB"] = str(base / "records.db")
        database = StorageCatalog(storage_root=base / "storage").location("oc.object-db").path
        database.parent.mkdir(parents=True, exist_ok=True); _seed(str(database))
        mutation_contract.bind_explicit_approval_consumer(records_tools.consume_approval_binding)

        def call(name: str, command: dict) -> dict:
            target = command["project_ref"] if name == "project_intent_create" else "project://demo"
            binding = records_tools.approval_binding_prepare(name, command, [target], "cockpit:project-intent")["approval_binding"]
            return oc_app_bridge.project_intent_mutation(name, command, approval_ref="approval://intent", approval_choice="approved", approval_source="founder", approval_binding=binding)

        source = call("project_intent_create", {"project_ref": "project://demo", "kind": "intent", "title": "Ship", "body": "Ship the bridge.", "request_id": "source", "created_by_ref": "principal://founder"})
        target = call("project_intent_create", {"project_ref": "project://demo", "kind": "intent", "title": "Verify", "request_id": "target", "created_by_ref": "principal://founder"})
        assert source["created"] and target["created"] and source["ref"] != target["ref"], (source, target)
        linked = call("project_intent_set_links", {"node_ref": source["ref"], "expected_revision": 1, "refined_by": [target["ref"]]})
        assert linked["entry"]["revision"] == 2 and linked["entry"]["refined_by"] == [target["ref"]], linked
        accepted = call("project_intent_accept", {"node_ref": source["ref"], "expected_revision": 2})
        assert accepted["entry"]["state"] == "accepted", accepted
        rejected = call("project_intent_reject", {"node_ref": target["ref"], "expected_revision": 1})
        assert rejected["entry"]["state"] == "rejected", rejected
        stored = oc_app_bridge.project_intent_get(source["ref"])
        graph = oc_app_bridge.project_intent_query("demo")
        assert stored["state"] == "accepted" and len(graph["nodes"]) == 2, (stored, graph)
        audit = [json.loads(line) for line in (base / "audit.jsonl").read_text(encoding="utf-8").splitlines()]
        assert len(audit) == 5 and all(item["approval_ref"] == "approval://intent" for item in audit), audit
    for key, value in saved.items():
        os.environ.pop(key, None) if value is None else os.environ.__setitem__(key, value)
    print("oc_app Brain Project Intent bridge: approved writes, graph persistence, and read facade pass")
    return 0


if __name__ == "__main__": raise SystemExit(main())
