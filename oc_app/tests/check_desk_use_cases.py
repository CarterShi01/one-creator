"""Desk use cases preserve Storage's CAS/trash semantics."""

import tempfile
from pathlib import Path

from oc_app.domains.desk.infrastructure import DeskFactory
from oc_app.domains.desk.use_cases import mkdir, move, read, restore, stat, trash, write


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-app-desk-") as directory:
        desk = DeskFactory(Path(directory)).for_principal("founder")
        mkdir(desk, "notes")
        created = write(desk, "notes/a.txt", b"hello")
        assert read(desk, "notes/a.txt")["data"] == b"hello"
        moved = move(desk, "notes/a.txt", "notes/b.txt", created["etag"])
        trashed = trash(desk, "notes/b.txt", moved["etag"])
        restored = restore(desk, trashed["trash_id"])
        assert restored["path"] == "notes/b.txt"
        assert stat(desk, "notes/b.txt")["kind"] == "file"
    print("oc_app Desk: Storage authority CAS, move, trash, and restore use cases pass")
    return 0


if __name__ == "__main__": raise SystemExit(main())
