"""Infra exposes physical foundation responsibilities, not a system-wide CMDB."""

import asyncio

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.capabilities.infra import InfraRole


async def check() -> None:
    api = SystemAPI(compile_parts(
        name="infra-domain", roots=(InfraRole,), channels=OneCreatorChannels(),
    ).disclosure)
    root = await api.open("infra")
    assert {card["ref"] for card in root["roles"]} == {
        "infra/machines", "infra/host-substrate", "infra/connectivity", "infra/assurance",
    }
    machines = await api.invoke_read_only("infra/machines/list", {})
    assert machines["count"] and all(
        row["ref"].startswith("machine://") for row in machines["machines"]
    )
    first = machines["machines"][0]["ref"]
    assert (await api.invoke_read_only("infra/machines/get", {"ref": first}))["ref"] == first
    validation = await api.invoke_read_only("infra/assurance/validate", {})
    assert validation == {"ok": True, "errors": []}


def main() -> int:
    asyncio.run(check())
    print("oc_app Infra: machines, substrate, connectivity, and assurance pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
