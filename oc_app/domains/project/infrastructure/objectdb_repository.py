"""Central Object DB adapter for Project truth and its membership projection."""

from __future__ import annotations

import contextlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from oc_app.persistence.object_db import connect, immediate_transaction

from ..models.entities import Project


class ProjectNotFoundError(KeyError):
    pass


class ProjectConflictError(RuntimeError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class ObjectDbProjectRepository:
    def __init__(self, path: str | Path | None = None) -> None:
        self._path = path

    def projects(self) -> list[Project]:
        with contextlib.closing(connect(self._path)) as connection:
            rows = connection.execute("SELECT * FROM project ORDER BY slug").fetchall()
            return [self._decode(connection, row) for row in rows]

    def project(self, slug: str) -> Project:
        with contextlib.closing(connect(self._path)) as connection:
            row = connection.execute("SELECT * FROM project WHERE slug=?", (slug,)).fetchone()
            if row is None:
                raise ProjectNotFoundError(f"no project named {slug!r}")
            return self._decode(connection, row)

    def put(self, candidate: Project, *, expected_revision: int | None) -> bool:
        """Persist a fully validated Project under compare-and-set."""

        # Legacy ObjectRows omits optional ``None`` values from its JSON
        # document.  Preserve that physical representation so a cut-over write
        # remains indistinguishable from the established Project authority.
        document = candidate.model_dump(mode="json", exclude_none=True)
        members = document.pop("members", None) or []
        context = document.pop("context")
        for name in ("slug", "owner_ref", "status", "exposure", "revision", "created_at", "updated_at"):
            document.pop(name, None)
        values = {
            "slug": candidate.slug, "owner_ref": candidate.owner_ref, "status": candidate.status,
            "exposure": candidate.exposure, "revision": candidate.revision,
            "created_at": candidate.created_at, "updated_at": candidate.updated_at,
            "context_json": json.dumps(context, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
            "doc": json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
        }
        with contextlib.closing(connect(self._path)) as connection, immediate_transaction(connection):
            current = connection.execute("SELECT revision FROM project WHERE slug=?", (candidate.slug,)).fetchone()
            if current is None:
                if expected_revision is not None or candidate.revision != 1:
                    raise ProjectConflictError(f"new project {candidate.slug!r} must have revision 1")
                columns = list(values)
                connection.execute(f"INSERT INTO project({','.join(columns)}) VALUES({','.join('?' for _ in columns)})",
                                   tuple(values[name] for name in columns))
                created = True
            else:
                actual = int(current[0])
                if expected_revision is None or actual != expected_revision or candidate.revision != actual + 1:
                    raise ProjectConflictError(f"project {candidate.slug!r} revision conflict")
                names = [name for name in values if name != "slug"]
                result = connection.execute(
                    f"UPDATE project SET {','.join(f'{name}=?' for name in names)} WHERE slug=? AND revision=?",
                    [values[name] for name in names] + [candidate.slug, expected_revision],
                )
                if result.rowcount != 1:
                    raise ProjectConflictError(f"project {candidate.slug!r} changed during update")
                created = False
            connection.execute("DELETE FROM project_member WHERE project=?", (candidate.slug,))
            connection.executemany("INSERT INTO project_member(project, principal_ref) VALUES(?, ?)",
                                    [(candidate.slug, f"principal://{member}") for member in sorted(set(members))])
        return created

    @staticmethod
    def next_revision(current: Project | None) -> dict[str, Any]:
        now = _now()
        return {"owner_ref": current.owner_ref if current else "principal://founder",
                "revision": (current.revision + 1) if current else 1,
                "created_at": current.created_at if current else now, "updated_at": now}

    @staticmethod
    def _decode(connection: Any, row: Any) -> Project:
        value = json.loads(row["doc"])
        value.update({name: row[name] for name in ("slug", "owner_ref", "status", "exposure", "revision", "created_at", "updated_at")})
        value["context"] = json.loads(row["context_json"])
        value["members"] = [member[0].removeprefix("principal://") for member in connection.execute(
            "SELECT principal_ref FROM project_member WHERE project=? ORDER BY principal_ref", (row["slug"],)).fetchall()]
        return Project.model_validate(value)


__all__ = ["ObjectDbProjectRepository", "ProjectConflictError", "ProjectNotFoundError"]
