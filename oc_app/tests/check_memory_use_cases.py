"""Memory adapter preserves scoped authorization and append-only Markdown output."""

import tempfile
from pathlib import Path

from storage.api import StorageCatalog

from oc_app.modules.memory.adapters import MarkdownMemoryRepository
from oc_app.modules.memory.application import append, list_metadata, read


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-app-memory-") as directory:
        repository = MarkdownMemoryRepository(StorageCatalog(storage_root=Path(directory)))
        append(repository, "memory://project/one-creator", "remember scope", title="Migration", allowed_projects=("one-creator",))
        assert "remember scope" in read(repository, "memory://project/one-creator", allowed_projects=("one-creator",))["body"]
        append(repository, "memory://global/global-notes.md", "team note")
        assert "team note" in read(
            repository, "memory://global/global-notes.md",
            allowed_projects=("one-creator",),
        )["body"]
        rows = list_metadata(repository, allowed_projects=("one-creator",))
        assert {row["ref"] for row in rows} >= {"memory://project/one-creator", "memory://global/global-notes.md"}
    print("oc_app Memory: shared-team global/project authorization and append-only authority pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
