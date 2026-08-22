"""Durable receipt for the first WorkItem write cut over to ``oc_app``."""

from __future__ import annotations

import asyncio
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


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    brain = root / "brain-mcp"
    for candidate in (str(brain), str(brain / "kernel"), str(brain / "app")):
        if candidate not in sys.path:
            sys.path.insert(0, candidate)
    import _paths  # noqa: F401
    import mutation_contract
    import oc_app_bridge
    import records_tools
    import workitem_api
    from workitem_errors import WorkItemConflict
    from oc_app.domains.project.infrastructure import ObjectDbProjectRepository
    from oc_app.domains.project.models import Project
    from oc_app.domains.workitem.infrastructure import ObjectDbWorkItemRepository

    # The production composition root wires this consumer.  This bridge test
    # deliberately invokes the mutation facade directly, so it must bind the
    # same one-use approval gate rather than silently exercising a weaker path.
    mutation_contract.bind_explicit_approval_consumer(records_tools.consume_approval_binding)

    saved = {key: os.environ.get(key) for key in ("OC_STORAGE_ROOT", "OC_MUTATION_AUDIT_LOG", "OC_RECORDS_DB")}
    with tempfile.TemporaryDirectory(prefix="oc-app-brain-workitem-update-") as directory:
        storage_root = Path(directory) / "storage"
        os.environ["OC_STORAGE_ROOT"] = str(storage_root)
        os.environ["OC_MUTATION_AUDIT_LOG"] = str(Path(directory) / "audit.jsonl")
        os.environ["OC_RECORDS_DB"] = str(Path(directory) / "records.db")
        ObjectDbProjectRepository().put(Project.model_validate({
            "slug": "demo", "title": "Demo", "category": "product", "area": "product",
            "description": "Demo.", "owner_ref": "principal://founder", "revision": 1,
            "created_at": "t", "updated_at": "t"}), expected_revision=None)
        repo = ObjectDbWorkItemRepository()
        class Runtime:
            def __init__(self) -> None: self.context_units = []
            def _ensure_context_unit(self, manifest, created_by_ref):
                self.context_units.append((manifest["ref"], created_by_ref))
            def bind_root_with(self, manifest, *, persist_runtime):
                return persist_runtime(manifest, binding_state="bound",
                                       root_card_ref=manifest["runtime"]["board_ref"] + "/bridge-root",
                                       last_error=None)

        runtime = Runtime()
        create_command = {
            "project_ref": "project://demo", "title": "Before", "objective": "Verify the CAS bridge.",
            "labels": {"kind": "feature", "intent": "build", "source": "founder", "impact": "low",
                       "urgency": "normal", "risk": "low", "horizon": "this-cycle", "tags": []},
            "created_by_ref": "principal://founder", "request_id": "bridge-update",
            "success_criteria": ["The persisted aggregate has the new title."]}
        created = oc_app_bridge.workitem_create_operation("workitem_create", create_command,
                                                           service=runtime, repository=repo)
        assert created["created"] and created["entry"]["revision"] == 1
        assert created["workitem"]["revision"] == 2 and runtime.context_units == [
            (created["entry"]["ref"], "principal://founder")], created
        command = {"workitem_ref": created["entry"]["ref"], "title": "After", "expected_revision": 2}
        binding = records_tools.approval_binding_prepare(
            "workitem_update", command, [command["workitem_ref"]], "cockpit:workitem")["approval_binding"]
        receipt = oc_app_bridge.workitem_update_mutation(
            "workitem_update", command, approval_ref="approval://workitem-update",
            approval_choice="approved", approval_source="founder", approval_binding=binding)
        durable = repo.item(created["entry"]["ref"]).model_dump(mode="json")
        assert receipt == {"ok": True, "entry": durable}, receipt
        assert durable["title"] == "After" and durable["revision"] == 3, durable
        assert any(row.get("mutation") == "workitem_update" and
                   row.get("approval_ref") == "approval://workitem-update"
                   for row in mutation_contract.read()), mutation_contract.read()
        mcp = FakeMcp()
        workitem_api.register(mcp, io=direct_io, principal="founder", role="cockpit",
                              tools={"workitem_update"},
                              update_mutation=oc_app_bridge.workitem_update_mutation)
        mcp_command = {"workitem_ref": created["entry"]["ref"], "title": "MCP after", "expected_revision": 3,
                       "objective": None, "goal_refs": None, "success_criteria": None, "constraints": None,
                       "labels": None, "execution_policy": None, "autonomy": None, "ask": None}
        mcp_binding = records_tools.approval_binding_prepare(
            "workitem_update", mcp_command, [mcp_command["workitem_ref"]], "cockpit:workitem")["approval_binding"]
        invoked = asyncio.run(mcp.tools["workitem_update"](
            **mcp_command,
            approval_ref="approval://workitem-update-mcp", approval_choice="once",
            approval_source="cockpit", approval_binding=mcp_binding))
        assert invoked["ok"] and invoked["entry"]["title"] == "MCP after", invoked
        assert repo.item(created["entry"]["ref"]).revision == 4
        appended = oc_app_bridge.workitem_ledger_operation("ledger_append", {
            "workitem_ref": created["entry"]["ref"], "expected_revision": 4,
            "entries": [{"ref": "success:0", "verdict": "broken", "one_line": "Not yet verified.",
                         "evidence_ref": "work://demo/evidence"}], "card_ref": None})
        assert appended["entry"]["revision"] == 5 and len(appended["entry"]["ledger"]) == 1, appended
        acknowledged = oc_app_bridge.workitem_ledger_operation("ledger_ack", {
            "workitem_ref": created["entry"]["ref"], "expected_revision": 5, "indexes": [0]})
        assert acknowledged["entry"]["revision"] == 6 and acknowledged["entry"]["ledger"][0]["acked"], acknowledged

        class LedgerService:
            def get(self, ref):
                return repo.item(ref).model_dump(mode="json")

        ledger_mcp = FakeMcp()
        workitem_api.register(ledger_mcp, io=direct_io, principal="founder", role="cockpit",
                              service=LedgerService(), tools={"workitem_ledger"},
                              ledger_operation=oc_app_bridge.workitem_ledger_operation)
        ledger_result = asyncio.run(ledger_mcp.tools["workitem_ledger"](
            workitem_ref=created["entry"]["ref"], expected_revision=6,
            entries=[{"ref": "success:0", "verdict": "met", "one_line": "Verified now.",
                      "evidence_ref": "work://demo/evidence"}],
            approval_ref="approval://workitem-ledger", approval_choice="once", approval_source="cockpit"))
        assert ledger_result["ok"] and ledger_result["workitem"]["revision"] == 7, ledger_result
        assert any(row.get("mutation") == "workitem_ledger" and
                   row.get("approval_ref") == "approval://workitem-ledger"
                   for row in mutation_contract.read()), mutation_contract.read()

        item_ref = created["entry"]["ref"]
        artifact_ref = repo.item(item_ref).context.sources[0].ref + "/artifact-index.yaml"
        cancel_ports = {
            "cancel_subgraph": lambda _item: {"archived": ["root"], "failed": []},
            "receipt": lambda _item, outcome, _actor, evidence: {"outcome": outcome, "evidence": evidence},
            "retire_context": lambda _item: {"ok": True},
        }
        accept_ports = {
            "card_done": lambda _item: True,
            "orphan_gate": lambda: [],
            "artifact_index": lambda ref, _index: {"workitem_ref": ref},
            "receipt": lambda _item, outcome, _actor, evidence: {"outcome": outcome, "evidence": evidence},
            "harvest": lambda _item: {"harvested": True},
            "retire_context": lambda _item: {"ok": True},
        }
        # This is the production shape: the composition root supplies the
        # complete Host port set once. Neither transition may inspect the
        # legacy WorkItemManager to recover a missing callback.
        oc_app_bridge.configure_workitem_runtime_ports(**{**accept_ports, **cancel_ports})
        accepted = oc_app_bridge.workitem_accept_operation("workitem_accept", {
            "workitem_ref": item_ref, "artifact_index_ref": artifact_ref, "expected_revision": 7},
            repository=repo)
        assert accepted["workitem"]["status"] == "accepted" and accepted["entry"]["revision"] == 8, accepted

        def create_via_bridge(name, command, **approval):
            with mutation_contract.optional_approval_context(**approval):
                return mutation_contract.execute(
                    name, oc_app_bridge.workitem_create_operation, name, command,
                    service=runtime, repository=repo)

        create_mcp = FakeMcp()
        workitem_api.register(create_mcp, io=direct_io, principal="founder", role="cockpit",
                              tools={"workitem_create"}, create_mutation=create_via_bridge)
        created_by_mcp = asyncio.run(create_mcp.tools["workitem_create"](
            project_ref="project://demo", title="MCP create", objective="Verify the create facade.",
            labels=create_command["labels"], request_id="bridge-create-mcp",
            success_criteria=["The MCP facade persists a bound WorkItem."],
            approval_ref="approval://workitem-create", approval_choice="once", approval_source="cockpit"))
        assert created_by_mcp["ok"] and created_by_mcp["workitem"]["runtime"]["binding_state"] == "bound", created_by_mcp
        assert created_by_mcp["workitem"]["created_by_ref"] == "principal://founder", created_by_mcp
        assert any(row.get("mutation") == "workitem_create" and
                   row.get("approval_ref") == "approval://workitem-create"
                   for row in mutation_contract.read()), mutation_contract.read()

        mcp_item = created_by_mcp["workitem"]
        mcp_artifact = mcp_item["context"]["sources"][0]["ref"] + "/artifact-index.yaml"
        rejected_ports = {**accept_ports, "card_done": lambda _item: False}
        try:
            oc_app_bridge.workitem_accept_operation("workitem_accept", {
                "workitem_ref": mcp_item["ref"], "artifact_index_ref": mcp_artifact,
                "expected_revision": mcp_item["revision"]}, repository=repo, ports=rejected_ports)
        except WorkItemConflict as error:
            assert "root Card must be done" in str(error)
        else:
            raise AssertionError("unfinished root Card must retain the MCP conflict family")
        def accept_via_bridge(name, command, **approval):
            with mutation_contract.optional_approval_context(**approval):
                return mutation_contract.execute(name, oc_app_bridge.workitem_accept_operation, name, command,
                                                 repository=repo, ports=accept_ports)
        accept_mcp = FakeMcp()
        workitem_api.register(accept_mcp, io=direct_io, principal="founder", role="cockpit",
                              tools={"workitem_accept"}, accept_mutation=accept_via_bridge)
        accepted_by_mcp = asyncio.run(accept_mcp.tools["workitem_accept"](
            workitem_ref=mcp_item["ref"], artifact_index_ref=mcp_artifact, expected_revision=mcp_item["revision"],
            approval_ref="approval://workitem-accept", approval_choice="once", approval_source="cockpit"))
        assert accepted_by_mcp["ok"] and accepted_by_mcp["workitem"]["status"] == "accepted", accepted_by_mcp
        assert any(row.get("mutation") == "workitem_accept" and
                   row.get("approval_ref") == "approval://workitem-accept"
                   for row in mutation_contract.read()), mutation_contract.read()

        cancel_command = {**create_command, "title": "Cancel bridge", "request_id": "bridge-cancel"}
        cancel_created = oc_app_bridge.workitem_create_operation("workitem_create", cancel_command,
                                                                  service=runtime, repository=repo)
        canceled = oc_app_bridge.workitem_cancel_operation("workitem_cancel", {
            "workitem_ref": cancel_created["workitem"]["ref"],
            "expected_revision": cancel_created["workitem"]["revision"]}, repository=repo)
        assert canceled["workitem"]["status"] == "canceled" and canceled["execution"]["archived"] == ["root"], canceled

        mcp_cancel_command = {**create_command, "title": "MCP cancel", "request_id": "bridge-cancel-mcp"}
        mcp_cancel_created = oc_app_bridge.workitem_create_operation("workitem_create", mcp_cancel_command,
                                                                      service=runtime, repository=repo)
        def cancel_via_bridge(name, command, **approval):
            with mutation_contract.optional_approval_context(**approval):
                return mutation_contract.execute(name, oc_app_bridge.workitem_cancel_operation, name, command,
                                                 repository=repo, ports=cancel_ports)
        cancel_mcp = FakeMcp()
        workitem_api.register(cancel_mcp, io=direct_io, principal="founder", role="cockpit",
                              tools={"workitem_cancel"}, cancel_mutation=cancel_via_bridge)
        canceled_by_mcp = asyncio.run(cancel_mcp.tools["workitem_cancel"](
            workitem_ref=mcp_cancel_created["workitem"]["ref"],
            expected_revision=mcp_cancel_created["workitem"]["revision"],
            approval_ref="approval://workitem-cancel", approval_choice="once", approval_source="cockpit"))
        assert canceled_by_mcp["ok"] and canceled_by_mcp["workitem"]["status"] == "canceled", canceled_by_mcp
        assert any(row.get("mutation") == "workitem_cancel" and
                   row.get("approval_ref") == "approval://workitem-cancel"
                   for row in mutation_contract.read()), mutation_contract.read()

        planner_command = {**create_command, "title": "Planner bridge", "request_id": "bridge-planner"}
        planner_created = oc_app_bridge.workitem_create_operation("workitem_create", planner_command,
                                                                   service=runtime, repository=repo)
        planned = oc_app_bridge.workitem_record_planner(planner_created["workitem"]["ref"], "agent://planner",
                                                        repository=repo)
        assert planned["entry"]["planner_ref"] == "agent://planner", planned
        assert oc_app_bridge.workitem_record_planner(planner_created["workitem"]["ref"], "agent://planner",
                                                      repository=repo)["deduped"]
    for key, value in saved.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value
    print("oc_app Brain WorkItem bridge: update and ledger receipts, durable rows, audits, and MCP facades pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
