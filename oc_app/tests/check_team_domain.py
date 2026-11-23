"""Team read controller contract."""

import asyncio
import tempfile
from pathlib import Path

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.capabilities.project import ProjectRole
from oc_app.capabilities.team import Team


async def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-team-domain-") as directory:
        api = SystemAPI(compile_parts(
            name="team-domain", roots=(ProjectRole, Team),
            channels=OneCreatorChannels(storage_root=Path(directory)),
        ).disclosure)
        roster = await api.invoke_read_only("team/list-roster", {})
        assert roster["count"] and (await api.invoke_read_only("team/get-role", {"name": roster["roles"][0]["name"]}))["name"] == roster["roles"][0]["name"]
        assert (await api.invoke_read_only("team/scope-roster", {"selector": "division ~ engineering"}))["count"]
        resources = await api.invoke_read_only("team/list-resources", {})
        assert resources["count"] and all(row["kind"] != "mcp" for row in resources["resources"])
        from oc_app.capabilities.team.hands import HANDS
        from hands.adapters import adapters
        assert {row.name for row in HANDS} == {row.id for row in adapters()}
        assert next(row for row in HANDS if row.name == "copilot").harnesses == frozenset({"copilot"})
        # Team management is ordinary Tools on the root: no ops Role, and no Tool is a member.
        team = await api.open("team")
        assert all(not child["ref"].startswith("team/ops") for child in team["roles"])
        assert {"team/list-roster", "team/create-draft"} <= {tool["ref"] for tool in team["tools"]}
        assert not {"list-roster", "get-role"} & {role["name"] for role in roster["roles"]}
        assert all(role["name"] != "oc-cockpit" for role in roster["roles"])
        # External MCP forwarding was removed: members keep their prose, never bindings.
        assert not any({"mcp_bindings", "mcp_grants"} & set(role) for role in roster["roles"])
        assert any(role["name"] == "windows-vps-operation" for role in roster["roles"])
        assert any(role["name"] == "HumanAgentCoIntent" for role in roster["roles"])
        assert all(role["name"] != "mcp-canary" for role in roster["roles"])


def main() -> int:
    asyncio.run(check()); print("oc_app Team: Contexture Ops tree and roster controllers pass"); return 0


if __name__ == "__main__": raise SystemExit(main())
