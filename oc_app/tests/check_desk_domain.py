"""Exercise the Desk controller only with a host-bound Storage repository."""

from __future__ import annotations

import asyncio
import tempfile

from contexture import Channels
from contexture.core.model.system_api import Refused, SystemAPI
from contexture.server.application import compile_parts

from oc_app.capabilities.desk import DeskRole
from oc_app.tests.content_fixture import ContentFixture, content_fixture
from oc_app.modules.desk.api import DeskActor
from oc_app.modules.desk.application import DeskApplication


class DeskChannels(Channels):
    def __init__(self, content: ContentFixture) -> None:
        self.desk_api = DeskApplication(
            content.desks,
            actor=lambda: DeskActor("founder", (), True),
        )


async def check() -> None:
    with (tempfile.TemporaryDirectory(prefix="oc-app-desk-domain-") as directory,
          content_fixture(directory) as content):
        compiled = compile_parts(name="desk-domain", roots=(DeskRole,), channels=DeskChannels(content))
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
        assert content.store.read("content/desk/notes/b.txt", byte_budget=100)["data"] == b"hello"
        try:
            await api.invoke_read_only("desk/write", {"path": "notes/no.txt", "content": "no"})
        except Refused:
            pass
        else:
            raise AssertionError("read-only gateway accepted a Desk mutation")

        outsider = DeskApplication(
            content.desks,
            actor=lambda: DeskActor("member", (), False),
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
