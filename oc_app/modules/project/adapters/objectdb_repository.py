"""Central Object DB adapter for Project truth and its membership projection."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from storage.relational import SQLiteFactory, SQLiteRepository
from oc_app.bootstrap.storage import repository_factory

from ..domain.entities import Project


class ProjectNotFoundError(KeyError):
    pass


class ProjectConflictError(RuntimeError):
    pass


_LEGACY_TYPE_TAGS = frozenset({"area", "goal"})


class ObjectDbProjectRepository(SQLiteRepository):
    def __init__(self, path: str | Path | None = None, *, factory: SQLiteFactory | None = None,
                 connection=None) -> None:
        super().__init__(factory=repository_factory(path, factory=factory), connection=connection)

    def projects(self) -> list[Project]:
        with self._read() as connection:
            rows = connection.execute("SELECT * FROM project ORDER BY slug").fetchall()
            return [self._decode(connection, row) for row in rows]

    def project(self, slug: str) -> Project:
        with self._read() as connection:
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
        for name in ("slug", "owner_ref", "status", "exposure", "revision", "created_at", "updated_at"):
            document.pop(name, None)
        values = {
            "slug": candidate.slug, "owner_ref": candidate.owner_ref, "status": candidate.status,
            "exposure": candidate.exposure, "revision": candidate.revision,
            "created_at": candidate.created_at, "updated_at": candidate.updated_at,
            "doc": json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
        }
        with self._write() as connection:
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
        return created

    @staticmethod
    def _decode(connection: Any, row: Any) -> Project:
        value = json.loads(row["doc"])
        # Read-only bridge for a database that has not yet run the explicit
        # Project Tree cutover. New writes never emit these legacy fields.
        legacy_area = value.pop("area", None)
        legacy_category = value.pop("category", None)
        legacy_division = value.pop("division", None)
        legacy_goals = value.pop("goals", None) or []
        value.pop("members", None)
        # All Project capabilities are universal. Older rows may still carry
        # the retired all-enabled feature-switch document.
        value.pop("components", None)
        # Work owns its provider board and derives it from the stable Project
        # slug. Older Project rows may still carry this duplicate routing hint.
        value.pop("board", None)
        value.setdefault("parent", legacy_area)
        tags = set(value.get("tags") or [])
        types = set(value.get("types") or [])
        # Project Tree's first cutover temporarily encoded behavior-bearing
        # project kinds as inert tags. Read them into the explicit Type axis;
        # the next successful write persists only the new shape.
        types.update(tags & _LEGACY_TYPE_TAGS)
        tags.difference_update(_LEGACY_TYPE_TAGS)
        if legacy_category:
            tags.add(f"category:{legacy_category}")
        if legacy_division:
            tags.add(f"division:{legacy_division}")
        tags.update(f"goal:{goal}" for goal in legacy_goals)
        value["types"] = sorted(types)
        value["tags"] = sorted(tags)
        value.update({name: row[name] for name in ("slug", "owner_ref", "status", "exposure", "revision", "created_at", "updated_at")})
        return Project.model_validate(value)


__all__ = ["ObjectDbProjectRepository", "ProjectConflictError", "ProjectNotFoundError"]
