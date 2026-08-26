"""WorkItemContext uses the central Work Unit as its only medium."""

import tempfile
from pathlib import Path

from storage.api import StorageCatalog

from oc_app.capabilities.workitem.context_role import WorkItemContextRole
from oc_app.modules.workspace.adapters import DeskFactory, StorageWorkUnitRepository
from oc_app.modules.workspace.api import WorkspaceActor
from oc_app.modules.workspace.application import WorkspaceApplication


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-workitem-context-") as directory:
        catalog = StorageCatalog(storage_root=Path(directory))
        workspace = WorkspaceApplication(
            DeskFactory(catalog), StorageWorkUnitRepository(catalog),
            actor=lambda: WorkspaceActor("founder", ("one-creator",), True),
        )
        unit = "work://one-creator/wi_ship-release-ship-release"
        workspace.open_work_unit("one-creator", "wi_ship-release-ship-release")
        written = workspace.write_work_context(
            unit, path="context/handoff.md", body="Resume from Card 3.\n")
        assert workspace.read_work_context(
            unit, path="context/handoff.md")["content"] == "Resume from Card 3.\n"
        assert workspace.list_work_context(unit, path="context")["entries"][0]["etag"] == written["etag"]
        workspace.archive_work_unit("one-creator", "wi_ship-release-ship-release")
        assert workspace.read_work_context(
            unit, path="context/handoff.md")["content"] == "Resume from Card 3.\n"
        assert {tool.name for tool in WorkItemContextRole().tools} == {"list", "read", "write", "append"}
        expected = Path(directory) / "durable/git/projects/one-creator/work/archive/wi_ship-release-ship-release/context/handoff.md"
        assert expected.is_file()
    print("oc_app WorkItemContext: central Work Unit medium and four-tool Role pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
