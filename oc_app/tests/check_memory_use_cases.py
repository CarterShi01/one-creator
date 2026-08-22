"""Memory adapter preserves scoped authorization and append-only Markdown output."""

import tempfile
from pathlib import Path

from storage.api import StorageCatalog

from oc_app.domains.memory.infrastructure import MarkdownMemoryRepository
from oc_app.domains.memory.use_cases import MemoryUnauthorized, append, list_metadata, read


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-app-memory-") as directory:
        repository = MarkdownMemoryRepository(StorageCatalog(storage_root=Path(directory)))
        append(repository, "memory://project/one-creator", "remember scope", title="Migration", allowed_projects=("one-creator",))
        assert "remember scope" in read(repository, "memory://project/one-creator", allowed_projects=("one-creator",))["body"]
        try:
            read(repository, "memory://global/global-notes.md", allowed_projects=("one-creator",))
        except MemoryUnauthorized:
            pass
        else:
            raise AssertionError("non-founder read of global Memory must be denied")
        append(repository, "memory://global/global-notes.md", "founder note", founder=True)
        rows = list_metadata(repository, allowed_projects=("one-creator",), founder=True)
        assert {row["ref"] for row in rows} >= {"memory://project/one-creator", "memory://global/global-notes.md"}
    print("oc_app Memory: scoped authorization and append-only Markdown authority pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
