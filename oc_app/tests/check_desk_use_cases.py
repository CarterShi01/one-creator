"""Desk application preserves Storage's Desk CAS/trash semantics."""

import tempfile
from oc_app.tests.content_fixture import content_fixture
from oc_app.modules.desk.api import DeskActor
from oc_app.modules.desk.application import DeskApplication


def main() -> int:
    with (tempfile.TemporaryDirectory(prefix="oc-app-desk-") as directory,
          content_fixture(directory) as content):
        desk = DeskApplication(
            content.desks,
            actor=lambda: DeskActor("founder", (), True),
        )
        desk.mkdir_desk("notes")
        created = desk.write_desk("notes/a.txt", b"hello")
        assert desk.read_desk("notes/a.txt")["data"] == b"hello"
        moved = desk.move_desk("notes/a.txt", "notes/b.txt", created["etag"])
        trashed = desk.trash_desk("notes/b.txt", moved["etag"])
        restored = desk.restore_desk(trashed["trash_id"])
        assert restored["path"] == "notes/b.txt"
        assert desk.stat_desk("notes/b.txt")["kind"] == "file"
    print("oc_app Desk: Storage authority CAS, move, trash, and restore use cases pass")
    return 0


if __name__ == "__main__": raise SystemExit(main())
