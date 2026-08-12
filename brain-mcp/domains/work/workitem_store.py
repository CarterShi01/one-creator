"""Source of truth for the WorkItem manifest -- `oc.db` transactions
plus write-time export.

## What this file changed, and what it didn't

**Changed**: storage moved from "one YAML file per item plus flock" to
a single `oc.db` table backed by `BEGIN IMMEDIATE` transactions.
**Unchanged**: the public surface (`create/get/get_by_id/replace/list`)
and the error types (`WorkItemConflict/NotFound/Corrupt/ValidationError`)
are **untouched, byte-for-byte** -- all six callers (`workitem_service`,
`workitem_dispatch`, `workitem_boards`, `adapters/workitems`,
`context_reader`, `recall_api`) required zero changes. **If any of
those files ever need to change because of an edit here, the contract
has been broken** -- that's a review red flag, not an acceptable side
effect.

## Why the read path no longer validates every record

Validation is a **write-time** obligation: `create()` / `replace()` each
run a full `validation_errors()` pass. Re-validating 500 manifests just
to render a list would mean paying the write-time guarantee N times
over -- measured at 3.93 ms per record, of which 3.38 ms was
**re-parsing `labels.yaml` from scratch on every single record**. The
identity consistency check `get()` still performs (matching ref against
the document's id/project) is cheap and guards against cross-wiring,
not against malformed content.

As a result, the old fragility -- where a single schema change to an
old on-disk manifest could make the whole thing unreadable -- is gone.
The reasoning in `selftest_workitem_store` about why `planner_ref` isn't
in `required` still holds, but **the reason behind it changed**: it's
no longer "reading it would raise Corrupt," it's "absence means it was
never decomposed, and that has to stay distinguishable from an explicit
null."

## One piece of old behavior kept **deliberately** (don't "fix" it in passing)

The index on `id` is **non-unique**. The contract says WorkItem ids are
globally unique, yet this store currently allows the same id to be
created under two different projects, and only fails closed with
`WorkItemCorrupt` when `get_by_id()` is called. Adding a UNIQUE
constraint would surface that error earlier, at `create()` time, which
would be safer -- but that's a **semantic change**, and the entire
safety argument behind this storage migration rests on "the contract
didn't change." Changing the storage engine and an invariant at the
same time makes it impossible to attribute a future problem to either
one. This is left as an independent follow-up; see `docs/TODO.md`.
"""

import json
import os
import sys

import _repo
from workitem_errors import (
    WorkItemConflict,
    WorkItemCorrupt,
    WorkItemNotFound,
    WorkItemValidationError,
)

_STORE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "store")
if _STORE_DIR not in sys.path:
    sys.path.insert(0, _STORE_DIR)

import oc_export  # noqa: E402
import oc_store  # noqa: E402
import storage_port  # noqa: E402


IDENTITY_FIELDS = frozenset(("schema_version", "id", "project_ref", "created_by_ref", "created_at"))

_COLUMNS = ("ref", "id", "project", "status", "owner", "board_ref", "root_card_ref",
            "binding_state", "revision", "created_at", "updated_at", "doc")


def default_root():
    """Recovery export collection; the explicit override is an isolated-test pin."""
    override = os.environ.get("OC_WORKITEM_ROOT")
    if override:
        return os.path.abspath(os.path.expanduser(override))
    if not storage_port.configured():
        raise RuntimeError(
            "Storage port is not configured; set OC_WORKITEM_ROOT only for an isolated test")
    return storage_port.container("recovery.workitem-export",
                                  principal=storage_port.principal(), purpose="recovery")


