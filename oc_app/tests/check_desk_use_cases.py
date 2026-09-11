"""Workspace application preserves Storage's Desk CAS/trash semantics."""

import tempfile
from pathlib import Path

from storage.api import StorageCatalog

from oc_app.modules.workspace.adapters import DeskFactory
from oc_app.modules.workspace.api import WorkspaceActor
from oc_app.modules.workspace.application import WorkspaceApplication


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-app-desk-") as directory:
        catalog = StorageCatalog(storage_root=Path(directory))
        from storage.context_cutover import initialize_fresh
        initialize_fresh(catalog, owner="founder")
        workspace = WorkspaceApplication(
            DeskFactory(catalog),
            actor=lambda: WorkspaceActor("founder", (), True),
        )
        workspace.mkdir_desk("notes")
        created = workspace.write_desk("notes/a.txt", b"hello")
        assert workspace.read_desk("notes/a.txt")["data"] == b"hello"
        moved = workspace.move_desk("notes/a.txt", "notes/b.txt", created["etag"])
        trashed = workspace.trash_desk("notes/b.txt", moved["etag"])
        restored = workspace.restore_desk(trashed["trash_id"])
        assert restored["path"] == "notes/b.txt"
        assert workspace.stat_desk("notes/b.txt")["kind"] == "file"
    print("oc_app Desk: Storage authority CAS, move, trash, and restore use cases pass")
    return 0


if __name__ == "__main__": raise SystemExit(main())
