"""Adapt the two Activity tables to the domain ``InjectedStore`` contract.

Separate from ``object_repository.ObjectRows`` for one reason, and it is a
semantic one rather than a convenience: that repository *requires* a revision on
every update and refuses a write whose expectation does not match. That is
exactly right for a declaration a person edits, and exactly wrong for telemetry.

A seat beats every poll and expires within a minute or two. Two beats racing is
not a conflict anyone should resolve — the later one is the answer. Routing the
beat through CAS would force a read before every write, turn a normal race into
an error the probe must retry, and buy nothing, because there is no earlier value
worth protecting.

So this repository is last-writer-wins, and says so. Row semantics still belong
to the domain models: this module only projects indexed columns and the JSON
document, and owns the connection and its transaction.
"""

from __future__ import annotations

import contextlib
import json

import object_store


# Indexed columns per table. Everything else in a row lives in `doc`. A column
# earns its place only by being filtered or ordered on — `agent_node.kind` and
# `last_seen` are, `capacity` is not.
_TABLES = {
    "agent_node": {"key": "node_id",
                   "indexed": ("owner_ref", "kind", "hand_ref", "machine_ref",
                               "health", "last_seen", "updated_at")},
    "machine_activity": {"key": "machine",
                         "indexed": ("owner_ref", "machine_ref", "scanned_at",
                                     "updated_at")},
}

_DEFAULT_OWNER = "principal://founder"


@contextlib.contextmanager
def _noop_lock():
    yield


class ActivityRows:
    """Expose one Activity table through the InjectedStore row interface.

    ``owner_ref`` is carried on every row and every query. A single-founder
    deployment never notices it; the moment a second principal exists, its
    absence would be a cross-tenant read, and retrofitting scoping onto a table
    that never had it is how those leaks happen.
    """

    def __init__(self, table, *, path=None, owner_ref=None):
        if table not in _TABLES:
            raise ValueError("unsupported activity table: %s" % table)
        self.table = table
        self.meta = _TABLES[table]
        self.path = path
        self._owner_ref = owner_ref
        self.label = "storage://oc.object-db#%s" % table

    # ── Identity ─────────────────────────────────────────────────────────
    def owner_ref(self):
        """Resolve the principal this repository reads and writes on behalf of.

        Resolved per call rather than captured at construction: the process
        serves several principals over its lifetime, and a captured value would
        pin every later request to whoever happened to be first.
        """
        if self._owner_ref:
            return _principal_ref(self._owner_ref)
        try:
            import principal_ctx
            current = principal_ctx.current_or(None)
        except Exception:                       # noqa: BLE001 -- outside a request
            current = None
        return _principal_ref(current or "founder")

    def _connect(self):
        return object_store.connect(self.path)

    # ── Read ─────────────────────────────────────────────────────────────
    def rows(self):
        with contextlib.closing(self._connect()) as connection:
            found = connection.execute(
                "SELECT * FROM %s WHERE owner_ref=? ORDER BY %s"
                % (self.table, self.meta["key"]), (self.owner_ref(),)).fetchall()
            return [self._decode(row) for row in found]

    def get_row(self, key):
        with contextlib.closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM %s WHERE %s=? AND owner_ref=?"
                % (self.table, self.meta["key"]),
                (key, self.owner_ref())).fetchone()
            return self._decode(row) if row is not None else None

    def _decode(self, row):
        document = json.loads(row["doc"] or "{}")
        document[self.meta["key"]] = row[self.meta["key"]]
        # oc_app keeps indexed fields out of ``doc``.  Older rows duplicated
        # them there, so retain a present document value (notably ``None``),
        # and only supply an indexed column when a new-format row omitted it.
        for name in self.meta["indexed"]:
            if name != "owner_ref":
                document.setdefault(name, row[name])
        return document

    # ── Write ────────────────────────────────────────────────────────────
    def put_row(self, key, entry, expected=None):
        """Insert or replace one row; returns whether it inserted.

        `expected` is accepted and ignored, which is a deliberate contract choice
        rather than an oversight: no operation in this domain declares a CAS
        precondition, so the parameter is never non-None in practice, and
        honouring it would mean claiming a guarantee the table does not provide.
        A caller that needs compare-and-swap belongs on a declaration table.
        """
        del expected
        owner = self.owner_ref()
        if entry is None:
            with contextlib.closing(self._connect()) as connection, \
                    object_store.txn(connection):
                connection.execute(
                    "DELETE FROM %s WHERE %s=? AND owner_ref=?"
                    % (self.table, self.meta["key"]), (key, owner))
            return False

        document = dict(entry)
        document.pop(self.meta["key"], None)
        values = {name: _column(document.get(name)) for name in self.meta["indexed"]}
        values["owner_ref"] = owner
        values[self.meta["key"]] = key
        values["doc"] = json.dumps(document, ensure_ascii=False, sort_keys=True)

        columns = list(values)
        with contextlib.closing(self._connect()) as connection, \
                object_store.txn(connection):
            existed = connection.execute(
                "SELECT 1 FROM %s WHERE %s=? AND owner_ref=?"
                % (self.table, self.meta["key"]), (key, owner)).fetchone() is not None
            connection.execute(
                "INSERT INTO %s(%s) VALUES(%s) ON CONFLICT(%s) DO UPDATE SET %s"
                % (self.table, ",".join(columns), ",".join("?" for _ in columns),
                   self.meta["key"],
                   ",".join("%s=excluded.%s" % (name, name)
                            for name in columns if name != self.meta["key"])),
                tuple(values[name] for name in columns))
        return not existed

    def lock(self, key=None):
        """No extra lock: the single upsert statement above is the exclusion.

        The in-process fallback `InjectedStore` would otherwise use is a lock file
        in the home directory — useless across processes and misleading about the
        guarantee, since real exclusion comes from the transaction.
        """
        del key
        return _noop_lock()

    def invalidate(self):
        return None

    def restore_row(self, key, value):
        """Roll back to a snapshot after a failed validator."""
        return self.put_row(key, value)


def _principal_ref(value):
    text = str(value or "")
    return text if text.startswith("principal://") else "principal://%s" % text


def _column(value):
    """Project a document value into an indexed column.

    Lists and dicts never reach a column — a column exists to be filtered on, and
    a JSON blob in one cannot be. They stay in `doc`, where the model reads them.
    """
    if value is None:
        return ""
    if isinstance(value, (list, dict)):
        raise TypeError("indexed columns hold scalars; %r belongs in doc" % type(value))
    return value


__all__ = ["ActivityRows"]