class WorkItemStore:
    def __init__(self, root=None, contract=None, db=None):
        explicit_root = root is not None
        self._storage_exports = not explicit_root and storage_port.configured()
        self.root = os.path.abspath(root or default_root())
        self.contract = contract or _repo.workitem_api()
        if db:
            self._db = os.path.abspath(os.path.expanduser(db))
        elif explicit_root and not os.environ.get("OC_DB_PATH"):
            # An explicit root was given (test / isolation scenario)
            # -> the database follows it, fully self-contained.
            # Production doesn't take this path: `root` comes from
            # `default_root()`, and the database is owned by
            # `oc_store.db_path()`, which means under multi-tenancy it
            # follows whichever principal is making the request (resolved
            # per-request, and deliberately not something this code can
            # pin down statically).
            self._db = os.path.join(self.root, ".oc.db")
        else:
            self._db = None

    # -- internal --

    def _conn(self):
        return oc_store.connect_closing(self._db)

    def _parts(self, workitem_ref):
        try:
            project_ref, workitem_id = self.contract.parse_workitem_ref(workitem_ref)
        except ValueError as error:
            raise WorkItemValidationError(str(error)) from error
        return project_ref[len("project://"):], workitem_id

    def _validate(self, document):
        errors = self.contract.validation_errors(document)
        if errors:
            raise WorkItemValidationError("; ".join(errors))

    def _decode(self, row):
        """Row -> manifest. Malformed JSON or an identity mismatch both raise `WorkItemCorrupt` (same semantics as the old implementation)."""
        try:
            document = json.loads(row["doc"])
        except ValueError as error:
            raise WorkItemCorrupt("invalid stored document: %s" % error) from error
        if not isinstance(document, dict):
            raise WorkItemCorrupt("WorkItem manifest must be an object")
        try:
            expected = self.contract.workitem_ref(document["project_ref"], document["id"])
        except (KeyError, ValueError) as error:
            raise WorkItemCorrupt("manifest identity is unreadable: %s" % error) from error
        if expected != row["ref"]:
            raise WorkItemCorrupt("manifest identity does not match its key")
        return document

    def _export(self, ref):
        """Export after write. **An export failure never rolls back the
        business write** -- the authoritative write has already
        committed.

        A failure here only means "this row is now dirty," something
        `oc_export.dirty_refs()` can detect and `sweep()` can catch up
        on later (design §7.2). Rolling back an already-successful
        business write because of a backup-side problem would be the
        real data loss.
        """
        try:
            with self._conn() as conn:
                oc_export.export_workitem(
                    conn, ref, projects_root=None if self._storage_exports else self.root)
        except Exception:  # noqa: BLE001
            pass

    # -- public surface --

    def create(self, document):
        self._validate(document)
        ref = self.contract.workitem_ref(document["project_ref"], document["id"])
        self._parts(ref)                      # ref shape gate (same ordering as the old implementation)
        columns = oc_export.columns_from(document)
        with self._conn() as conn:
            with oc_store.txn(conn):
                exists = conn.execute(
                    "SELECT 1 FROM workitem WHERE ref=?", (ref,)).fetchone()
                if exists:
                    raise WorkItemConflict("WorkItem already exists")
                conn.execute(
                    "INSERT INTO workitem(%s) VALUES (%s)"
                    % (",".join(_COLUMNS), ",".join(":" + name for name in _COLUMNS)),
                    columns)
        self._export(ref)
        return dict(document)

    def get(self, workitem_ref):
        self._parts(workitem_ref)
        with self._conn() as conn:
            row = conn.execute(
                "SELECT ref, doc FROM workitem WHERE ref=?", (workitem_ref,)).fetchone()
        if row is None:
            raise WorkItemNotFound(workitem_ref)
        return self._decode(row)

    def get_by_id(self, workitem_id):
        """Resolves by globally unique id, without guessing the project. More than one match -> fail-closed (see the module docstring)."""
        try:
            self.contract.parse_workitem_ref("workitem://lookup/%s" % workitem_id)
        except ValueError as error:
            raise WorkItemValidationError("invalid WorkItem id") from error
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT ref, doc FROM workitem WHERE id=? ORDER BY ref", (workitem_id,)).fetchall()
        if not rows:
            raise WorkItemNotFound(workitem_id)
        if len(rows) > 1:
            raise WorkItemCorrupt("WorkItem id is not globally unique")
        return self._decode(rows[0])

    def replace(self, workitem_ref, document, expected_revision):
        self._parts(workitem_ref)
        with self._conn() as conn:
            with oc_store.txn(conn):
                # BEGIN IMMEDIATE has already taken the write lock,
                # so this read-check-write sequence is atomic; the old
                # implementation achieved the same guarantee with a
                # project-level flock, at a coarser granularity (an
                # entire project at a time).
                row = conn.execute(
                    "SELECT ref, revision, doc FROM workitem WHERE ref=?",
                    (workitem_ref,)).fetchone()
                if row is None:
                    raise WorkItemNotFound(workitem_ref)
                current = self._decode(row)
                if current.get("revision") != expected_revision:
                    raise WorkItemConflict("WorkItem revision changed")
                for field in IDENTITY_FIELDS:
                    if document.get(field) != current.get(field):
                        raise WorkItemConflict("immutable WorkItem field changed: %s" % field)
                if document.get("revision") != expected_revision + 1:
                    raise WorkItemConflict("replacement revision must increment by one")
                self._validate(document)
                expected_ref = self.contract.workitem_ref(
                    document["project_ref"], document["id"])
                if expected_ref != workitem_ref:
                    raise WorkItemConflict("replacement identity does not match WorkItem ref")
                columns = oc_export.columns_from(document)
                updated = conn.execute(
                    "UPDATE workitem SET %s WHERE ref=:ref AND revision=:expected_revision"
                    % ",".join("%s=:%s" % (name, name) for name in _COLUMNS if name != "ref"),
                    dict(columns, expected_revision=expected_revision)).rowcount
                if updated != 1:
                    # A collision even while holding the write lock means someone bypassed this store and edited the database directly. Reporting a conflict beats silently overwriting.
                    raise WorkItemConflict("WorkItem revision changed")
        self._export(workitem_ref)
        return dict(document)

    def list(self, project_ref=None, status=None, owner=None, limit=None):
        """Lists items. `status`/`owner`/`limit` are **new, optional**
        narrowing parameters (existing callers are unaffected).

        `status="active"` in particular is exactly what `live_boards()`
        needs: before this, it could only list everything and filter
        afterward, so its cost tracked the **total historical count**
        instead of the count of what's actually active.
        """
        where, params = [], {}
        if project_ref is not None:
            if not isinstance(project_ref, str) or not project_ref.startswith("project://"):
                raise WorkItemValidationError("invalid project_ref")
            try:
                candidate = self.contract.workitem_ref(project_ref, "wi_placeholder")
                project_slug, _unused = self._parts(candidate)
            except (ValueError, WorkItemValidationError) as error:
                raise WorkItemValidationError("invalid project_ref") from error
            where.append("project = :project")
            params["project"] = project_slug
        if status is not None:
            where.append("status = :status")
            params["status"] = str(status)
        if owner is not None:
            where.append("owner = :owner")
            params["owner"] = str(owner)
        sql = "SELECT ref, doc FROM workitem"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY updated_at DESC, id DESC"
        if limit is not None:
            sql += " LIMIT :limit"
            params["limit"] = max(1, int(limit))

        items, errors = [], []
        with self._conn() as conn:
            for row in conn.execute(sql, params).fetchall():
                try:
                    items.append(self._decode(row))
                except (WorkItemCorrupt, WorkItemValidationError) as error:
                    errors.append({"ref": row["ref"], "error": str(error)})
        return {"items": items, "errors": errors}
