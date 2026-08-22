"""Brain's Architecture/Infra MCP entrypoints call oc_app read services."""

import asyncio
import sys
from pathlib import Path


class FakeMcp:
    def __init__(self) -> None:
        self.tools = {}

    def tool(self):
        def decorate(function):
            self.tools[function.__name__] = function
            return function
        return decorate


async def direct_io(function, *args, **kwargs):
    return function(*args, **kwargs)


def main() -> int:
    brain = Path(__file__).resolve().parents[2] / "brain-mcp"
    sys.path.insert(0, str(brain))
    import _paths  # noqa: F401
    import architecture_api
    import oc_app_bridge

    mcp = FakeMcp()
    registered = architecture_api.register(mcp, io=direct_io)
    assert registered == set(mcp.tools) == {"architecture_map", "architecture_locate", "architecture_impact", "infra_query"}
    assert asyncio.run(mcp.tools["architecture_map"]()) == oc_app_bridge.architecture_map()
    assert asyncio.run(mcp.tools["architecture_locate"]("WorkItem")) == oc_app_bridge.architecture_locate("WorkItem")
    assert asyncio.run(mcp.tools["architecture_impact"]("WorkItem")) == oc_app_bridge.architecture_impact("WorkItem")
    assert asyncio.run(mcp.tools["infra_query"]())["types"] == oc_app_bridge.infra_query()["types"]
    print("oc_app Brain Architecture/Infra bridge: read routes and MCP registration pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
