"""Infra exposes physical foundation responsibilities, not a system-wide CMDB."""

import asyncio
import tempfile
from pathlib import Path

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.capabilities.infrastructure import InfrastructureRole


async def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-infrastructure-domain-") as directory:
        api = SystemAPI(compile_parts(
            name="infrastructure-domain", roots=(InfrastructureRole,),
            channels=OneCreatorChannels(storage_root=Path(directory)),
        ).disclosure)
        root = await api.open("infrastructure")
        assert {card["ref"] for card in root["roles"]} == {"infrastructure/machines"}
        machines = await api.invoke_read_only("infrastructure/machines/list", {})
        assert machines["count"] and all(
            row["ref"].startswith("machine://") for row in machines["machines"]
        )
        first = machines["machines"][0]["ref"]
        assert (await api.invoke_read_only("infrastructure/machines/get", {"ref": first}))["ref"] == first
        validation = await api.invoke_read_only("infrastructure/machines/validate", {})
        assert validation == {"ok": True, "errors": []}


def main() -> int:
    asyncio.run(check())
    print("OC Infrastructure facade: Substrate Machine catalog and validation pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
