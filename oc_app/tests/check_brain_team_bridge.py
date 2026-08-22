"""The frozen Team MCP facade lands through the oc_app declaration writer."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path


ROSTER = """# roster reasoning survives entry edits\nteam: oc\nroles:\n- name: existing\n  labels: {hand: hermes, project: \"*\"}\n  description: Existing role\n"""
CATALOG = """# catalog reasoning survives entry edits\nresources:\n- name: existing-skill\n  labels: {kind: skill, hand: \"*\", project: \"*\"}\n  description: Existing resource\n"""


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
    repository = Path(__file__).resolve().parents[2]
    brain = repository / "brain-mcp"
    for candidate in (str(brain), str(brain / "kernel"), str(brain / "app")):
        if candidate not in sys.path:
            sys.path.insert(0, candidate)
    import _paths  # noqa: F401
    import declare_api
    import ingress
    import oc_app.domains.team.infrastructure as infrastructure
    import oc_app.domains.team.infrastructure.declaration_writer as writer_module
    from oc_app.domains.team.infrastructure import TeamDeclarationWriter

    saved_audit = os.environ.get("OC_MUTATION_AUDIT_LOG")
    saved_records = os.environ.get("OC_RECORDS_DB")
    original_writer = writer_module.TeamDeclarationWriter
    original_export = infrastructure.TeamDeclarationWriter
    with tempfile.TemporaryDirectory(prefix="oc-app-brain-team-") as directory:
        root = Path(directory)
        os.environ["OC_RECORDS_DB"] = str(root / "records.db")
        roster, catalog = root / "roster.yaml", root / "catalog.yaml"
        roster.write_text(ROSTER, encoding="utf-8")
        catalog.write_text(CATALOG, encoding="utf-8")
        writer = TeamDeclarationWriter(roster, catalog)
        writer_module.TeamDeclarationWriter = lambda: writer
        infrastructure.TeamDeclarationWriter = lambda: writer
        os.environ["OC_MUTATION_AUDIT_LOG"] = str(root / "audit.jsonl")
        try:
            import records_tools
            import mutation_contract
            mutation_contract.bind_explicit_approval_consumer(records_tools.consume_approval_binding)
            role_body = "description: Revised role\n"
            role_binding = records_tools.approval_binding_prepare(
                "team_upsert", {"scope": "role", "name": "existing", "body": role_body},
                ["team://role/existing"], "cockpit:team")["approval_binding"]
            role = declare_api.team_upsert("role", "existing", role_body,
                                           approval_ref="approval://team-role", approval_choice="approved",
                                           approval_source="founder", approval_binding=role_binding)
            assert role == {"ok": True, "file": str(roster), "name": "existing", "scope": "role", "created": False}
            assert roster.read_text(encoding="utf-8").startswith("# roster reasoning survives")
            resource_body = "labels: {kind: skill, hand: '*', project: '*'}\ndescription: New resource\n"
            resource_binding = records_tools.approval_binding_prepare(
                "team_upsert", {"scope": "resource", "name": "new-skill", "body": resource_body},
                ["team://resource/new-skill"], "cockpit:team")["approval_binding"]
            resource = declare_api.team_upsert(
                "resource", "new-skill", resource_body,
                approval_ref="approval://team-resource", approval_choice="approved", approval_source="founder",
                approval_binding=resource_binding)
            assert resource == {"ok": True, "file": str(catalog), "name": "new-skill", "scope": "resource", "created": True}
            before = roster.read_text(encoding="utf-8")
            try:
                bad_body = "labels: {project: '*'}\ndescription: Bad\n"
                bad_binding = records_tools.approval_binding_prepare(
                    "team_upsert", {"scope": "role", "name": "bad", "body": bad_body},
                    ["team://role/bad"], "cockpit:team")["approval_binding"]
                declare_api.team_upsert("role", "bad", bad_body, approval_binding=bad_binding)
            except ingress.Rejected:
                pass
            else:
                raise AssertionError("invalid Team role was accepted")
            assert roster.read_text(encoding="utf-8") == before
            mcp = FakeMcp()
            declare_api.register(mcp, io=direct_io)
            mcp_body = "description: MCP revised role\n"
            mcp_binding = records_tools.approval_binding_prepare(
                "team_upsert", {"scope": "role", "name": "existing", "body": mcp_body},
                ["team://role/existing"], "cockpit:team")["approval_binding"]
            invoked = asyncio.run(mcp.tools["team_upsert"](
                scope="role", name="existing", body=mcp_body,
                approval_ref="approval://team-mcp", approval_choice="approved", approval_source="founder",
                approval_binding=mcp_binding))
            assert invoked["ok"] and invoked["name"] == "existing"
            audit = [json.loads(line) for line in (root / "audit.jsonl").read_text(encoding="utf-8").splitlines()]
            assert audit, "mutation audit was not recorded"
            assert any(event.get("approval_ref") == "approval://team-role" and event.get("approval_choice") == "approved"
                       and event.get("approval_source") == "founder" for event in audit), audit
        finally:
            writer_module.TeamDeclarationWriter = original_writer
            infrastructure.TeamDeclarationWriter = original_export
    if saved_audit is None:
        os.environ.pop("OC_MUTATION_AUDIT_LOG", None)
    else:
        os.environ["OC_MUTATION_AUDIT_LOG"] = saved_audit
    if saved_records is None:
        os.environ.pop("OC_RECORDS_DB", None)
    else:
        os.environ["OC_RECORDS_DB"] = saved_records
    print("oc_app Brain Team bridge: frozen facade, typed writes, rejection, and MCP registration pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
