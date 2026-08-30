"""Object DB storage for the current Project execution workspace."""

from __future__ import annotations

import contextlib
from pathlib import Path

from oc_app.platform.persistence.object_db import connect, immediate_transaction

from ..domain.workspace import ProjectWorkspace


class ObjectDbProjectWorkspaceRepository:
    def __init__(self, path: str | Path | None = None) -> None:
        self._path = path

    def workspace(self, project: str) -> ProjectWorkspace | None:
        with contextlib.closing(connect(self._path)) as connection:
            row = connection.execute(
                "SELECT doc FROM project_execution_workspace WHERE project=?", (project,),
            ).fetchone()
        return ProjectWorkspace.model_validate_json(row["doc"]) if row else None

    def workspaces(self) -> list[ProjectWorkspace]:
        with contextlib.closing(connect(self._path)) as connection:
            rows = connection.execute(
                "SELECT doc FROM project_execution_workspace ORDER BY project"
            ).fetchall()
        return [ProjectWorkspace.model_validate_json(row["doc"]) for row in rows]

    def put(self, value: ProjectWorkspace, *, expected_revision: int | None) -> bool:
        document = value.model_dump_json(exclude_none=True)
        with contextlib.closing(connect(self._path)) as connection, immediate_transaction(connection):
            current = connection.execute(
                "SELECT revision FROM project_execution_workspace WHERE project=?",
                (value.project,),
            ).fetchone()
            if current is None:
                if expected_revision is not None or value.revision != 1:
                    raise RuntimeError("a new Project workspace must start at revision 1")
                connection.execute(
                    "INSERT INTO project_execution_workspace("
                    "project,machine_ref,verification,revision,updated_at,doc) VALUES(?,?,?,?,?,?)",
                    (value.project, value.machine_ref, value.verification,
                     value.revision, value.updated_at, document),
                )
                return True
            actual = int(current["revision"])
            if expected_revision is None or actual != expected_revision:
                raise RuntimeError("Project workspace revision conflict")
            if value.revision != actual + 1:
                raise RuntimeError("Project workspace revision must increment by one")
            changed = connection.execute(
                "UPDATE project_execution_workspace SET machine_ref=?,verification=?,"
                "revision=?,updated_at=?,doc=? WHERE project=? AND revision=?",
                (value.machine_ref, value.verification, value.revision, value.updated_at,
                 document, value.project, expected_revision),
            ).rowcount
            if changed != 1:
                raise RuntimeError("Project workspace revision conflict")
        return False


__all__ = ["ObjectDbProjectWorkspaceRepository"]
