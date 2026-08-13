"""Adapter from Citizen InjectedStore contract to WorkItemStore backend.

Bridges shape mismatch: adds ref field (not stored), dispatches put_row to create/replace,
wraps NotFound → None. Does not cache, validate, or duplicate logic.

See docs/design/workitem-citizen-bridge.md.
"""
from workitem_errors import WorkItemNotFound
import workitem_store


class WorkItemRows:
    """Rows interface bridging oc.db:workitem table to InjectedStore contract."""

    label = "storage://work.runtime-db#workitem"

    def __init__(self, store=None):
        self._store = store

    @property
    def store(self):
        # Lazy: workitem_store path resolution is per-request in multi-tenant mode.
        return self._store or workitem_store.WorkItemStore()

    def _with_ref(self, manifest, ref):
        return dict(manifest, ref=ref)

    def rows(self):
        store = self.store
        listed = store.list()
        return [self._with_ref(item, store.contract.workitem_ref(
            item["project_ref"], item["id"])) for item in listed["items"]]

    def get_row(self, key):
        try:
            return self._with_ref(self.store.get(key), key)
        except WorkItemNotFound:
            return None

    def put_row(self, key, entry, expected=None):
        """Put or create row; dispatches to create (expected=None) or replace (with CAS).

        Note: ref field is removed before passing to store (Citizen view, not stored).
        """
        document = {k: v for k, v in entry.items() if k != "ref"}
        if expected is None:
            self.store.create(document)
            return True
        self.store.replace(key, document, expected)
        return False

    def lock(self, key=None):
        """Return no-op context manager.

        Mutual exclusion is provided by oc.db BEGIN IMMEDIATE transactions.
        """
        return _NOOP

    def invalidate(self):
        """No-op: no in-process cache to invalidate (always reads from store)."""
        pass


class _Noop:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


_NOOP = _Noop()
