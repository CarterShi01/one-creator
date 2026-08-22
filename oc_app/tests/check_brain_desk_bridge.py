"""Brain's Desk host factory binds the authenticated principal before oc_app."""

import sys
import tempfile
import asyncio
from pathlib import Path

from storage.api import StorageCatalog


def main() -> int:
    brain = Path(__file__).resolve().parents[2] / "brain-mcp"
    sys.path.insert(0, str(brain))
    import _paths  # noqa: F401
    import desk_api
    import oc_app_bridge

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

    with tempfile.TemporaryDirectory(prefix="oc-app-brain-desk-") as directory:
        catalog = StorageCatalog(storage_root=Path(directory))
        desk = oc_app_bridge.desk_factory("founder", catalog=catalog)
        desk.mkdir("notes")
        written = desk.write("notes/bridge.md", b"principal bound")
        assert oc_app_bridge.desk_read(desk, "notes/bridge.md", byte_budget=1024)["data"] == b"principal bound"
        assert written["ref"] == "desk://founder/notes/bridge.md"
        # The production facade receives the migrated use-case map rather
        # than calling Desk methods directly.  It must still bind principal
        # at the host and keep the historical MCP response envelope.
        mcp = FakeMcp()
        desk_api.register(mcp, io=direct_io, principal="founder",
                          desk_factory=lambda owner, audit=None: oc_app_bridge.desk_factory(
                              owner, audit=audit, catalog=catalog),
                          operations=oc_app_bridge.desk_operations(), audit_sink=lambda _: None)
        result = asyncio.run(mcp.tools["desk_read"]("notes/bridge.md"))
        assert result["ok"] is True and result["file"]["content"] == "principal bound"
    print("oc_app Brain Desk bridge: host-bound principal and Storage authority pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
