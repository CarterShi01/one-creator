"""Object DB adapter for WorkItem aggregates."""

from __future__ import annotations

import contextlib
import json
from pathlib import Path

from oc_app.platform.persistence.object_db import connect, immediate_transaction

from ..domain.entities import WorkItem
from ..domain.refs import parse_workitem_ref


class WorkItemConflictError(RuntimeError):
    pass


class ObjectDbWorkItemRepository:
    def __init__(self, path: str | Path | None = None) -> None:
        self._path = path

    def items(self, project: str | None = None) -> list[WorkItem]:
        with contextlib.closing(connect(self._path)) as connection:
            if project:
                rows = connection.execute("SELECT * FROM workitem WHERE project=? ORDER BY ref", (project.removeprefix("project://"),)).fetchall()
            else:
                rows = connection.execute("SELECT * FROM workitem ORDER BY ref").fetchall()
        return [self._decode(row) for row in rows]

    def item(self, ref: str) -> WorkItem:
        with contextlib.closing(connect(self._path)) as connection:
            row = connection.execute("SELECT * FROM workitem WHERE ref=?", (ref,)).fetchone()
        if row is None:
            raise KeyError(ref)
        return self._decode(row)

    def put(self, item: WorkItem, *, expected_revision: int | None) -> bool:
        with contextlib.closing(connect(self._path)) as connection, immediate_transaction(connection):
            return self._put(connection, item, expected_revision=expected_revision)

    def put_many(self, changes: list[tuple[WorkItem, int]]) -> None:
        """Apply a migration batch in one IMMEDIATE transaction.

        Every row is checked by revision before the transaction commits, so a
        concurrent edit rolls the entire batch back instead of leaving a
        half-migrated placement policy set.
        """
        with contextlib.closing(connect(self._path)) as connection, immediate_transaction(connection):
            for item, expected_revision in changes:
                self._put(connection, item, expected_revision=expected_revision)

    @staticmethod
    def _put(connection, item: WorkItem, *, expected_revision: int | None) -> bool:
        project, _ = parse_workitem_ref(item.ref)
        value = item.model_dump(mode="json")
        runtime = value.pop("runtime")
        # Indexed runtime binding columns are duplicated into the central row;
        # the document retains only the non-indexed diagnostic field.
        value["runtime"] = {"last_error": runtime["last_error"]}
        for name in ("ref", "id", "project_ref", "created_by_ref", "status", "revision", "created_at", "updated_at"):
            value.pop(name, None)
        columns = {"ref": item.ref, "id": item.id, "project": project, "owner_ref": item.created_by_ref,
                   "status": item.status, "board_ref": runtime["board_ref"], "root_card_ref": runtime["root_card_ref"],
                   "binding_state": runtime["binding_state"], "revision": item.revision, "created_at": item.created_at,
                   "updated_at": item.updated_at,
                   "doc": json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))}
        if "context_json" in {row[1] for row in connection.execute("PRAGMA table_info(workitem)")}:
            columns["context_json"] = "{}"
        current = connection.execute("SELECT revision FROM workitem WHERE ref=?", (item.ref,)).fetchone()
        if current is None:
            if expected_revision is not None or item.revision != 1:
                raise WorkItemConflictError("new WorkItem must start at revision 1")
            names = list(columns)
            connection.execute(f"INSERT INTO workitem({','.join(names)}) VALUES({','.join('?' for _ in names)})", tuple(columns[name] for name in names))
            return True
        if expected_revision is None or int(current[0]) != expected_revision or item.revision != expected_revision + 1:
            raise WorkItemConflictError("WorkItem revision conflict")
        names = [name for name in columns if name != "ref"]
        changed = connection.execute(f"UPDATE workitem SET {','.join(f'{name}=?' for name in names)} WHERE ref=? AND revision=?",
                                     [columns[name] for name in names] + [item.ref, expected_revision]).rowcount
        if changed != 1:
            raise WorkItemConflictError("WorkItem changed during update")
        return False

    @staticmethod
    def _decode(row) -> WorkItem:
        value = json.loads(row["doc"])
        if "work_unit_ref" not in value and "context_json" in row.keys():
            legacy = json.loads(row["context_json"])
            sources = legacy.get("sources") if isinstance(legacy, dict) else []
            value["work_unit_ref"] = next(
                (source.get("ref") for source in sources or []
                 if source.get("id") == "work-unit" and source.get("kind") == "work-unit"
                 and source.get("required")
                 and not source.get("disabled")), None)
        value.update({"ref": row["ref"], "id": row["id"], "project_ref": f"project://{row['project']}", "created_by_ref": row["owner_ref"],
                      "status": row["status"], "revision": row["revision"], "created_at": row["created_at"], "updated_at": row["updated_at"],
                      "runtime": {"board_ref": row["board_ref"], "root_card_ref": row["root_card_ref"],
                      "binding_state": row["binding_state"], "last_error": (json.loads(row["doc"]).get("runtime") or {}).get("last_error")}})
        return WorkItem.model_validate(value)


__all__ = ["ObjectDbWorkItemRepository", "WorkItemConflictError"]
