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


#: Migration ``project.v3`` (round two, 01-15): rewrites the seven retired
#: fields of older ``project`` rows into the current shape once, in place. It
#: only UPDATEs (``project`` is on the desktop client's durable-table list, so
#: the row count never changes) and running it again changes nothing:
#: ``area`` becomes ``parent`` when no parent is set; ``category``/``division``
#: and each of ``goals`` become ``category:``/``division:``/``goal:`` tags; the
#: inert ``area``/``goal`` tags become Types; ``members``, ``components``,
#: ``board`` and ``document_policy`` are dropped.
LEGACY_PROJECT_FIELDS_SQL = """
UPDATE project SET doc = json_set(doc, '$.parent', json_extract(doc, '$.area'))
 WHERE json_type(doc, '$.area') = 'text' AND json_type(doc, '$.parent') IS NULL;
UPDATE project SET doc = json_remove(json_set(doc,
  '$.tags', (SELECT json_group_array(value) FROM (SELECT DISTINCT value FROM (
      SELECT value FROM json_each(project.doc, '$.tags')
       WHERE json_type(project.doc, '$.tags') = 'array' AND value NOT IN ('area', 'goal')
      UNION ALL SELECT 'category:' || json_extract(project.doc, '$.category')
       WHERE json_type(project.doc, '$.category') = 'text'
      UNION ALL SELECT 'division:' || json_extract(project.doc, '$.division')
       WHERE json_type(project.doc, '$.division') = 'text'
      UNION ALL SELECT 'goal:' || value FROM json_each(project.doc, '$.goals')
       WHERE json_type(project.doc, '$.goals') = 'array'
    ) ORDER BY value)),
  '$.types', (SELECT json_group_array(value) FROM (SELECT DISTINCT value FROM (
      SELECT value FROM json_each(project.doc, '$.types')
       WHERE json_type(project.doc, '$.types') = 'array'
      UNION ALL SELECT value FROM json_each(project.doc, '$.tags')
       WHERE json_type(project.doc, '$.tags') = 'array' AND value IN ('area', 'goal')
    ) ORDER BY value))),
  '$.area', '$.category', '$.division', '$.goals', '$.members', '$.components', '$.board',
  '$.document_policy')
 WHERE json_type(doc, '$.area') IS NOT NULL OR json_type(doc, '$.category') IS NOT NULL
    OR json_type(doc, '$.division') IS NOT NULL OR json_type(doc, '$.goals') IS NOT NULL
    OR json_type(doc, '$.members') IS NOT NULL OR json_type(doc, '$.components') IS NOT NULL
    OR json_type(doc, '$.board') IS NOT NULL OR json_type(doc, '$.document_policy') IS NOT NULL
    OR EXISTS (SELECT 1 FROM json_each(project.doc, '$.tags')
               WHERE json_type(project.doc, '$.tags') = 'array' AND value IN ('area', 'goal'));
"""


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
        value.update({name: row[name] for name in ("slug", "owner_ref", "status", "exposure", "revision", "created_at", "updated_at")})
        return Project.model_validate(value)


__all__ = ["LEGACY_PROJECT_FIELDS_SQL", "ObjectDbProjectRepository", "ProjectConflictError", "ProjectNotFoundError"]
