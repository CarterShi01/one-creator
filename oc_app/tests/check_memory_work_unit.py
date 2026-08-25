"""Workspace WorkUnit model, Storage addressing, and atomic document contract."""

import tempfile
from pathlib import Path

from storage.api import StorageCatalog

from oc_app.modules.workspace.adapters import DeskFactory, StorageWorkUnitRepository
from oc_app.modules.workspace.api import WorkspaceActor
from oc_app.modules.workspace.application import WorkspaceApplication


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-app-memory-unit-") as directory:
        repository = StorageWorkUnitRepository(StorageCatalog(storage_root=Path(directory)))
        workspace = WorkspaceApplication(
            DeskFactory(Path(directory)), repository,
            actor=lambda: WorkspaceActor("founder", ("alpha",), True),
        )
        opened = workspace.open_work_unit("alpha", "wi_123-demo")
        assert opened["ref"] == "work://alpha/wi_123-demo"
        assert Path(opened["path"], "context").is_dir() and Path(opened["path"], "reports").is_dir()
        written = workspace.write_work_document("work://alpha/wi_123-demo/context/spec.md", "# Spec")
        assert written == {"ref": "work://alpha/wi_123-demo/context/spec.md", "bytes": written["bytes"], "owner": "founder", "tier": 1}
        text = Path(opened["path"], "context/spec.md").read_text(encoding="utf-8")
        assert "doc: note" in text and "tier: 1" in text and "owner: founder" in text and text.endswith("# Spec")
        raw = workspace.write_work_document("work://alpha/wi_123-demo/outputs/result.yaml", "ok: true\n", doc="result", tier=3, workitem_ref=None)
        assert raw["tier"] == 3 and Path(opened["path"], "outputs/result.yaml").read_text(encoding="utf-8") == "ok: true\n"
        listed = workspace.list_work_units("alpha")
        assert listed == {"project_ref": "project://alpha", "units": ["work://alpha/wi_123-demo"]}
        directory_read = workspace.read_work_document("work://alpha/wi_123-demo")
        assert directory_read["kind"] == "listing" and directory_read["entries"] == ["context/spec.md"]
        document_read = workspace.read_work_document("work://alpha/wi_123-demo/context/spec.md", byte_budget=3)
        assert document_read["kind"] == "document" and document_read["content"] == "---" and document_read["truncated"]
        assert document_read["front"]["owner"] == "founder" and document_read["project_ref"] == "project://alpha"
        for bad in ("work://alpha/wi_123-demo/../../secret.md", "work://alpha/wi_BAD/context/a.md"):
            try:
                workspace.write_work_document(bad, "x")
            except ValueError:
                pass
            else:
                raise AssertionError(f"accepted unsafe work-memory ref: {bad}")
    print("oc_app Workspace work units: Storage addressing, frontmatter, and traversal checks pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
