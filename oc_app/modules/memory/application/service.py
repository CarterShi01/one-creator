"""Memory application façade fixing caller identity at the invocation boundary."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ..api import MemoryActor
from ..domain import MemoryReferenceError, parse_task_context_ref
from .documents import MemoryUnauthorized
from .documents import append, ingest_adr, list_metadata, read
from .ports import DocumentRepository


@dataclass(slots=True)
class MemoryApplication:
    documents: DocumentRepository
    actor: Callable[[], MemoryActor]
    task_context: Any | None = None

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
        try:
            task_ref = parse_task_context_ref(uri)
        except MemoryReferenceError:
            task_ref = None
        if task_ref is not None:
            if not actor.founder and task_ref.project not in set(actor.allowed_projects):
                raise MemoryUnauthorized(task_ref.uri)
            if self.task_context is None:
                raise RuntimeError("Task Context Memory storage is unavailable")
            if not task_ref.path:
                return self.task_context.list(task_ref.project, task_ref.task_id)
            value = self.task_context.read(
                task_ref.project, task_ref.task_id, task_ref.path,
                byte_budget=byte_budget,
            )
            content = str(value.pop("content"))
            return {
                **value, "ref": task_ref.uri, "scope": "task",
                "project": task_ref.project, "task_id": task_ref.task_id,
                "body": content,
            }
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

__all__ = ["MemoryApplication"]
