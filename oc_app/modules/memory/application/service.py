"""Memory application façade fixing caller identity at the invocation boundary."""

from collections.abc import Callable
from dataclasses import dataclass

from ..api import MemoryActor
from ...workspace.api import WorkspaceAPI
from .documents import append, ingest_adr, list_metadata, read
from .ports import DocumentRepository


@dataclass(slots=True)
class MemoryApplication:
    documents: DocumentRepository
    workspace: WorkspaceAPI
    actor: Callable[[], MemoryActor]

    def list_metadata(self) -> dict:
        actor = self.actor()
        rows = list_metadata(
            self.documents,
            allowed_projects=actor.allowed_projects,
            founder=actor.founder,
        )
        return {"entries": rows, "count": len(rows)}

    def read(self, uri: str, byte_budget: int = 256 * 1024) -> dict:
        actor = self.actor()
        return read(self.documents, uri, allowed_projects=actor.allowed_projects,
                    founder=actor.founder, byte_budget=byte_budget)

    def append(self, uri: str, body: str, title: str | None = None) -> dict:
        actor = self.actor()
        return append(self.documents, uri, body, title=title,
                      allowed_projects=actor.allowed_projects, founder=actor.founder)

    def ingest_adr(self, markdown: str) -> dict:
        actor = self.actor()
        return ingest_adr(self.documents, markdown, project=actor.selected_project,
                          allowed_projects=actor.allowed_projects, founder=actor.founder)

    def open_work_unit(self, project: str, unit: str) -> dict:
        return self.workspace.open_work_unit(project, unit)

    def write_work_document(self, ref: str, body: str, doc: str = "note", tier: int = 1,
                            workitem_ref: str | None = None) -> dict:
        return self.workspace.write_work_document(
            ref, body, doc=doc, tier=tier, workitem_ref=workitem_ref
        )


__all__ = ["MemoryApplication"]
