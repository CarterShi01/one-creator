"""Team read controller contract."""

import asyncio

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.capabilities.team import Team


async def check() -> None:
    api = SystemAPI(compile_parts(name="team-domain", roots=(Team,), channels=OneCreatorChannels()).disclosure)
    roster = await api.invoke_read_only("team/ops/inspect/list-roster", {})
    assert roster["count"] and (await api.invoke_read_only("team/ops/inspect/get-role", {"name": roster["roles"][0]["name"]}))["name"] == roster["roles"][0]["name"]
    assert (await api.invoke_read_only("team/ops/inspect/scope-roster", {"selector": "division ~ engineering"}))["count"]
    assert (await api.invoke_read_only("team/ops/inspect/list-resources", {}))["count"]
    ops = await api.open("team/ops")
    assert [child["ref"] for child in ops["roles"]] == [
        "team/ops/inspect", "team/ops/discover", "team/ops/develop",
        "team/ops/govern", "team/ops/operate",
    ]
    assert all(role["name"] != "oc-cockpit" for role in roster["roles"])


def main() -> int:
    asyncio.run(check()); print("oc_app Team: Contexture Ops tree and roster controllers pass"); return 0


if __name__ == "__main__": raise SystemExit(main())
