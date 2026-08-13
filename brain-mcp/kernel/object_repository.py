"""Adapt typed center tables to the domain ``InjectedStore`` contract.

The database owns transactions and CAS. Domain models continue to own fields and
invariants; repositories only project indexed columns and JSON documents.
"""

from __future__ import annotations

import contextlib
import json
from datetime import datetime, timezone

import object_store
from domain import ConflictError


_TABLES = {
    "area": {"key": "slug", "context": False,
             "indexed": ("owner_ref", "status", "revision", "created_at", "updated_at")},
    "goal": {"key": "slug", "context": True,
             "indexed": ("owner_ref", "area", "status", "revision", "created_at", "updated_at")},
    "focus": {"key": "id", "context": False,
              "indexed": ("owner_ref", "revision", "created_at", "updated_at")},
    "project": {"key": "slug", "context": True,
                "indexed": ("owner_ref", "status", "exposure", "revision",
                            "created_at", "updated_at")},
    "workitem": {"key": "ref", "context": True,
                 "indexed": ("id", "project", "owner_ref", "status", "board_ref",
                             "root_card_ref", "binding_state", "revision",
                             "created_at", "updated_at")},
}


def _now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _principal_ref(value):
    text = str(value or "")
    return text if text.startswith("principal://") else "principal://%s" % text


