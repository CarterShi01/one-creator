"""Team read controller contract."""

import asyncio

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.capabilities.team import Team


async def check() -> None:
    api = SystemAPI(compile_parts(name="team-domain", roots=(Team,), channels=OneCreatorChannels()).disclosure)
    roster = await api.invoke_read_only("team/ops/list-roster", {})
    assert roster["count"] and (await api.invoke_read_only("team/ops/get-role", {"name": roster["roles"][0]["name"]}))["name"] == roster["roles"][0]["name"]
    assert (await api.invoke_read_only("team/ops/scope-roster", {"selector": "division ~ engineering"}))["count"]
    assert (await api.invoke_read_only("team/ops/list-resources", {}))["count"]
    cockpit = await api.invoke_read_only("team/ops/get-role", {"name": "oc-cockpit"})
    assert all(value.get("name") != "legacy-control-plane" for value in cockpit["mcp"])
    assert cockpit["hand"] == "hermes" and cockpit["oc_app_grants"] == []


def main() -> int:
    asyncio.run(check()); print("oc_app Team: roster, role, scope, and resources controllers pass"); return 0


if __name__ == "__main__": raise SystemExit(main())
