"""Architecture declaration-view controller contract."""

import asyncio

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.capabilities.architecture import ArchitectureRole


async def check() -> None:
    api = SystemAPI(compile_parts(name="architecture-domain", roots=(ArchitectureRole,), channels=OneCreatorChannels()).disclosure)
    mapped = await api.invoke_read_only("architecture/map", {})
    assert mapped["axes"] and mapped["axes"][0]["id"].startswith("axis.")
    located = await api.invoke_read_only("architecture/locate", {"query": mapped["axes"][0]["id"]})
    assert located["found"] and located["results"]
    impacted = await api.invoke_read_only("architecture/impact", {"query": mapped["axes"][0]["id"]})
    assert impacted["found"]


def main() -> int:
    asyncio.run(check())
    print("oc_app Architecture: declaration map, locate, and impact controllers pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
