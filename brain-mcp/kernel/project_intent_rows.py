"""The Project Intent citizen's row store, backed by the central Object DB.

Project Intent nodes join the other center-backed citizens (area, goal, focus,
project, workitem) in `oc.object-db` rather than getting a storage backend of
their own.

This is not `ObjectRows`, and the reason is the table it has to speak to.
`project_intent_node` was created with a composite primary key `(project, id)`
plus a foreign key to `project(slug)` with `ON DELETE CASCADE`, while
`ObjectRows` addresses every table through a single key column. The citizen's
own key is the whole ref, `project-intent://<project>/<node-id>`, so this
module maps ref ↔ (project, id) and leaves the table shape alone.

Keeping the composite key is deliberate: it is what makes the cascade work, so
deleting a project cannot leave its intent graph behind as orphan rows that
still answer queries. Flattening the table to a single `ref` column to reuse
`ObjectRows` would trade that referential integrity for the reuse of about
forty lines.

CAS semantics are copied from `ObjectRows.put_row` exactly, on purpose: a new
row must be revision 1 and carry no expectation, an update must present the
current revision and increment by exactly one, and the comparison happens
inside the same statement rather than as check-then-act.
"""

from __future__ import annotations

import contextlib
import json

import object_store
from domain import ConflictError

_TABLE = "project_intent_node"
_SCHEME = "project-intent://"

# Columns the table promotes out of the document for indexing. Everything else
# round-trips through `doc`.
_PROMOTED = ("project", "id", "kind", "revision")


def _split(ref):
    """`project-intent://<project>/<node>` → (project, node).

    A malformed ref returns `(None, None)` rather than raising: the callers here
    are store primitives whose contract is "absent" for anything unresolvable,
    and the syntax layer already lives in the domain's own ref parser.
    """
    text = str(ref or "")
    if not text.startswith(_SCHEME):
        return None, None
    rest = text[len(_SCHEME):]
    project, sep, node = rest.partition("/")
    if not sep or not project or not node or "/" in node:
        return None, None
    return project, node


class ProjectIntentRows:
    """Expose `project_intent_node` through the InjectedStore row interface."""

    def __init__(self, *, path=None):
        self.path = path
        self.label = "storage://oc.object-db#%s" % _TABLE

    def _connect(self):
        return object_store.connect(self.path)

    @staticmethod
    def _decode(row):
        document = json.loads(row["doc"])
        # the promoted columns are the authority for identity and version; the
        # document carries the rest. Rebuilding the ref here rather than storing
        # it keeps one representation of identity in the table.
        document["ref"] = "%s%s/%s" % (_SCHEME, row["project"], row["id"])
        document["kind"] = row["kind"]
        document["revision"] = int(row["revision"])
        return document

    def rows(self):
        with contextlib.closing(self._connect()) as connection:
            found = connection.execute(
                "SELECT * FROM %s ORDER BY project, id" % _TABLE).fetchall()
            return [self._decode(row) for row in found]

    def get_row(self, key):
        project, node = _split(key)
        if project is None:
            return None
        with contextlib.closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM %s WHERE project=? AND id=?" % _TABLE,
                (project, node)).fetchone()
            return self._decode(row) if row is not None else None

    def put_row(self, key, entry, expected=None):
        project, node = _split(key)
        if project is None:
            raise ValueError("invalid project-intent ref: %r" % key)

        if entry is None:
            with contextlib.closing(self._connect()) as connection, object_store.txn(connection):
                connection.execute(
                    "DELETE FROM %s WHERE project=? AND id=?" % _TABLE, (project, node))
            return False

        document = {name: value for name, value in dict(entry).items()
                    if name not in ("ref",)}
        kind = str(document.get("kind") or "")
        revision = int(document.get("revision") or 0)
        if not kind:
            raise ValueError("project-intent row requires a kind")

        with contextlib.closing(self._connect()) as connection, object_store.txn(connection):
            current = connection.execute(
                "SELECT revision FROM %s WHERE project=? AND id=?" % _TABLE,
                (project, node)).fetchone()
            created = current is None
            actual = int(current[0]) if current is not None else None
            if created:
                if expected is not None:
                    raise ConflictError("%s revision is %r, expected %r" % (key, actual, expected))
                if revision != 1:
                    raise ConflictError("new %s revision must be 1" % key)
            else:
                if expected is None:
                    raise ConflictError("expected revision is required for %s" % key)
                if actual != expected:
                    raise ConflictError("%s revision is %r, expected %r" % (key, actual, expected))
                if revision != actual + 1:
                    raise ConflictError("%s replacement revision must increment by one" % key)

            doc = json.dumps(
                {name: value for name, value in document.items() if name not in _PROMOTED},
                ensure_ascii=False, sort_keys=True)
            if created:
                connection.execute(
                    "INSERT INTO %s(project, id, kind, revision, doc) VALUES(?,?,?,?,?)" % _TABLE,
                    (project, node, kind, revision, doc))
            else:
                cursor = connection.execute(
                    "UPDATE %s SET kind=?, revision=?, doc=? "
                    "WHERE project=? AND id=? AND revision=?" % _TABLE,
                    (kind, revision, doc, project, node, expected))
                if cursor.rowcount != 1:
                    raise ConflictError("%s changed during update" % key)
        return created

    def restore_row(self, key, value):
        """Rollback baseline restore; bypasses CAS by design, same as elsewhere."""
        project, node = _split(key)
        if project is None:
            raise ValueError("invalid project-intent ref: %r" % key)
        with contextlib.closing(self._connect()) as connection, object_store.txn(connection):
            if value is None:
                connection.execute(
                    "DELETE FROM %s WHERE project=? AND id=?" % _TABLE, (project, node))
                return
            document = {name: item for name, item in dict(value).items() if name != "ref"}
            doc = json.dumps(
                {name: item for name, item in document.items() if name not in _PROMOTED},
                ensure_ascii=False, sort_keys=True)
            connection.execute(
                "INSERT INTO %s(project, id, kind, revision, doc) VALUES(?,?,?,?,?) "
                "ON CONFLICT(project, id) DO UPDATE SET kind=excluded.kind, "
                "revision=excluded.revision, doc=excluded.doc" % _TABLE,
                (project, node, str(document.get("kind") or ""),
                 int(document.get("revision") or 1), doc))

    def max_ordinal(self, project_ref, kind):
        """Highest ordinal recorded for one (project, kind), or 0 when there is none.

        Reading it from the table rather than an in-process counter is what lets
        ordering survive a restart; a counter in memory would restart at the
        beginning and collide with everything already stored.
        """
        project = str(project_ref or "").replace("project://", "", 1)
        with contextlib.closing(self._connect()) as connection:
            rows = connection.execute(
                "SELECT doc FROM %s WHERE project=? AND kind=?" % _TABLE,
                (project, kind)).fetchall()
        best = 0
        for row in rows:
            try:
                best = max(best, int(json.loads(row["doc"]).get("ordinal") or 0))
            except (ValueError, TypeError):
                continue
        return best