class ObjectRows:
    """Expose one typed center table through the InjectedStore row interface."""

    def __init__(self, table, *, path=None):
        if table not in _TABLES:
            raise ValueError("unsupported object table: %s" % table)
        self.table = table
        self.meta = _TABLES[table]
        self.path = path
        self.label = "storage://oc.object-db#%s" % table

    def _connect(self):
        return object_store.connect(self.path)

    def rows(self):
        with contextlib.closing(self._connect()) as connection:
            rows = connection.execute("SELECT * FROM %s ORDER BY %s" %
                                      (self.table, self.meta["key"])).fetchall()
            return [self._decode(connection, row) for row in rows]

    def get_row(self, key):
        with contextlib.closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM %s WHERE %s=?" % (self.table, self.meta["key"]),
                (key,)).fetchone()
            return self._decode(connection, row) if row is not None else None

    def put_row(self, key, entry, expected=None):
        if entry is None:
            with contextlib.closing(self._connect()) as connection, object_store.txn(connection):
                connection.execute("DELETE FROM %s WHERE %s=?" %
                                   (self.table, self.meta["key"]), (key,))
            return False
        document = dict(entry)
        document.pop(self.meta["key"], None)
        context = document.pop("context", None)
        values = self._indexed(document)
        values[self.meta["key"]] = key
        values["doc"] = json.dumps(document, ensure_ascii=False, sort_keys=True)
        if self.meta["context"]:
            if not isinstance(context, dict):
                raise ValueError("%s.context must be an object" % self.table)
            values["context_json"] = json.dumps(context, ensure_ascii=False, sort_keys=True)

        with contextlib.closing(self._connect()) as connection, object_store.txn(connection):
            current = connection.execute(
                "SELECT revision FROM %s WHERE %s=?" % (self.table, self.meta["key"]),
                (key,)).fetchone()
            created = current is None
            actual = int(current[0]) if current is not None else None
            if created:
                if expected is not None:
                    raise ConflictError("%s revision is %r, expected %r" %
                                        (key, actual, expected))
                if int(values["revision"]) != 1:
                    raise ConflictError("new %s revision must be 1" % key)
            else:
                if expected is None:
                    raise ConflictError("expected revision is required for %s" % key)
                if actual != expected:
                    raise ConflictError("%s revision is %r, expected %r" %
                                        (key, actual, expected))
                if int(values["revision"]) != actual + 1:
                    raise ConflictError("%s replacement revision must increment by one" % key)
            if created:
                columns = list(values)
                placeholders = ",".join("?" for _ in columns)
                connection.execute(
                    "INSERT INTO %s(%s) VALUES(%s)" %
                    (self.table, ",".join(columns), placeholders),
                    tuple(values[column] for column in columns))
            else:
                columns = [name for name in values if name != self.meta["key"]]
                sql = "UPDATE %s SET %s WHERE %s=?" % (
                    self.table, ",".join("%s=?" % name for name in columns),
                    self.meta["key"])
                parameters = [values[name] for name in columns] + [key]
                if expected is not None:
                    sql += " AND revision=?"
                    parameters.append(expected)
                cursor = connection.execute(sql, parameters)
                if cursor.rowcount != 1:
                    raise ConflictError("%s changed during update" % key)
            if self.table == "project":
                self._replace_members(connection, key, entry.get("members") or [])
        return created

    def lock(self, key=None):
        del key
        return _NOOP

    def invalidate(self):
        return None

    def restore_row(self, key, value):
        """Restore a validator rollback without exposing this bypass to normal writes."""
        with contextlib.closing(self._connect()) as connection, object_store.txn(connection):
            connection.execute("DELETE FROM %s WHERE %s=?" %
                               (self.table, self.meta["key"]), (key,))
            if value is None:
                return
            document = dict(value)
            document.pop(self.meta["key"], None)
            context = document.pop("context", None)
            values = self._indexed(document)
            values[self.meta["key"]] = key
            values["doc"] = json.dumps(document, ensure_ascii=False, sort_keys=True)
            if self.meta["context"]:
                values["context_json"] = json.dumps(context, ensure_ascii=False, sort_keys=True)
            columns = list(values)
            connection.execute("INSERT INTO %s(%s) VALUES(%s)" %
                               (self.table, ",".join(columns),
                                ",".join("?" for _ in columns)),
                               tuple(values[column] for column in columns))
            if self.table == "project":
                self._replace_members(connection, key, value.get("members") or [])

    def _indexed(self, document):
        if self.table == "workitem":
            runtime = document.get("runtime") or {}
            project_ref = str(document.get("project_ref") or "")
            return {
                "id": document.get("id"),
                "project": project_ref.removeprefix("project://"),
                "owner_ref": _principal_ref(document.get("created_by_ref") or "founder"),
                "status": document.get("status"),
                "board_ref": runtime.get("board_ref"),
                "root_card_ref": runtime.get("root_card_ref"),
                "binding_state": runtime.get("binding_state"),
                "revision": int(document.get("revision") or 1),
                "created_at": document.get("created_at") or _now(),
                "updated_at": document.get("updated_at") or _now(),
            }
        values = {}
        for name in self.meta["indexed"]:
            value = document.get(name)
            if name == "owner_ref":
                value = _principal_ref(value or "founder")
            elif name == "revision":
                value = int(value or 1)
            elif name in ("created_at", "updated_at"):
                value = value or _now()
            elif value is None and name in ("board_ref", "root_card_ref", "binding_state"):
                value = None
            elif value is None:
                raise ValueError("%s.%s is required" % (self.table, name))
            values[name] = value
        return values

    def _decode(self, connection, row):
        document = json.loads(row["doc"])
        document[self.meta["key"]] = row[self.meta["key"]]
        if self.table == "workitem":
            document.update({
                "id": row["id"],
                "project_ref": "project://%s" % row["project"],
                "created_by_ref": row["owner_ref"],
                "status": row["status"],
                "revision": row["revision"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "runtime": {"board_ref": row["board_ref"],
                            "root_card_ref": row["root_card_ref"],
                            "binding_state": row["binding_state"],
                            "last_error": (document.get("runtime") or {}).get("last_error")},
            })
        else:
            for name in self.meta["indexed"]:
                document[name] = row[name]
        if self.meta["context"]:
            document["context"] = json.loads(row["context_json"])
        if self.table == "project":
            document["members"] = [
                value[0].removeprefix("principal://")
                for value in connection.execute(
                    "SELECT principal_ref FROM project_member WHERE project=? ORDER BY principal_ref",
                    (row[self.meta["key"]],)).fetchall()
            ]
        return document

    @staticmethod
    def _replace_members(connection, project, members):
        connection.execute("DELETE FROM project_member WHERE project=?", (project,))
        connection.executemany(
            "INSERT INTO project_member(project, principal_ref) VALUES(?, ?)",
            [(project, _principal_ref(member)) for member in sorted(set(members))])


class _Noop:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


_NOOP = _Noop()
