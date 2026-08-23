"""Team read controller contract."""

import asyncio

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.channels import OneCreatorChannels
from oc_app.domains.team import TeamRole


async def check() -> None:
    api = SystemAPI(compile_parts(name="team-domain", roots=(TeamRole,), channels=OneCreatorChannels()).disclosure)
    roster = await api.invoke_read_only("team/list-roster", {})
    assert roster["count"] and (await api.invoke_read_only("team/get-role", {"name": roster["roles"][0]["name"]}))["name"] == roster["roles"][0]["name"]
    assert (await api.invoke_read_only("team/scope-roster", {"selector": "division ~ engineering"}))["count"]
    assert (await api.invoke_read_only("team/list-resources", {"project": "one-creator", "hand": "claude-code"}))["count"]
    cockpit = await api.invoke_read_only("team/get-role", {"name": "oc-cockpit"})
    assert all(value.get("name") != "legacy-control-plane" for value in cockpit["mcp"])
    assert cockpit["oc_app_grants"] and all("/" in ref for ref in cockpit["oc_app_grants"])


def main() -> int:
    asyncio.run(check()); print("oc_app Team: roster, role, scope, and resources controllers pass"); return 0


if __name__ == "__main__": raise SystemExit(main())
