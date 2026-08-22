"""Memory work-unit model, Storage addressing, and atomic document contract."""

import tempfile
from pathlib import Path

from storage.api import StorageCatalog

from oc_app.domains.memory.infrastructure import StorageWorkUnitRepository
from oc_app.domains.memory.use_cases import list_work_units, open_work_unit, read_work_document, write_work_document


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-app-memory-unit-") as directory:
        repository = StorageWorkUnitRepository(StorageCatalog(storage_root=Path(directory)))
        opened = open_work_unit(repository, "alpha", "wi_123-demo")
        assert opened["ref"] == "work://alpha/wi_123-demo"
        assert Path(opened["path"], "context").is_dir() and Path(opened["path"], "reports").is_dir()
        written = write_work_document(repository, "work://alpha/wi_123-demo/context/spec.md", "# Spec", owner="founder")
        assert written == {"ref": "work://alpha/wi_123-demo/context/spec.md", "bytes": written["bytes"], "owner": "founder", "tier": 1}
        text = Path(opened["path"], "context/spec.md").read_text(encoding="utf-8")
        assert "doc: note" in text and "tier: 1" in text and "owner: founder" in text and text.endswith("# Spec")
        raw = write_work_document(repository, "work://alpha/wi_123-demo/outputs/result.yaml", "ok: true\n", owner="runner", doc="result", tier=3, workitem_ref=None)
        assert raw["tier"] == 3 and Path(opened["path"], "outputs/result.yaml").read_text(encoding="utf-8") == "ok: true\n"
        listed = list_work_units(repository, "alpha")
        assert listed == {"project_ref": "project://alpha", "units": ["work://alpha/wi_123-demo"]}
        directory_read = read_work_document(repository, "work://alpha/wi_123-demo")
        assert directory_read["kind"] == "listing" and directory_read["entries"] == ["context/spec.md"]
        document_read = read_work_document(repository, "work://alpha/wi_123-demo/context/spec.md", byte_budget=3)
        assert document_read["kind"] == "document" and document_read["content"] == "---" and document_read["truncated"]
        assert document_read["front"]["owner"] == "founder" and document_read["project_ref"] == "project://alpha"
        for bad in ("work://alpha/wi_123-demo/../../secret.md", "work://alpha/wi_BAD/context/a.md"):
            try:
                write_work_document(repository, bad, "x", owner="founder")
            except ValueError:
                pass
            else:
                raise AssertionError(f"accepted unsafe work-memory ref: {bad}")
    print("oc_app Memory work units: Storage addressing, frontmatter, and traversal checks pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
