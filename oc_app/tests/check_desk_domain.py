"""Exercise the Desk controller only with a host-bound Storage repository."""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from contexture import Channels
from contexture.core.model.system_api import Refused, SystemAPI
from contexture.server.application import compile_parts

from oc_app.capabilities.workspace import DeskRole
from oc_app.modules.workspace.adapters import DeskFactory
from oc_app.modules.workspace.api import WorkspaceActor
from oc_app.modules.workspace.application import WorkspaceApplication
from storage.api import StorageCatalog


class DeskChannels(Channels):
    root: Path

    def __init__(self) -> None:
        catalog = StorageCatalog(storage_root=self.root)
        from storage.context_cutover import initialize_fresh
        initialize_fresh(catalog, owner="founder")
        self.workspace_api = WorkspaceApplication(
            DeskFactory(catalog),
            actor=lambda: WorkspaceActor("founder", (), True),
        )


async def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-app-desk-domain-") as directory:
        DeskChannels.root = Path(directory)
        compiled = compile_parts(name="desk-domain", roots=(DeskRole,), channels=DeskChannels())
        api = SystemAPI(compiled.disclosure)
        assert (await api.invoke("desk/mkdir", {"path": "notes"}))["kind"] == "directory"
        created = await api.invoke("desk/write", {"path": "notes/a.txt", "content": "hello"})
        assert (await api.invoke_read_only("desk/read", {"path": "notes/a.txt"}))["content"] == "hello"
        moved = await api.invoke("desk/move", {
            "source": "notes/a.txt", "target": "notes/b.txt", "expected_etag": created["etag"],
        })
        removed = await api.invoke("desk/trash", {"path": "notes/b.txt", "expected_etag": moved["etag"]})
        restored = await api.invoke("desk/restore", {"trash_id": removed["trash_id"]})
        assert restored["path"] == "notes/b.txt"
        assert (Path(directory) / "durable/git/desk/notes/b.txt").is_file()
        try:
            await api.invoke_read_only("desk/write", {"path": "notes/no.txt", "content": "no"})
        except Refused:
            pass
        else:
            raise AssertionError("read-only gateway accepted a Desk mutation")

        outsider = WorkspaceApplication(
            DeskFactory(StorageCatalog(storage_root=Path(directory))),
            actor=lambda: WorkspaceActor("member", (), False),
        )
        try:
            outsider.list_desk()
        except PermissionError as error:
            assert "founder-only" in str(error)
        else:
            raise AssertionError("central private Desk was visible to a non-founder")


def main() -> int:
    asyncio.run(check())
    print("oc_app Desk: Contexture controllers retain Storage CAS/trash authority")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
