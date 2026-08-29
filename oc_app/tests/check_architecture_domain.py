"""Architecture searches and inspects the live Contexture graph."""

import asyncio

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.capabilities.architecture import ArchitectureRole


async def check() -> None:
    api = SystemAPI(compile_parts(
        name="architecture-domain", roots=(ArchitectureRole,), channels=OneCreatorChannels(),
    ).disclosure)
    found = await api.invoke_read_only(
        "architecture/search", {"query": "architecture", "kind": "role"},
    )
    assert found["count"] == 1 and found["results"][0]["ref"] == "architecture"
    inspected = await api.invoke_read_only(
        "architecture/inspect", {"ref": "architecture"},
    )
    assert {member["ref"] for member in inspected["members"]} == {
        "architecture/brain", "architecture/search", "architecture/inspect",
    }
    brain = await api.open("architecture/brain")
    assert {card["ref"] for card in brain["uses"]} == {
        "architecture/search", "architecture/inspect",
    }


def main() -> int:
    asyncio.run(check())
    print("oc_app Architecture: live search, exact inspect, and peer Brain pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
