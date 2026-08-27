"""Application façade for a principal's Desk and execution workspaces."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from oc_app.platform.context_storage import ContextTree
from storage.health import read_receipt

from ..api import WorkspaceActor
from ..domain import parse_work_unit_ref, validate_frontmatter, validate_project, validate_unit
from .ports import DeskRepositoryFactory, WorkUnitRepository


@dataclass(slots=True)
class WorkspaceApplication:
    desks: DeskRepositoryFactory
    work_units: WorkUnitRepository
    actor: Callable[[], WorkspaceActor]

    def _desk(self):
        return self.desks.for_principal(self.actor().principal_id)

    def _authorize_project(self, project: str) -> str:
        value = validate_project(project)
        actor = self.actor()
        if not actor.founder and value not in set(actor.allowed_projects):
            raise PermissionError(f"project://{value}")
        return value

    def list_desk(self, path: str = "", limit: int = 200) -> dict:
        return self._desk().list_metadata(path, limit=limit)

    def stat_desk(self, path: str = "") -> dict:
        return self._desk().stat(path)

    def read_desk(self, path: str, byte_budget: int = 262_144) -> dict:
        return self._desk().read(path, byte_budget=byte_budget)

    def write_desk(self, path: str, data: bytes, expected_etag: str | None = None) -> dict:
        return self._desk().write(path, data, expected_etag=expected_etag)

    def mkdir_desk(self, path: str) -> dict:
        return self._desk().mkdir(path)

    def move_desk(self, source: str, target: str, expected_etag: str) -> dict:
        return self._desk().move(source, target, expected_etag=expected_etag)

    def trash_desk(self, path: str, expected_etag: str) -> dict:
        return self._desk().trash(path, expected_etag=expected_etag)

    def restore_desk(self, trash_id: str) -> dict:
        return self._desk().restore(trash_id)

    def storage_health(self) -> dict:
        """Read the last safe receipt; never run Storage Doctor on a request."""
        return read_receipt()

    def open_work_unit(self, project: str, unit: str) -> dict:
        return self.work_units.create_unit(self._authorize_project(project), validate_unit(unit))

    def read_work_document(self, ref: str, byte_budget: int = 262_144) -> dict:
        target = parse_work_unit_ref(ref)
        self._authorize_project(target.project)
        return self.work_units.read_document(target, byte_budget=byte_budget)

    def write_work_document(self, ref: str, body: str, doc: str = "note", tier: int = 1,
                            workitem_ref: str | None = None) -> dict:
        target = parse_work_unit_ref(ref, require_document=True)
        self._authorize_project(target.project)
        front = validate_frontmatter(
            doc=doc, tier=tier, owner=self.actor().principal_id,
            workitem_ref=workitem_ref if workitem_ref is not None
            else f"workitem://{target.project}/{target.unit.split('-', 1)[0]}",
        )
        return self.work_units.write_document(target, body, front=front)

    def write_system_document(self, ref: str, body: str, front: dict) -> dict:
        target = parse_work_unit_ref(ref, require_document=True)
        self._authorize_project(target.project)
        checked = validate_frontmatter(
            doc=front.get("doc"), tier=front.get("tier"), owner=front.get("owner"),
            workitem_ref=front.get("workitem_ref"),
        )
        return self.work_units.write_document(target, body, front=checked)

    def list_work_units(self, project: str) -> dict:
        value = self._authorize_project(project)
        return {"project_ref": f"project://{value}",
                "units": [f"work://{value}/{unit}" for unit in self.work_units.list_units(value)]}

    def archive_work_unit(self, project: str, unit: str) -> dict:
        return self.work_units.archive_unit(self._authorize_project(project), validate_unit(unit))

    def list_work_context(self, unit_ref: str, *, path: str = "", limit: int = 200) -> dict:
        tree = self._context_tree(unit_ref)
        return tree.list(path, limit=limit)

    def read_work_context(self, unit_ref: str, *, path: str,
                          byte_budget: int = 262_144) -> dict:
        return self._context_tree(unit_ref).read(path, byte_budget=byte_budget)

    def write_work_context(self, unit_ref: str, *, path: str, body: str,
                           expected_etag: str | None = None) -> dict:
        return self._context_tree(unit_ref).write(path, body, expected_etag=expected_etag)

    def append_work_context(self, unit_ref: str, *, path: str, body: str,
                            title: str | None = None,
                            expected_etag: str | None = None) -> dict:
        return self._context_tree(unit_ref).append(
            path, body, title=title, expected_etag=expected_etag)

    def harvest_work_unit(self, project: str, unit: str) -> dict:
        project, unit = self._authorize_project(project), validate_unit(unit)
        grouped: dict[str, list[dict]] = {}
        documents, pending = [], []
        for row in self.work_units.scan_documents(project, unit):
            front, name = row["front"], row["file"]
            entries = [value for value in (front.get("harvest") or []) if isinstance(value, str)]
            documents.append({"file": name, "doc": front.get("doc"), "status": front.get("status"),
                              "harvest_count": len(entries)})
            if front.get("status") not in ("done", "integrated") and not entries:
                pending.append(f"{name}(status={front.get('status')})")
            for entry in entries:
                destination, _, note = entry.partition(":")
                grouped.setdefault(destination.strip(), []).append({"file": name, "note": note.strip()})
        durable = {"memory", "notebook", "records", "artifact"}
        return {"work_unit_ref": f"work://{project}/{unit}", "documents": documents,
                "harvest": grouped, "pending": pending,
                "long_term_count": sum(len(rows) for name, rows in grouped.items() if name in durable),
                "blocking": False}

    def local_work_unit_path(self, project: str, unit: str) -> Path:
        """Temporary local-adapter bridge for the file-coupled Kanboard store."""
        return self.work_units.unit_path(self._authorize_project(project), validate_unit(unit))

    def _context_tree(self, unit_ref: str) -> ContextTree:
        target = parse_work_unit_ref(unit_ref)
        self._authorize_project(target.project)
        root = self.work_units.context_path(target.project, target.unit)
        return ContextTree(root, ref_prefix=target.uri)


__all__ = ["WorkspaceApplication"]
