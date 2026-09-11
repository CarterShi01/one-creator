"""Object DB adapter for Project Intent nodes."""

from __future__ import annotations

import json
from pathlib import Path

from storage.relational import SQLiteFactory, SQLiteRepository
from oc_app.bootstrap.storage import repository_factory

from ..domain.entities import IntentNode, parse_ref


class IntentConflictError(RuntimeError):
    pass


class ObjectDbProjectIntentRepository(SQLiteRepository):
    def __init__(self, path: str | Path | None = None, *, factory: SQLiteFactory | None = None,
                 connection=None) -> None:
        super().__init__(factory=repository_factory(path, factory=factory), connection=connection)

    def nodes(self, project: str) -> list[IntentNode]:
        slug = project.removeprefix("project://")
        with self._read() as connection:
            rows = connection.execute("SELECT project,id,kind,revision,doc FROM project_intent_node WHERE project=? ORDER BY id", (slug,)).fetchall()
        return [self._decode(row) for row in rows]

    def node(self, ref: str) -> IntentNode:
        project, node_id = parse_ref(ref)
        with self._read() as connection:
            row = connection.execute("SELECT project,id,kind,revision,doc FROM project_intent_node WHERE project=? AND id=?", (project, node_id)).fetchone()
        if row is None:
            raise KeyError(ref)
        return self._decode(row)

    def put(self, node: IntentNode, *, expected_revision: int | None) -> bool:
        project, node_id = parse_ref(node.ref)
        # The legacy ProjectIntentRows document omits inapplicable optional
        # fields (for example ``truth`` on an intent).  Keep that established
        # Object DB representation; Pydantic restores the optional defaults on
        # read without changing the domain value.
        document = node.model_dump_json(exclude_none=True)
        with self._write() as connection:
            current = connection.execute("SELECT revision FROM project_intent_node WHERE project=? AND id=?", (project, node_id)).fetchone()
            if current is None:
                if expected_revision is not None or node.revision != 1:
                    raise IntentConflictError("new Project Intent node must start at revision 1")
                connection.execute("INSERT INTO project_intent_node(project,id,kind,revision,doc) VALUES(?,?,?,?,?)",
                                   (project, node_id, node.kind, node.revision, document))
                return True
            if expected_revision is None or int(current[0]) != expected_revision or node.revision != expected_revision + 1:
                raise IntentConflictError("Project Intent revision conflict")
            changed = connection.execute("UPDATE project_intent_node SET kind=?,revision=?,doc=? WHERE project=? AND id=? AND revision=?",
                                         (node.kind, node.revision, document, project, node_id, expected_revision)).rowcount
            if changed != 1:
                raise IntentConflictError("Project Intent changed during update")
            return False

    def max_ordinal(self, project: str, kind: str) -> int:
        return max((node.ordinal for node in self.nodes(project) if node.kind == kind), default=0)

    @staticmethod
    def _decode(row) -> IntentNode:
        """Rebuild values promoted out of the legacy JSON document.

        `ProjectIntentRows` deliberately stores identity, kind, and revision in
        indexed columns.  Keeping this reconstruction here lets both old rows
        and newly written rows be read without changing the shared authority's
        representation.
        """

        value = json.loads(row["doc"])
        value.update({"ref": f"project-intent://{row['project']}/{row['id']}",
                      "kind": row["kind"], "revision": row["revision"]})
        return IntentNode.model_validate(value)


__all__ = ["IntentConflictError", "ObjectDbProjectIntentRepository"]
